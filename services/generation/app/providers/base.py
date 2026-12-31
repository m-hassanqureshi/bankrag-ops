"""Provider interface shared by every LLM backend."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class ProviderResult:
    text: str
    input_tokens: int
    output_tokens: int
    model: str
    provider: str


class ProviderError(Exception):
    """Typed provider failure. Never carries prompt text or credentials."""

    def __init__(
        self,
        provider: str,
        message: str,
        *,
        status: int | None = None,
        code: str = "UPSTREAM_ERROR",
        retryable: bool = True,
        retry_after_s: float | None = None,
        quota_exhausted: bool = False,
    ) -> None:
        super().__init__(f"{provider}: {message}")
        self.provider = provider
        self.message = message
        self.status = status
        self.code = code
        self.retryable = retryable
        self.retry_after_s = retry_after_s
        self.quota_exhausted = quota_exhausted


@runtime_checkable
class Provider(Protocol):
    name: str
    model: str

    async def complete(
        self, messages: list[dict], timeout: float, max_tokens: int
    ) -> ProviderResult: ...
