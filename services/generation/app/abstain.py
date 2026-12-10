"""Abstention rules (QRY-07).

Reason codes:
- NO_CONTEXT: no chunks were supplied or none fitted the prompt budget.
- LOW_SCORE: the best chunk score is below the configured threshold.
- OUT_OF_SCOPE: an input rail decided the question is outside the domain.
- RAIL_BLOCK: a rail blocked the request or the answer.
- PROVIDER_UNAVAILABLE: no provider could answer (surfaced as a typed 503).

An abstained response always has answer null and citations [].
"""

from __future__ import annotations

import re

NO_CONTEXT = "NO_CONTEXT"
LOW_SCORE = "LOW_SCORE"
OUT_OF_SCOPE = "OUT_OF_SCOPE"
RAIL_BLOCK = "RAIL_BLOCK"
PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"

REASONS = (
    NO_CONTEXT,
    LOW_SCORE,
    OUT_OF_SCOPE,
    RAIL_BLOCK,
    PROVIDER_UNAVAILABLE,
)

from .prompt import NO_ANSWER_TOKEN  # noqa: E402  (kept after reason constants)

_NO_ANSWER_RE = re.compile(rf"^\s*{re.escape(NO_ANSWER_TOKEN)}\b", re.IGNORECASE)


def chunk_abstention(chunks: list[dict], score_threshold: float) -> str | None:
    """Return an abstention reason based on the supplied chunks, or None."""
    if not chunks:
        return NO_CONTEXT
    if score_threshold > 0:
        best = max(float(chunk.get("score") or 0.0) for chunk in chunks)
        if best < score_threshold:
            return LOW_SCORE
    return None


def is_no_answer(answer: str | None) -> bool:
    if answer is None:
        return True
    stripped = answer.strip()
    if not stripped:
        return True
    return bool(_NO_ANSWER_RE.match(stripped))
