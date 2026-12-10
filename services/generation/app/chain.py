"""Ordered provider chain with retries, backoff, Retry-After and failover.

Policy (ADR-0005): each provider gets one timeout and at most LLM_MAX_RETRIES
retries. Retries use exponential backoff with jitter. A 429 Retry-After is
honoured before the next attempt; if it exceeds the configured cap the provider
is abandoned instead of the request sleeping past its budget. When a provider
stays unavailable the next provider in the chain is tried. When all fail, a
typed ProviderUnavailable is raised and no answer text is produced.
"""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from .circuit import OPEN, CircuitBreaker
from .config import Settings
from .egress import RedactionError, Redactor
from .providers.base import Provider, ProviderError, ProviderResult

NOT_CONFIGURED = "PROVIDER_NOT_CONFIGURED"
ALL_FAILED = "PROVIDER_UNAVAILABLE"


class ProviderUnavailable(Exception):
    """Typed chain failure: no provider produced an answer."""

    def __init__(
        self,
        message: str,
        *,
        code: str = ALL_FAILED,
        provider_chain: list[str] | None = None,
        last_error: ProviderError | None = None,
        retry_after_s: float | None = None,
        error_type: str = "unavailable",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.provider_chain = provider_chain or []
        self.last_error = last_error
        self.retry_after_s = retry_after_s
        self.error_type = error_type


@dataclass(frozen=True)
class ChainResult:
    result: ProviderResult
    fallback_used: bool
    provider_chain: list[str]
    attempts: int


@dataclass
class ProviderChain:
    providers: list[Provider]
    settings: Settings
    redactor: Redactor
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    rand: Callable[[], float] = random.random
    _breakers: dict[str, CircuitBreaker] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        self._breakers = {
            self._key(provider): CircuitBreaker(
                name=self._key(provider),
                failure_threshold=self.settings.breaker_failure_threshold,
                cooldown_s=self.settings.breaker_cooldown_s,
            )
            for provider in self.providers
        }

    @staticmethod
    def _key(provider: Provider) -> str:
        return getattr(provider, "key", provider.name)

    @property
    def breaker(self) -> dict[str, CircuitBreaker]:
        counts: dict[str, int] = {}
        for provider in self.providers:
            counts[provider.name] = counts.get(provider.name, 0) + 1
        aliases = dict(self._breakers)
        for provider in self.providers:
            if counts[provider.name] == 1:
                aliases[provider.name] = self._breakers[self._key(provider)]
        return aliases

    def statuses(self) -> list[dict]:
        return [
            {
                "name": provider.name,
                "model": provider.model,
                "key": self._key(provider),
                "healthy": self._breakers[self._key(provider)].state != OPEN,
                "circuit_state": self._breakers[self._key(provider)].state,
            }
            for provider in self.providers
        ]

    def usable_count(self) -> int:
        return sum(1 for breaker in self._breakers.values() if breaker.state != OPEN)

    async def complete(
        self, messages: list[dict], max_tokens: int | None = None
    ) -> ChainResult:
        if not self.providers:
            raise ProviderUnavailable(
                "no LLM provider is configured",
                code=NOT_CONFIGURED,
                error_type="unavailable",
            )

        try:
            cleaned_messages, _ = self.redactor.redact_messages(messages)
        except RedactionError:
            raise

        chain_names = [provider.name for provider in self.providers]
        last_error: ProviderError | None = None
        attempts = 0

        for index, provider in enumerate(self.providers):
            breaker = self._breakers[self._key(provider)]
            if not breaker.can_attempt():
                continue
            provider_failed = True
            for attempt in range(self.settings.llm_max_retries + 1):
                attempts += 1
                try:
                    result = await provider.complete(
                        cleaned_messages,
                        timeout=self.settings.llm_timeout_s,
                        max_tokens=max_tokens or self.settings.max_output_tokens,
                    )
                except ProviderError as exc:
                    last_error = exc
                    # A daily quota is a switch decision, not a transient fault.
                    # Move to the next model immediately instead of sleeping.
                    if exc.quota_exhausted:
                        break
                    if not exc.retryable or attempt >= self.settings.llm_max_retries:
                        break
                    retry_after = exc.retry_after_s
                    if retry_after is not None:
                        if retry_after > self.settings.retry_after_max_s:
                            break
                        await self.sleep(retry_after)
                    else:
                        await self.sleep(self._backoff(attempt))
                    continue
                except Exception as exc:  # noqa: BLE001 - provider bugs must fail over
                    last_error = ProviderError(
                        provider.name,
                        f"provider raised {type(exc).__name__}",
                        code="UPSTREAM_ERROR",
                        retryable=False,
                    )
                    break
                breaker.record_success()
                provider_failed = False
                return ChainResult(
                    result=result,
                    fallback_used=index > 0,
                    provider_chain=chain_names,
                    attempts=attempts,
                )
            if provider_failed:
                breaker.record_failure()

        raise ProviderUnavailable(
            "every provider in the chain failed",
            code=ALL_FAILED,
            provider_chain=chain_names,
            last_error=last_error,
            retry_after_s=(
                last_error.retry_after_s if last_error is not None else None
            ),
        )

    def _backoff(self, attempt: int) -> float:
        base = self.settings.llm_backoff_base_s * (2 ** attempt)
        capped = min(base, self.settings.llm_backoff_max_s)
        jitter = 0.5 + (self.rand() * 0.5)
        return capped * jitter


def build_providers(settings: Settings) -> list[Provider]:
    """Build the ordered chain from environment settings.

    In mock mode (LLM_BASE_URL or MOCK_LLM_URL set) the chain is exactly one
    local provider with no key. In live mode a provider is included only when
    both its key and its model are configured. Nothing is hardcoded.
    """
    from .providers import GeminiProvider, GroqProvider, MockProvider

    if settings.mock_base_url:
        return [MockProvider(settings.mock_base_url, settings.mock_model)]

    def models(primary: str | None, multiple: tuple[str, ...]) -> list[str]:
        chosen = multiple or ((primary,) if primary else ())
        seen: list[str] = []
        for model in chosen:
            if model and model not in seen:
                seen.append(model)
        return seen

    providers: list[Provider] = []
    for name in settings.llm_provider_order:
        if name == "groq" and settings.groq_api_key:
            for model in models(settings.groq_model, settings.groq_models):
                providers.append(GroqProvider(settings.groq_api_key, model))
        elif name == "gemini" and settings.gemini_api_key:
            for model in models(settings.gemini_model, settings.gemini_models):
                providers.append(GeminiProvider(settings.gemini_api_key, model))
    return providers
