"""Egress redaction before any external provider call (GRD-06, ADR-0016).

Pattern set is deliberately narrow and anchored so policy language is not
mangled: generic words such as "account", "card" or "phone" pass through, while
formatted identifiers do not. If detection raises, the caller must refuse the
provider call rather than send raw content: RedactionError is that typed refusal.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Order matters: national id and IBAN before the broader card pattern, email
# before anything else, phone last so card-like digit groups are already gone.
PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "EMAIL",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ),
    (
        "CNIC",
        re.compile(r"\b\d{5}-\d{7}-\d\b"),
    ),
    (
        "IBAN",
        re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b"),
    ),
    (
        "CARD",
        re.compile(r"\b(?:\d{4}[ -]?){3}\d{1,7}\b"),
    ),
    (
        "PHONE",
        re.compile(
            r"(?:\+92[ -]?\d{3}[ -]?\d{7}\b"
            r"|\+?\d{1,3}[ -]\(?\d{2,4}\)?[ -]\d{3,4}[ -]\d{4}\b"
            r"|\b0\d{2,4}[ -]\d{6,8}\b"
            r"|\b03\d{2}[ -]?\d{7}\b)"
        ),
    ),
)


class RedactionError(Exception):
    """Typed refusal: redaction could not be completed, so egress is blocked."""

    code = "EGRESS_REDACTION_FAILED"
    error_type = "internal"


@dataclass(frozen=True)
class RedactionResult:
    text: str
    replacements: int
    version: str


class Redactor:
    def __init__(self, version: str) -> None:
        self.version = version

    def redact(self, text: str) -> RedactionResult:
        if text is None:
            raise RedactionError("redaction received no text")
        try:
            cleaned = text
            replacements = 0
            for label, pattern in PATTERNS:
                cleaned, hits = pattern.subn(f"[REDACTED_{label}]", cleaned)
                replacements += hits
            return RedactionResult(
                text=cleaned, replacements=replacements, version=self.version
            )
        except RedactionError:
            raise
        except Exception as exc:  # noqa: BLE001 - any detector fault blocks egress
            raise RedactionError("redaction engine failed") from exc

    def redact_messages(self, messages: list[dict]) -> tuple[list[dict], int]:
        cleaned: list[dict] = []
        total = 0
        for message in messages:
            content = message.get("content", "")
            result = self.redact(str(content))
            total += result.replacements
            cleaned.append({**message, "content": result.text})
        return cleaned, total
