"""QRY-10: the context budget drops whole low-score chunks, never splits a chunk
and never produces a citation for a dropped chunk."""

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

from generation_app.abstain import NO_CONTEXT, chunk_abstention  # noqa: E402
from generation_app.budget import context_budget_tokens  # noqa: E402
from generation_app.citations import build_citations  # noqa: E402
from generation_app.prompt import PromptBuilder  # noqa: E402


class CharCounter:
    """One token per character: exact, deterministic arithmetic for the test."""

    def count(self, text: str) -> int:
        return len(text)


def chunk(chunk_id: str, text: str, score: float) -> dict:
    return {
        "chunk_id": chunk_id,
        "doc_id": f"doc-{chunk_id}",
        "bank": "test-bank",
        "doc_type": "terms",
        "title": f"Title {chunk_id}",
        "url": "https://example.test/doc.pdf",
        "effective_date": None,
        "page": 1,
        "section": None,
        "chunk_index": 0,
        "text": text,
        "score": score,
    }


def test_budget_utilization_ceiling():
    assert context_budget_tokens(1000, 0.8) == 800
    assert context_budget_tokens(1000, 0.5) == 500
    assert context_budget_tokens(1000, 0.8, reserved_output_tokens=100) == 700


def test_lowest_scored_chunk_is_dropped_when_budget_is_tight():
    builder = PromptBuilder(version="prompt-test", counter=CharCounter())
    high = chunk("high", "High score block with the fee.", 0.9)
    low = chunk("low", "Low score block that does not fit at all.", 0.1)

    full = builder.build("fee?", [high, low], budget_tokens=100_000)
    budget = full.prompt_tokens - 1

    limited = builder.build("fee?", [high, low], budget_tokens=budget)

    assert [item["chunk_id"] for item in limited.used_chunks] == ["high"]
    assert [item["chunk_id"] for item in limited.dropped_chunks] == ["low"]
    assert limited.prompt_tokens <= budget <= full.prompt_tokens


def test_dropped_chunk_is_absent_from_prompt_and_never_cited():
    builder = PromptBuilder(version="prompt-test", counter=CharCounter())
    high = chunk("high", "High score block with the fee.", 0.9)
    low = chunk("low", "Low score block that does not fit at all.", 0.1)
    full = builder.build("fee?", [high, low], budget_tokens=100_000)
    limited = builder.build("fee?", [high, low], budget_tokens=full.prompt_tokens - 1)

    user = limited.messages[1]["content"]
    assert high["text"] in user
    assert low["text"] not in user

    citations = build_citations(limited.used_chunks, [high, low])
    ids = {citation["chunk_id"] for citation in citations}
    assert ids == {"high"}
    assert "low" not in ids


def test_kept_chunk_text_is_never_split():
    builder = PromptBuilder(version="prompt-test", counter=CharCounter())
    high = chunk("high", "High score block with the fee and a long tail.", 0.9)
    full = builder.build("fee?", [high], budget_tokens=100_000)
    for budget in range(full.prompt_tokens - 10, full.prompt_tokens):
        result = builder.build("fee?", [high], budget_tokens=budget)
        for kept in result.used_chunks:
            assert kept["text"] == high["text"]
            assert kept["text"] in result.messages[1]["content"]


def test_empty_kept_set_means_no_context_abstention():
    builder = PromptBuilder(version="prompt-test", counter=CharCounter())
    result = builder.build("fee?", [chunk("a", "Some text.", 0.5)], budget_tokens=0)
    assert result.used_chunks == []
    assert chunk_abstention(result.used_chunks, 0.0) == NO_CONTEXT


def test_score_based_abstention_uses_best_chunk():
    low = chunk("a", "weak match", 0.2)
    assert chunk_abstention([low], 0.5) == "LOW_SCORE"
    assert chunk_abstention([low], 0.1) is None
    assert chunk_abstention([], 0.5) == NO_CONTEXT
