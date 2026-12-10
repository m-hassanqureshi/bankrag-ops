"""QRY-05, REL-03: retries, Retry-After, circuit breaker and provider failover.

All providers use httpx.MockTransport. No network call is made and no API key is
real.
"""

from __future__ import annotations

import asyncio
import importlib.util
import pathlib
import sys

import httpx
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
GEN = ROOT / "services" / "generation"
PACKAGE = "generation_app"
if PACKAGE not in sys.modules:
    spec = importlib.util.spec_from_file_location(
        PACKAGE,
        GEN / "app" / "__init__.py",
        submodule_search_locations=[str(GEN / "app")],
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[PACKAGE] = module
    spec.loader.exec_module(module)

from generation_app.chain import ProviderChain, ProviderUnavailable  # noqa: E402
from generation_app.config import Settings  # noqa: E402
from generation_app.egress import Redactor  # noqa: E402
from generation_app.providers import OpenAICompatibleProvider  # noqa: E402

MESSAGES = [{"role": "user", "content": "What is the fee?"}]


def ok_response(text: str = "The fee is 500 [1].") -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "model": "test-model",
            "choices": [{"message": {"content": text}}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 4},
        },
    )


def make_provider(name: str, handler) -> OpenAICompatibleProvider:
    transport = httpx.MockTransport(handler)
    return OpenAICompatibleProvider(
        name=name,
        model=f"{name}-model",
        base_url="http://stub.invalid",
        api_key="test-key",
        client_factory=lambda: httpx.AsyncClient(transport=transport),
    )


class SleepSpy:
    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, delay: float) -> None:
        self.delays.append(round(delay, 6))


def make_chain(providers, *, retries: int = 2, threshold: int = 3, cooldown: float = 60.0):
    settings = Settings(
        llm_timeout_s=2.0,
        llm_max_retries=retries,
        llm_backoff_base_s=0.01,
        llm_backoff_max_s=0.02,
        retry_after_max_s=60.0,
        breaker_failure_threshold=threshold,
        breaker_cooldown_s=cooldown,
        max_output_tokens=32,
    )
    sleep = SleepSpy()
    chain = ProviderChain(
        providers=providers,
        settings=settings,
        redactor=Redactor("pii-test"),
        sleep=sleep,
        rand=lambda: 0.0,
    )
    return chain, sleep


def run(chain):
    return asyncio.run(chain.complete(MESSAGES, max_tokens=32))


def test_429_retry_after_is_honoured_before_next_attempt():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "2"}, json={"error": "slow down"})
        return ok_response()

    chain, sleep = make_chain([make_provider("groq", handler)])
    result = run(chain)

    assert result.result.provider == "groq"
    assert calls["n"] == 2
    assert sleep.delays == [2.0]
    assert result.attempts == 2


def test_retry_budget_is_bounded():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(500, json={"error": "boom"})

    chain, sleep = make_chain([make_provider("groq", handler)], retries=2)
    with pytest.raises(ProviderUnavailable) as excinfo:
        run(chain)

    assert calls["n"] == 3  # first attempt plus two retries, never more
    assert len(sleep.delays) == 2
    assert excinfo.value.code == "PROVIDER_UNAVAILABLE"
    assert excinfo.value.last_error.status == 500


def test_retry_after_above_cap_fails_over_instead_of_sleeping():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(429, headers={"Retry-After": "600"}, json={})

    chain, sleep = make_chain([make_provider("groq", handler)], retries=2)
    with pytest.raises(ProviderUnavailable):
        run(chain)
    assert calls["n"] == 1
    assert sleep.delays == []


def test_fallback_provider_answers_when_primary_is_down():
    def primary(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "primary down"})

    def fallback(request: httpx.Request) -> httpx.Response:
        return ok_response("Fallback answer [1].")

    chain, _ = make_chain(
        [make_provider("groq", primary), make_provider("gemini", fallback)], retries=1
    )
    result = run(chain)

    assert result.result.provider == "gemini"
    assert result.fallback_used is True
    assert result.provider_chain == ["groq", "gemini"]


def test_both_providers_down_returns_typed_error_and_no_answer():
    def down(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "down"})

    chain, _ = make_chain(
        [make_provider("groq", down), make_provider("gemini", down)], retries=0
    )
    with pytest.raises(ProviderUnavailable) as excinfo:
        run(chain)

    error = excinfo.value
    assert error.code == "PROVIDER_UNAVAILABLE"
    assert error.provider_chain == ["groq", "gemini"]
    assert error.error_type == "unavailable"


