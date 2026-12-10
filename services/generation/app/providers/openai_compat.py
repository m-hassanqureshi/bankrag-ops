"""OpenAI-compatible chat completions provider using httpx only.

No SDK. The only differences between vendors are the base URL and the key, so a
single implementation covers Groq, Gemini's OpenAI-compatible endpoint and the
local mock LLM used by the load test.
"""

from __future__ import annotations

from typing import Callable

import httpx

from .base import ProviderError, ProviderResult


def chat_completions_url(base_url: str) -> str:
    """Resolve a chat completions URL from a base URL or a full endpoint."""
    url = base_url.rstrip("/")
    if url.endswith("/chat/completions"):
        return url
    if url.endswith("/v1"):
        return f"{url}/chat/completions"
    return f"{url}/v1/chat/completions"


def _retry_after(response: httpx.Response) -> float | None:
    raw = response.headers.get("retry-after")
    if not raw:
        return None
    try:
        return max(0.0, float(raw.strip()))
    except ValueError:
        # HTTP-date form is not supported; the next attempt uses plain backoff.
        return None


class OpenAICompatibleProvider:
    name = "openai-compatible"

    def __init__(
        self,
        name: str,
        model: str,
        base_url: str,
        api_key: str | None = None,
        client_factory: Callable[[], httpx.AsyncClient] | None = None,
    ) -> None:
        self.name = name
        self.model = model
        self.key = f"{name}:{model}"
        self.endpoint = chat_completions_url(base_url)
        self._api_key = api_key
        self._client_factory = client_factory or (
            lambda: httpx.AsyncClient(timeout=None)
        )

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    async def complete(
        self, messages: list[dict], timeout: float, max_tokens: int
    ) -> ProviderResult:
        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0,
            "stream": False,
        }
        try:
            async with self._client_factory() as client:
                response = await client.post(
                    self.endpoint,
                    json=payload,
                    headers=self._headers(),
                    timeout=timeout,
                )
        except httpx.TimeoutException as exc:
            raise ProviderError(
                self.name, "request timed out", code="UPSTREAM_TIMEOUT"
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                self.name, f"transport error {type(exc).__name__}", code="UPSTREAM_ERROR"
            ) from exc

        if response.status_code >= 400:
            raise self._http_error(response)

        try:
            body = response.json()
            content = body["choices"][0]["message"]["content"]
            usage = body.get("usage") or {}
            resolved_model = body.get("model") or self.model
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError(
                self.name,
                "malformed provider response",
                status=response.status_code,
                code="UPSTREAM_BAD_RESPONSE",
                retryable=False,
            ) from exc

        return ProviderResult(
            text=str(content or ""),
            input_tokens=int(usage.get("prompt_tokens") or 0),
            output_tokens=int(usage.get("completion_tokens") or 0),
            model=str(resolved_model),
            provider=self.name,
        )

    def _http_error(self, response: httpx.Response) -> ProviderError:
        status = response.status_code
        if status == 429:
            try:
                body_text = response.text.lower()
            except Exception:  # noqa: BLE001 - body is diagnostic only
                body_text = ""
            quota_markers = (
                "tokens per day",
                "tpd",
                "requests per day",
                "exceeded your current quota",
                "daily limit",
                "per day",
            )
            return ProviderError(
                self.name,
                "provider rate limited",
                status=status,
                code="RATE_LIMITED",
                retryable=True,
                retry_after_s=_retry_after(response),
                quota_exhausted=any(marker in body_text for marker in quota_markers),
            )
        if status == 401 or status == 403:
            return ProviderError(
                self.name,
                "provider rejected credentials",
                status=status,
                code="UPSTREAM_AUTH",
                retryable=False,
            )
        if status >= 500:
            return ProviderError(
                self.name,
                f"provider returned {status}",
                status=status,
                code="UPSTREAM_5XX",
                retryable=True,
            )
        return ProviderError(
            self.name,
            f"provider returned {status}",
            status=status,
            code="UPSTREAM_4XX",
            retryable=False,
        )
