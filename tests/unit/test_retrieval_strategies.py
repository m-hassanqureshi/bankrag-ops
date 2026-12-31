"""Pure retrieval strategies: BM25, fusion and rerank. No backend needed."""

from __future__ import annotations

import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[2] / "services" / "retrieval"

for _name in [item for item in sys.modules if item == "app" or item.startswith("app.")]:
    del sys.modules[_name]
if str(SERVICE_DIR) in sys.path:
    sys.path.remove(str(SERVICE_DIR))
sys.path.insert(0, str(SERVICE_DIR))

from app import strategies  # noqa: E402


def _chunk(chunk_id: str, text: str, score: float = 0.0) -> dict:
    return {
        "chunk_id": chunk_id,
        "doc_id": "doc-1",
        "bank": "HBL",
        "doc_type": "schedule_of_charges",
        "title": "Schedule of charges",
        "url": "",
        "effective_date": None,
        "page": 1,
        "section": "Fees",
        "chunk_index": 0,
        "text": text,
        "score": score,
    }


def test_bm25_prefers_exact_fee_term_match():
    chunks = [
        _chunk("pos", "HBL POS transaction fee is 4 percent of amount."),
        _chunk("card", "Credit card annual fee applies to every customer."),
        _chunk("locker", "Locker annual rent is charged yearly."),
    ]
    ranked = strategies.search_bm25(chunks, "HBL POS transaction fee", top_k=2)
    assert [item["chunk_id"] for item in ranked] == ["pos", "card"]
    assert ranked[0]["score"] > ranked[1]["score"]


def test_bm25_returns_empty_when_no_term_matches():
    chunks = [_chunk("a", "Locker rent is charged yearly.")]
    assert strategies.search_bm25(chunks, "credit card fee", top_k=5) == []


def test_reciprocal_rank_fusion_combines_ranks_and_deduplicates():
    dense = [_chunk("a", "alpha", 0.9), _chunk("b", "beta", 0.8)]
    lexical = [_chunk("b", "beta", 7.0), _chunk("c", "gamma", 4.0)]
    fused = strategies.reciprocal_rank_fusion([dense, lexical], top_k=2)
    assert [item["chunk_id"] for item in fused] == ["b", "a"]
    assert fused[0]["score"] > fused[1]["score"]
    assert dense[0]["score"] == 0.9


def test_rerank_uses_query_term_coverage_and_numbers():
    query = "HBL POS fee 150"
    relevant = _chunk("relevant", "HBL POS fee is 150 rupees.", 0.2)
    unrelated = _chunk("unrelated", "Locker annual rent is charged yearly.", 0.9)
    ranked = strategies.rerank(query, [unrelated, relevant], top_k=2)
    assert ranked[0]["chunk_id"] == "relevant"


def test_tokenize_keeps_bank_codes_and_numbers():
    tokens = strategies.tokenize("HBL POS fee is PKR 150.50")
    assert "hbl" in tokens
    assert "pos" in tokens
    assert "150.50" in tokens
    assert "is" not in tokens


def test_cross_encoder_reranker_uses_scorer():
    class Scorer:
        def rerank(self, query, documents):
            assert query == "fee"
            assert len(documents) == 2
            return [0.1, 0.9]

    left = _chunk("left", "locker rent")
    right = _chunk("right", "HBL POS fee")
    ranked = strategies.CrossEncoderReranker("fake-model", scorer=Scorer()).rerank(
        "fee", [left, right], top_k=2
    )
    assert [item["chunk_id"] for item in ranked] == ["right", "left"]


def test_cross_encoder_reranker_falls_back_to_lexical():
    class BrokenScorer:
        def rerank(self, query, documents):
            raise RuntimeError("model unavailable")

    relevant = _chunk("relevant", "HBL POS fee 150")
    unrelated = _chunk("unrelated", "locker rent")
    ranked = strategies.CrossEncoderReranker("fake-model", scorer=BrokenScorer()).rerank(
        "HBL POS fee 150", [unrelated, relevant], top_k=2
    )
    assert ranked[0]["chunk_id"] == "relevant"


def test_merge_parent_chunks_appends_missing_parents_with_limit():
    child = _chunk("child", "table row")
    child["parent_chunk_id"] = "parent"
    child["score"] = 0.8
    parent = _chunk("parent", "section heading and table header")
    merged = strategies.merge_parent_chunks([child], {"parent": parent}, max_extra=2)
    assert [item["chunk_id"] for item in merged] == ["child", "parent"]
    assert merged[1]["score"] <= merged[0]["score"]

    present_parent = _chunk("parent", "already present")
    merged_again = strategies.merge_parent_chunks([child, present_parent], {"parent": parent}, max_extra=2)
    assert [item["chunk_id"] for item in merged_again] == ["child", "parent"]
    assert strategies.merge_parent_chunks([child], {"other": parent}, max_extra=2) == [child]
