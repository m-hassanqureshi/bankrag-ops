"""QRY-04: prompt built from retrieved chunks only, versioned and budget aware."""

from __future__ import annotations

import importlib.util
import pathlib
import sys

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

from generation_app.prompt import NO_ANSWER_TOKEN, PromptBuilder  # noqa: E402


def chunk(chunk_id: str, text: str, score: float = 0.9, page: int = 2) -> dict:
    return {
        "chunk_id": chunk_id,
        "doc_id": f"doc-{chunk_id}",
        "bank": "test-bank",
        "doc_type": "schedule_of_charges",
        "title": f"Title {chunk_id}",
        "url": "https://example.test/doc.pdf",
        "effective_date": "2026-01-01",
        "page": page,
        "section": f"Section {chunk_id}",
        "chunk_index": 0,
        "text": text,
        "score": score,
    }


def build(question: str, chunks: list[dict]) -> dict:
    result = PromptBuilder(version="prompt-test").build(question, chunks)
    return {
        "system": result.messages[0]["content"],
        "user": result.messages[1]["content"],
        "result": result,
    }


def test_prompt_contains_only_retrieved_chunks():
    supplied = [chunk("a", "Alpha fee is 100."), chunk("b", "Beta fee is 200.", score=0.8)]
    rendered = build("What is the fee?", supplied)
    combined = rendered["system"] + rendered["user"]
    assert "Alpha fee is 100." in combined
    assert "Beta fee is 200." in combined
    assert "Gamma fee is 300." not in combined
    assert len(rendered["result"].used_chunks) == 2


def test_context_blocks_carry_doc_metadata_and_numbers():
    rendered = build("What is the fee?", [chunk("a", "Alpha fee is 100.", page=7)])
    user = rendered["user"]
    assert "[1]" in user
    assert "doc_id: doc-a" in user
    assert "page: 7" in user
    assert "section: Section a" in user
    assert "title: Title a" in user


def test_prompt_states_grounding_rule_and_no_answer_token():
    rendered = build("What is the fee?", [chunk("a", "Alpha fee is 100.")])
    system = rendered["system"]
    assert "Answer only using the CONTEXT" in system
    assert NO_ANSWER_TOKEN in system
    assert "Never cite a block number that is not present" in system


def test_prompt_states_comparison_and_missing_bank_rules():
    rendered = build("Compare HBL and UBL fees", [chunk("a", "Alpha fee is 100.")])
    system = rendered["system"]
    assert "answer per bank" in system
    assert "indexed documents do not cover it" in system
    assert "Do not recommend a best bank" in system


def test_prompt_version_is_recorded_and_rendered():
    rendered = build("What is the fee?", [chunk("a", "Alpha fee is 100.")])
    assert rendered["result"].prompt_version == "prompt-test"
    assert "Prompt template version: prompt-test" in rendered["system"]


def test_question_is_included_once_and_blocks_are_ordered_by_score():
    rendered = build(
        "How much is the fee?",
        [chunk("low", "Low block.", score=0.1), chunk("high", "High block.", score=0.9)],
    )
    user = rendered["user"]
    assert user.count("How much is the fee?") == 1
    assert user.index("High block.") < user.index("Low block.")
    assert rendered["result"].used_chunks[0]["chunk_id"] == "high"


def test_duplicate_chunk_ids_are_rendered_once():
    rendered = build(
        "What is the fee?",
        [chunk("a", "Alpha fee is 100."), chunk("a", "Alpha fee is 100.")],
    )
    assert rendered["user"].count("Alpha fee is 100.") == 1
    assert len(rendered["result"].used_chunks) == 1
