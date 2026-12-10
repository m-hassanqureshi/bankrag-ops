"""PII redaction: typed placeholders, negative cases, version source.

Covers: ING-12, ADR-0016.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))

from runtime import claim_app_package, release_app_package  # noqa: E402

claim_app_package()

from app.redaction import (  # noqa: E402
    REDACTION_VERSION,
    redact_pages,
    redact_text,
    redaction_version,
)

release_app_package()


def test_card_number_is_replaced_with_placeholder():
    result = redact_text("Card 4111 1111 1111 1111 was used.")
    assert "4111" not in result.text
    assert "[CARD]" in result.text
    assert result.counts["[CARD]"] == 1
    assert "4111 1111 1111 1111" in result.mapping


def test_contiguous_card_number_is_replaced():
    result = redact_text("Ref 4111111111111111 at the terminal.")
    assert result.text == "Ref [CARD] at the terminal."


def test_cnic_is_replaced():
    result = redact_text("CNIC 35202-1234567-1 on file.")
    assert "35202-1234567-1" not in result.text
    assert "[CNIC]" in result.text


def test_pk_iban_is_replaced():
    result = redact_text("Transfer to PK36SCBL0000001123456702 before close.")
    assert "PK36SCBL0000001123456702" not in result.text
    assert "[IBAN]" in result.text


def test_pakistani_phone_is_replaced():
    result = redact_text("Call +92 300 1234567 for support.")
    assert "+92 300 1234567" not in result.text
    assert "[PHONE]" in result.text


def test_email_is_replaced():
    result = redact_text("Write to complaints@example-bank.test today.")
    assert "complaints@example-bank.test" not in result.text
    assert "[EMAIL]" in result.text


def test_generic_policy_wording_is_not_redacted():
    text = "The account statement describes the account maintenance fee."
    result = redact_text(text)
    assert result.text == text
    assert result.mapping == {}
    assert result.redacted is False


def test_short_numeric_reference_is_not_redacted():
    text = "Reference 12345678 was noted."
    result = redact_text(text)
    assert result.text == text


def test_redaction_version_comes_from_environment(monkeypatch):
    monkeypatch.setenv("PII_PATTERN_VERSION", "patterns-test-v9")
    assert redaction_version() == "patterns-test-v9"
    result = redact_text("Card 4111111111111111", version=redaction_version())
    assert result.version == "patterns-test-v9"


def test_default_version_is_stable():
    assert REDACTION_VERSION == "pii-patterns-v1"


def test_page_redaction_merges_counts_and_map():
    pages = ["Email a@b.test", "Call +92 321 7654321"]
    redacted, mapping, counts = redact_pages(pages)
    assert redacted[0] == "Email [EMAIL]"
    assert len(mapping) == 2
    assert counts["[EMAIL]"] == 1
    assert counts["[PHONE]"] == 1


def test_repr_never_contains_raw_identifier():
    result = redact_text("Card 4111 1111 1111 1111")
    assert "4111" not in repr(result)
