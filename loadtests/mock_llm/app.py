"""Deterministic OpenAI compatible mock LLM for infrastructure load testing (LOAD-05).

The service exists so that load tests can exercise our own pipeline without
spending provider quota. It never calls a model.

Token counts are an estimate from character length divided by 4. They are not
tokenizer output. Results produced against this service must be labelled as
mock runs and must never be reported as LLM performance (LOAD-05, LOAD-08).
"""

from __future__ import annotations

import asyncio
import os
import re
import threading
import time
import uuid
from typing import Any

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

SERVICE_NAME = "mock-llm"
SERVICE_VERSION = "1.0.0"
DEFAULT_MODEL = "mock-llm-1"
CHARS_PER_TOKEN = 4
VALID_MODES = ("ok", "500", "429", "slow")

app = FastAPI(
    title="Mock LLM",
    version=SERVICE_VERSION,
    description="Deterministic OpenAI compatible stub for infrastructure load tests.",
)

_metrics_lock = threading.Lock()
_metrics: dict[str, int] = {}


def _inc(name: str) -> None:
    with _metrics_lock:
        _metrics[name] = _metrics.get(name, 0) + 1


def _add(name: str, value: int) -> None:
    with _metrics_lock:
        _metrics[name] = _metrics.get(name, 0) + value


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if raw == "":
        return default
    try:
        return max(0, int(raw))
    except ValueError:
        return default


def estimate_tokens(text: str) -> int:
    """Return the documented token estimate: character length divided by 4.

    Empty text is 0 tokens. Non-empty text rounds down, with a floor of 1 so a
    word is never reported as zero tokens.
    """
    if not text:
        return 0
    return max(1, len(text) // CHARS_PER_TOKEN)


class ChatMessage(BaseModel):
    role: str = "user"
    content: Any = ""


class ChatCompletionRequest(BaseModel):
    model: str | None = None
    messages: list[ChatMessage] = Field(default_factory=list)


_CONTEXT_PATTERNS = (
    re.compile(r'"chunk_id"\s*:\s*"([^"]+)"'),
    re.compile(r"chunk_id\s*[:=]\s*([A-Za-z0-9._:-]+)"),
    re.compile(r"\[(?:chunk[_:]?)([A-Za-z0-9._:-]+)\]"),
)


def find_context_chunk_id(prompt: str) -> str | None:
    """Return the first context block id present in the prompt, if any."""
    for pattern in _CONTEXT_PATTERNS:
        match = pattern.search(prompt)
        if match:
            return match.group(1)
    return None


def build_answer(prompt: str) -> str:
    chunk_id = find_context_chunk_id(prompt)
    if chunk_id:
        return (
            f"Mock answer citing context {chunk_id}. "
            "This text is produced by a deterministic stub for infrastructure "
            "testing, not by a language model."
        )
    return (
        "Mock answer with no citable context. "
        "This text is produced by a deterministic stub for infrastructure "
        "testing, not by a language model."
    )


def _prompt_text(messages: list[ChatMessage]) -> str:
    parts: list[str] = []
    for message in messages:
        if isinstance(message.content, str):
            parts.append(message.content)
        elif isinstance(message.content, list):
            for item in message.content:
                if isinstance(item, dict) and isinstance(item.get("text"), str):
                    parts.append(item["text"])
    return "\n".join(parts)


def _openai_error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "message": message,
                "type": "mock_llm_error",
                "code": code,
            }
        },
    )


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "service": SERVICE_NAME,
        "status": "ok",
        "version": SERVICE_VERSION,
        "mode": os.environ.get("MOCK_LLM_MODE", "ok"),
    }


@app.get("/metrics")
def metrics() -> PlainTextResponse:
    with _metrics_lock:
        snapshot = dict(_metrics)
    lines = [
        "# HELP mock_llm_requests_total Requests served, labelled by mode and status class.",
        "# TYPE mock_llm_requests_total counter",
    ]
    for key in sorted(snapshot):
        if key.startswith("requests|"):
            _, mode, status = key.split("|")
            lines.append(
                f'mock_llm_requests_total{{mode="{mode}",status="{status}"}} {snapshot[key]}'
            )
    lines += [
        "# HELP mock_llm_estimated_prompt_tokens_total Estimated prompt tokens (characters divided by 4).",
        "# TYPE mock_llm_estimated_prompt_tokens_total counter",
        f"mock_llm_estimated_prompt_tokens_total {snapshot.get('prompt_tokens', 0)}",
        "# HELP mock_llm_estimated_completion_tokens_total Estimated completion tokens (characters divided by 4).",
        "# TYPE mock_llm_estimated_completion_tokens_total counter",
        f"mock_llm_estimated_completion_tokens_total {snapshot.get('completion_tokens', 0)}",
    ]
    return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain")


@app.post("/v1/chat/completions")
async def chat_completions(
    request: Request,
    x_mock_mode: str | None = Header(default=None),
    x_mock_retry_after: str | None = Header(default=None),
) -> Any:
    raw = await request.json()
    try:
        payload = ChatCompletionRequest.model_validate(raw)
    except Exception:
        _record("error", "400")
        return _openai_error(400, "invalid_request", "Body does not match the chat completion shape.")

    mode = (x_mock_mode or os.environ.get("MOCK_LLM_MODE", "ok")).strip().lower()
    if mode not in VALID_MODES:
        _record("error", "400")
        return _openai_error(
            400,
            "invalid_mode",
            f"Unknown mock mode. Expected one of: {', '.join(VALID_MODES)}.",
        )

    if mode == "500":
        _record("500", "500")
        return _openai_error(500, "mock_upstream_error", "Injected upstream error from the mock LLM.")

    if mode == "429":
        _record("429", "429")
        header_value = (x_mock_retry_after or os.environ.get("MOCK_LLM_RETRY_AFTER", "1")).strip()
        try:
            retry_after = max(0, int(header_value))
        except ValueError:
            retry_after = 0
        response = _openai_error(429, "mock_rate_limited", "Injected rate limit from the mock LLM.")
        response.headers["Retry-After"] = str(retry_after)
        return response

    if mode == "slow":
        await asyncio.sleep(_env_int("MOCK_LLM_SLOW_MS", 3000) / 1000.0)
    else:
        latency_ms = _env_int("MOCK_LLM_LATENCY_MS", 0)
        if latency_ms:
            await asyncio.sleep(latency_ms / 1000.0)

    prompt = _prompt_text(payload.messages)
    answer = build_answer(prompt)
    prompt_tokens = estimate_tokens(prompt)
    completion_tokens = estimate_tokens(answer)
    _record("ok", "200")
    _add("prompt_tokens", prompt_tokens)
    _add("completion_tokens", completion_tokens)

    return {
        "id": f"chatcmpl-mock-{uuid.uuid4().hex}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": payload.model or DEFAULT_MODEL,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": answer},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }


def _record(mode: str, status: str) -> None:
    _inc(f"requests|{mode}|{status}")
