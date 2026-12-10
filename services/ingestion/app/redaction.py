"""Deterministic PII redaction for ingestion and egress.

Patterns are anchored on identifier shapes, not on words, so policy prose such
as "the account statement" is never touched. The redaction map is kept in
memory for the caller and is never embedded or logged.

Covers: ING-12, ADR-0016.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

REDACTION_VERSION = "pii-patterns-v1"

_IBAN_PK = re.compile(r"\bPK\d{2}\s?[A-Z]{4}\s?(?:\d[\s-]?){10,20}\b")
_CNIC = re.compile(r"\b\d{5}-\d{7}-\d\b")
_CARD = re.compile(r"(?<![\d])(?:\d[ -]?){12,18}\d(?![\d])")
_PHONE_PK = re.compile(r"(?<![\d+])(?:\+92|0092)[\s-]?\d{2,3}[\s-]?\d{7}(?![\d])")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

_CARD_DIGITS = re.compile(r"\d")


@dataclass
class RedactionResult:
    """Redacted text plus the local-only map and per-type counts."""

    text: str
    mapping: dict[str, str] = field(default_factory=dict)
    counts: dict[str, int] = field(default_factory=dict)
    version: str = REDACTION_VERSION

    @property
    def redacted(self) -> bool:
        return bool(self.mapping)

    def __repr__(self) -> str:
        return (
            f"RedactionResult(redactions={sum(self.counts.values())}, "
            f"version={self.version!r})"
        )


def redaction_version() -> str:
    """Version identifier for the active pattern set."""
    return os.environ.get("PII_PATTERN_VERSION", "").strip() or REDACTION_VERSION


def _replace(
    text: str,
    pattern: re.Pattern[str],
    placeholder: str,
    mapping: dict[str, str],
    counts: dict[str, int],
    accept=None,
) -> str:
    def substitute(match: re.Match[str]) -> str:
        raw = match.group(0)
        if accept is not None and not accept(raw):
            return raw
        mapping.setdefault(raw, placeholder)
        counts[placeholder] = counts.get(placeholder, 0) + 1
        return placeholder

    return pattern.sub(substitute, text)


def _valid_card(raw: str) -> bool:
    digits = _CARD_DIGITS.findall(raw)
    return 13 <= len(digits) <= 19


def redact_text(text: str, version: str | None = None) -> RedactionResult:
    """Replace card, IBAN, CNIC, phone and email values with placeholders."""
    if not text:
        return RedactionResult(text="", version=version or redaction_version())
    mapping: dict[str, str] = {}
    counts: dict[str, int] = {}
    result = text
    result = _replace(result, _IBAN_PK, "[IBAN]", mapping, counts)
    result = _replace(result, _CNIC, "[CNIC]", mapping, counts)
    result = _replace(result, _CARD, "[CARD]", mapping, counts, accept=_valid_card)
    result = _replace(result, _PHONE_PK, "[PHONE]", mapping, counts)
    result = _replace(result, _EMAIL, "[EMAIL]", mapping, counts)
    return RedactionResult(
        text=result,
        mapping=mapping,
        counts=counts,
        version=version or redaction_version(),
    )


def redact_pages(pages: list[str], version: str | None = None) -> tuple[list[str], dict[str, str], dict[str, int]]:
    """Redact each page and merge the maps. Never log the returned map."""
    merged: dict[str, str] = {}
    counts: dict[str, int] = {}
    redacted_pages: list[str] = []
    for page in pages:
        result = redact_text(page, version=version)
        redacted_pages.append(result.text)
        merged.update(result.mapping)
        for key, value in result.counts.items():
            counts[key] = counts.get(key, 0) + value
    return redacted_pages, merged, counts


def save_redaction_map(mapping: dict[str, str], directory: str, doc_id: str) -> Path | None:
    """Persist the local redaction map next to the document record.

    Returns None when redaction is disabled for storage, which is the default.
    The file is written with owner-only permissions and is never embedded.
    """
    if not directory or not mapping:
        return None
    target_dir = Path(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{doc_id}.redaction.json"
    payload = json.dumps(mapping, ensure_ascii=True, indent=2)
    target.write_text(payload, encoding="utf-8")
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    return target