def test_no_configured_provider_is_a_typed_error():
    chain, _ = make_chain([])
    with pytest.raises(ProviderUnavailable) as excinfo:
        run(chain)
    assert excinfo.value.code == "PROVIDER_NOT_CONFIGURED"


def test_open_circuit_skips_provider_without_spending_a_call():
    primary_calls = {"n": 0}

    def primary(request: httpx.Request) -> httpx.Response:
        primary_calls["n"] += 1
        return httpx.Response(500, json={"error": "down"})

    def fallback(request: httpx.Request) -> httpx.Response:
        return ok_response("Fallback answer [1].")

    chain, _ = make_chain(
        [make_provider("groq", primary), make_provider("gemini", fallback)],
        retries=0,
        threshold=1,
    )

    first = run(chain)
    second = run(chain)

    assert first.result.provider == "gemini"
    assert second.result.provider == "gemini"
    assert primary_calls["n"] == 1  # second request skipped the open breaker
    assert chain.breaker["groq"].state == "open"


def test_identifiers_are_redacted_before_the_provider_call():
    seen = {"body": ""}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = request.content.decode("utf-8")
        return ok_response()

    chain, _ = make_chain([make_provider("groq", handler)])
    asyncio.run(
        chain.complete(
            [{"role": "user", "content": "My CNIC is 35202-1234567-1."}], max_tokens=32
        )
    )
    assert "35202-1234567-1" not in seen["body"]
    assert "[REDACTED_CNIC]" in seen["body"]


def test_mock_mode_builds_one_keyless_provider():
    from generation_app.chain import build_providers

    settings = Settings(
        mock_base_url="http://mock-llm:8090/v1", mock_model="local-test"
    )
    providers = build_providers(settings)
    assert [provider.name for provider in providers] == ["mock"]
    assert providers[0].endpoint == "http://mock-llm:8090/v1/chat/completions"
    assert providers[0]._api_key is None


def test_live_mode_without_keys_has_no_provider():
    from generation_app.chain import build_providers

    providers = build_providers(Settings())
    assert providers == []


def test_half_open_probe_allows_one_recovery_attempt():
    clock = {"now": 100.0}
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(500, json={"error": "down"})
        return ok_response()

    provider = make_provider("groq", handler)
    settings = Settings(
        llm_max_retries=0,
        breaker_failure_threshold=1,
        breaker_cooldown_s=10.0,
        max_output_tokens=32,
    )
    chain = ProviderChain(
        providers=[provider],
        settings=settings,
        redactor=Redactor("pii-test"),
        sleep=SleepSpy(),
        rand=lambda: 0.0,
    )
    chain.breaker["groq"].clock = lambda: clock["now"]

    with pytest.raises(ProviderUnavailable):
        run(chain)
    assert chain.breaker["groq"].state == "open"

    clock["now"] += 11
    result = run(chain)
    assert result.result.provider == "groq"
    assert chain.breaker["groq"].state == "closed"


def test_quota_429_switches_model_without_sleeping():
    first_calls = {"n": 0}

    def quota(request: httpx.Request) -> httpx.Response:
        first_calls["n"] += 1
        return httpx.Response(
            429,
            headers={"Retry-After": "60"},
            json={"error": {"message": "Rate limit reached on tokens per day (TPD)"}},
        )

    def fallback(request: httpx.Request) -> httpx.Response:
        return ok_response("Answered by the second model [1].")

    chain, sleep = make_chain(
        [make_provider("groq", quota), make_provider("gemini", fallback)],
        retries=2,
    )
    result = run(chain)

    assert result.result.provider == "gemini"
    assert first_calls["n"] == 1
    assert sleep.delays == []
    assert result.attempts == 2


def test_transient_429_still_sleeps_before_retry():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "3"}, json={"error": "slow down"})
        return ok_response()

    chain, sleep = make_chain([make_provider("groq", handler)])
    result = run(chain)

    assert result.result.provider == "groq"
    assert sleep.delays == [3.0]


def test_build_providers_expands_model_lists():
    from generation_app.chain import build_providers

    settings = Settings(
        llm_provider_order=("groq", "gemini"),
        groq_api_key="test",
        groq_model="groq-a",
        groq_models=("groq-a", "groq-b"),
        gemini_api_key="test",
        gemini_model="gemini-a",
        gemini_models=("gemini-a", "gemini-b"),
    )
    providers = build_providers(settings)
    assert [provider.key for provider in providers] == [
        "groq:groq-a",
        "groq:groq-b",
        "gemini:gemini-a",
        "gemini:gemini-b",
    ]
