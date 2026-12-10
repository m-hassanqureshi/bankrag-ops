"""Unit tests for the mock LLM used by load tests (LOAD-05).

The service is a deterministic OpenAI compatible stub. Its token counts are a
documented estimate, so the tests fix the formula rather than a real tokenizer.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MOCK_DIR = ROOT / "loadtests" / "mock_llm"
if str(MOCK_DIR) not in sys.path:
    sys.path.insert(0, str(MOCK_DIR))

# The mock LLM dependencies are pinned in loadtests/mock_llm/requirements.txt.
# Skip rather than break collection when the environment does not have them.
pytest.importorskip("fastapi", reason="fastapi is a mock LLM runtime dependency")
pytest.importorskip("httpx", reason="httpx is required by the FastAPI test client")

from fastapi.testclient import TestClient  # noqa: E402

import app as mock_llm  # noqa: E402


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("MOCK_LLM_MODE", "ok")
    monkeypatch.setenv("MOCK_LLM_LATENCY_MS", "0")
    return TestClient(mock_llm.app)


def _chat(client, content="hello", headers=None, model="mock-llm-1"):
    return client.post(
        "/v1/chat/completions",
        json={"model": model, "messages": [{"role": "user", "content": content}]},
        headers=headers or {},
    )


def test_response_shape_is_openai_compatible(client):
    response = _chat(client)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"id", "object", "created", "model", "choices", "usage"}
    assert body["object"] == "chat.completion"
    assert isinstance(body["created"], int)
    assert len(body["choices"]) == 1
    choice = body["choices"][0]
    assert choice["index"] == 0
    assert choice["message"]["role"] == "assistant"
    assert isinstance(choice["message"]["content"], str)
    assert choice["finish_reason"] == "stop"
    usage = body["usage"]
    assert set(usage) == {"prompt_tokens", "completion_tokens", "total_tokens"}
    assert usage["total_tokens"] == usage["prompt_tokens"] + usage["completion_tokens"]


def test_answer_quotes_first_context_chunk_id(client):
    prompt = (
        "Context:\n"
        '{"chunk_id": "sbp-circular-2024-01-c003", "page": 3}\n'
        '{"chunk_id": "sbp-circular-2024-01-c004", "page": 4}\n'
        "Question: what is the fee?"
    )
    body = _chat(client, content=prompt).json()
    answer = body["choices"][0]["message"]["content"]
    assert "sbp-circular-2024-01-c003" in answer
    assert "sbp-circular-2024-01-c004" not in answer


def test_answer_without_context_is_still_deterministic(client):
    first = _chat(client, content="no identifiers here").json()
    second = _chat(client, content="no identifiers here").json()
    assert first["choices"][0]["message"]["content"] == second["choices"][0]["message"]["content"]


def test_estimate_formula_divides_characters_by_four():
    assert mock_llm.estimate_tokens("") == 0
    assert mock_llm.estimate_tokens("a") == 1
    assert mock_llm.estimate_tokens("aaaa") == 1
    assert mock_llm.estimate_tokens("a" * 400) == 100
    assert mock_llm.estimate_tokens("a" * 403) == 100


def test_latency_config_zero_does_not_sleep(client, monkeypatch):
    monkeypatch.setenv("MOCK_LLM_LATENCY_MS", "0")
    started = time.monotonic()
    response = _chat(client)
    elapsed = time.monotonic() - started
    assert response.status_code == 200
    assert elapsed < 0.5


def test_latency_config_sleeps_when_positive(client, monkeypatch):
    monkeypatch.setenv("MOCK_LLM_LATENCY_MS", "150")
    started = time.monotonic()
    response = _chat(client)
    elapsed = time.monotonic() - started
    assert response.status_code == 200
    assert elapsed >= 0.1


def test_mode_500_returns_structured_error(client, monkeypatch):
    monkeypatch.setenv("MOCK_LLM_MODE", "500")
    response = _chat(client)
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "mock_upstream_error"


def test_mode_429_honors_retry_after_header(client, monkeypatch):
    monkeypatch.setenv("MOCK_LLM_MODE", "429")
    response = _chat(client, headers={"X-Mock-Retry-After": "7"})
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "7"
    assert response.json()["error"]["code"] == "mock_rate_limited"


def test_mode_429_default_retry_after(client, monkeypatch):
    monkeypatch.setenv("MOCK_LLM_MODE", "429")
    monkeypatch.setenv("MOCK_LLM_RETRY_AFTER", "3")
    response = _chat(client)
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "3"


def test_header_mode_overrides_environment(client, monkeypatch):
    monkeypatch.setenv("MOCK_LLM_MODE", "500")
    response = _chat(client, headers={"X-Mock-Mode": "ok"})
    assert response.status_code == 200


def test_slow_mode_returns_success_after_configured_sleep(client, monkeypatch):
    monkeypatch.setenv("MOCK_LLM_MODE", "slow")
    monkeypatch.setenv("MOCK_LLM_SLOW_MS", "50")
    started = time.monotonic()
    response = _chat(client)
    elapsed = time.monotonic() - started
    assert response.status_code == 200
    assert elapsed >= 0.04


def test_unknown_mode_is_rejected(client, monkeypatch):
    monkeypatch.setenv("MOCK_LLM_MODE", "not-a-mode")
    response = _chat(client)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_mode"


def test_health_and_metrics_are_exposed(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    _chat(client)
    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "mock_llm_requests_total" in metrics.text
    assert "mock_llm_estimated_prompt_tokens_total" in metrics.text
