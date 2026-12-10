"""GRD-06, ADR-0016: identifiers are redacted before egress; generic policy text
is left intact; a failed redaction raises a typed refusal."""

from __future__ import annotations

import importlib.util
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
GEN = ROOT / "services" / "generation"
PACKAGE = "generation_app"
if PACKAGE not in sys.modules:
    spec = importlib.util.spec_from_file_location(
        PACKAGE,
        GEN / "app" / "__init__.py",
        submodule_search_locations=[str(GEN / "app")],
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[PACKAGE] = module
    spec.loader.exec_module(module)

from generation_app.egress import RedactionError, Redactor  # noqa: E402


@pytest.fixture()
def redactor() -> Redactor:
    return Redactor(version="pii-test")


def test_card_number_is_redacted(redactor):
    result = redactor.redact("Card 4111 1111 1111 1111 was used.")
    assert "4111" not in result.text
    assert "[REDACTED_CARD]" in result.text
    assert result.replacements == 1
    assert result.version == "pii-test"


def test_cnic_is_redacted(redactor):
    result = redactor.redact("CNIC 35202-1234567-1 on file.")
    assert "35202-1234567-1" not in result.text
    assert "[REDACTED_CNIC]" in result.text


def test_iban_is_redacted(redactor):
    result = redactor.redact("Send to PK36SCBL0000001123456702 today.")
    assert "PK36SCBL0000001123456702" not in result.text
    assert "[REDACTED_IBAN]" in result.text


def test_phone_number_is_redacted(redactor):
    result = redactor.redact("Call +92 300 1234567 before noon.")
    assert "+92 300 1234567" not in result.text
    assert "[REDACTED_PHONE]" in result.text


def test_email_is_redacted(redactor):
    result = redactor.redact("Write to customer.support@example.test now.")
    assert "customer.support@example.test" not in result.text
    assert "[REDACTED_EMAIL]" in result.text


def test_multiple_identifiers_in_one_prompt_are_all_redacted(redactor):
    text = (
        "Email a.b@example.test, CNIC 35202-1234567-1, card 4111111111111111, "
        "IBAN PK36SCBL0000001123456702, phone 03001234567."
    )
    result = redactor.redact(text)
    for label in ("EMAIL", "CNIC", "CARD", "IBAN", "PHONE"):
        assert f"[REDACTED_{label}]" in result.text
    assert "35202-1234567-1" not in result.text
    assert "4111111111111111" not in result.text
    assert "PK36SCBL0000001123456702" not in result.text
    assert "03001234567" not in result.text
    assert result.replacements == 5


def test_generic_policy_text_is_not_redacted(redactor):
    text = (
        "The account holder must maintain a minimum balance of 5000. "
        "The card replacement fee applies from 2024-01-15. "
        "Contact the branch for account, card and phone updates."
    )
    result = redactor.redact(text)
    assert result.replacements == 0
    assert result.text == text


def test_negative_cases_for_identifier_shapes(redactor):
    for text in (
        "The account number is printed on the statement.",
        "Fees effective 2026-12-10 under schedule 2.",
        "Reference 12345 and clause 6.2 apply.",
        "Balance 12,500.75 is above the threshold.",
    ):
        result = redactor.redact(text)
        assert result.replacements == 0, text


def test_redact_messages_covers_every_message(redactor):
    messages = [
        {"role": "system", "content": "No identifiers here."},
        {"role": "user", "content": "My CNIC is 35202-1234567-1."},
    ]
    cleaned, total = redactor.redact_messages(messages)
    assert total == 1
    assert "35202-1234567-1" not in cleaned[1]["content"]
    assert cleaned[0] == messages[0]


def test_redaction_failure_is_a_typed_refusal(redactor):
    with pytest.raises(RedactionError) as excinfo:
        redactor.redact(None)  # type: ignore[arg-type]
    assert excinfo.value.code == "EGRESS_REDACTION_FAILED"
