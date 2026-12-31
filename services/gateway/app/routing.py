"""Pure routing helpers for multi-bank retrieval fan-out."""

from __future__ import annotations

import re

_BANK_PATTERNS = (
    ("HBL", re.compile(r"\bhbl\b", re.IGNORECASE)),
    ("UBL", re.compile(r"\bubl\b", re.IGNORECASE)),
    ("SBP", re.compile(r"\bsbp\b", re.IGNORECASE)),
)
COMPARE_PATTERN = re.compile(
    r"\b(compare|comparison|versus|vs|highest|lowest|cheapest|"
    r"most expensive|which bank|better|best|worst|difference|differ)\b",
    re.IGNORECASE,
)
KNOWN_BANKS = ("HBL", "UBL", "SBP")


def banks_in_question(question: str) -> list[str]:
    """Bank codes named in the question, in stable order."""
    return [code for code, pattern in _BANK_PATTERNS if pattern.search(question)]


def retrieval_banks(question: str) -> list[str]:
    """Banks to query: named banks, or all known banks for comparison questions."""
    named = banks_in_question(question)
    if len(named) >= 2:
        return named
    if COMPARE_PATTERN.search(question):
        return list(KNOWN_BANKS)
    return named


def merge_bank_chunks(groups: list[list[dict]], top_k: int) -> list[dict]:
    """Interleave per-bank result lists so every named bank is represented."""
    merged: list[dict] = []
    seen: set[str] = set()
    position = 0
    while len(merged) < top_k:
        added = False
        for group in groups:
            if position < len(group):
                chunk = group[position]
                chunk_id = str(chunk.get("chunk_id", ""))
                if chunk_id not in seen:
                    seen.add(chunk_id)
                    merged.append(chunk)
                added = True
        if not added:
            break
        position += 1
    return merged[:top_k]
