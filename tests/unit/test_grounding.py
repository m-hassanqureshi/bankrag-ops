"""Grounding check: entity and number coverage against supplied chunks."""

import importlib.util
import pathlib
import sys

GENERATION = pathlib.Path(__file__).resolve().parents[2] / "services" / "generation"
MODULE = GENERATION / "app" / "grounding.py"


def load_grounding():
    sys.path.insert(0, str(GENERATION))
    spec = importlib.util.spec_from_file_location("grounding_under_test", MODULE)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def chunk(text: str, title: str = "HBL Schedule of Bank Charges") -> dict:
    return {"text": text, "title": title, "section": "12 Duplicate Statements", "doc_id": "hbl-sobc-2027h1"}


def test_missing_place_is_reported():
    grounding = load_grounding()
    missing = grounding.unsupported_terms(
        "What is the annual fee for a platinum safe deposit box in Gilgit?",
        [chunk("Duplicate statements are provided on request from the customer.")],
    )
    assert "Gilgit" in missing


def test_present_entity_is_not_reported():
    grounding = load_grounding()
    missing = grounding.unsupported_terms(
        "What did the addendum change for the Roshan Digital Account?",
        [chunk("Part W HBL Roshan Digital Account addendum waives the remittance fee.")],
    )
    assert missing == []


def test_numbers_compare_without_separators():
    grounding = load_grounding()
    assert grounding.unsupported_terms("Is the fee 45,000?", [chunk("The fee is 45000 rupees.")]) == []
    assert grounding.unsupported_terms("Is the fee 45,000?", [chunk("The fee is 40,000 rupees.")]) == ["45,000"]


def test_question_words_are_ignored():
    grounding = load_grounding()
    assert grounding.unsupported_terms(
        "What are the charges?",
        [chunk("Charges are listed in the schedule.")],
    ) == []


def test_quoted_phrase_is_checked():
    grounding = load_grounding()
    missing = grounding.unsupported_terms(
        'What does "free send model" mean?',
        [chunk("Remittance under Free Send Model is free.")],
    )
    assert missing == []
