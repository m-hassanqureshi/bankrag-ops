"""Token counting and context budget enforcement.

Budget rule: the rendered prompt must not exceed
int(context_window_tokens * context_budget_utilization_max) tokens. Chunks are
considered best score first. A chunk is either rendered whole or dropped whole:
a chunk is never split, and a dropped chunk is never cited.

The counter prefers tiktoken. If the encoding files are not available offline the
counter falls back to a deterministic word/punctuation estimate so the service
still starts; the active counter is exposed on the instance.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

_WORD_RE = re.compile(r"\w+|[^\w\s]", re.UNICODE)


def context_budget_tokens(
    window_tokens: int, utilization_max: float, reserved_output_tokens: int = 0
) -> int:
    """Return the number of prompt tokens allowed under the configured ceiling."""
    if window_tokens <= 0:
        raise ValueError("context window must be positive")
    if not 0 < utilization_max <= 1:
        raise ValueError("context budget utilization must be in (0, 1]")
    if reserved_output_tokens < 0:
        raise ValueError("reserved output tokens must not be negative")
    usable = int(math.floor(window_tokens * utilization_max))
    return max(0, usable - reserved_output_tokens)


class TokenCounter:
    """Deterministic token counter with an offline fallback."""

    def __init__(self, encoding_name: str = "cl100k_base") -> None:
        self.encoding_name = encoding_name
        self.backend = "tiktoken"
        self._encoding = None
        try:  # pragma: no cover - depends on the local tiktoken cache
            import tiktoken

            self._encoding = tiktoken.get_encoding(encoding_name)
        except Exception:  # noqa: BLE001 - offline or tiktoken missing
            self._encoding = None
            self.backend = "fallback"

    def count(self, text: str) -> int:
        if not text:
            return 0
        if self._encoding is not None:
            return len(self._encoding.encode(text))
        # Fallback: one token per word plus one per punctuation mark. Slightly
        # conservative for English policy text, and stable across runs.
        return len(_WORD_RE.findall(text))


@dataclass(frozen=True)
class BudgetSelection:
    kept: list[dict]
    dropped: list[dict]
    prompt_tokens: int
    budget_tokens: int

    @property
    def used_chunk_ids(self) -> list[str]:
        return [chunk["chunk_id"] for chunk in self.kept]


def rank_chunks(chunks: list[dict]) -> list[dict]:
    """Best score first, stable for equal scores, never mutating the input."""
    return sorted(chunks, key=lambda chunk: float(chunk.get("score", 0.0)), reverse=True)
