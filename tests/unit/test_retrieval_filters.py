"""Unit tests for retrieval filter construction and configuration. No network."""

import sys
from datetime import datetime, timezone
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[2] / "services" / "retrieval"

for _name in [item for item in sys.modules if item == "app" or item.startswith("app.")]:
    del sys.modules[_name]
if str(SERVICE_DIR) in sys.path:
    sys.path.remove(str(SERVICE_DIR))
sys.path.insert(0, str(SERVICE_DIR))

from app import retriever  # noqa: E402


def _keys(query_filter):
    return [condition.key for condition in query_filter.must]


def test_empty_filters_means_no_filter():
    assert retriever.build_filter(None) is None
    assert retriever.build_filter({}) is None


def test_bank_and_doc_type_become_keyword_conditions():
    query_filter = retriever.build_filter({"bank": "HBL", "doc_type": "terms"})
    assert _keys(query_filter) == ["bank", "doc_type"]
    for condition, expected in zip(query_filter.must, ["HBL", "terms"]):
        assert condition.match.value == expected


def test_doc_id_condition():
    query_filter = retriever.build_filter({"doc_id": "doc-42"})
    assert query_filter.must[0].key == "doc_id"
    assert query_filter.must[0].match.value == "doc-42"


def test_date_range_uses_datetime_range():
    query_filter = retriever.build_filter(
        {"effective_date_from": "2024-01-01", "effective_date_to": "2024-12-31"}
    )
    condition = query_filter.must[0]
    assert condition.key == "effective_date"
    assert condition.range.gte == datetime(2024, 1, 1, tzinfo=timezone.utc)
    assert condition.range.lte == datetime(2024, 12, 31, tzinfo=timezone.utc)


def test_single_date_bound():
    only_from = retriever.build_filter({"effective_date_from": "2024-06-01"})
    assert only_from.must[0].range.gte == datetime(2024, 6, 1, tzinfo=timezone.utc)
    assert only_from.must[0].range.lte is None

    only_to = retriever.build_filter({"effective_date_to": "2024-06-30"})
    assert only_to.must[0].range.gte is None
    assert only_to.must[0].range.lte == datetime(2024, 6, 30, tzinfo=timezone.utc)


def test_all_filters_combined():
    query_filter = retriever.build_filter(
        {
            "bank": "HBL",
            "doc_type": "circular",
            "doc_id": "doc-1",
            "effective_date_from": "2024-01-01",
            "effective_date_to": "2024-02-01",
        }
    )
    assert _keys(query_filter) == ["bank", "doc_type", "doc_id", "effective_date"]


def test_top_k_default_and_env_override(monkeypatch):
    monkeypatch.delenv("RETRIEVAL_TOP_K", raising=False)
    assert retriever.get_config().default_top_k == 5
    monkeypatch.setenv("RETRIEVAL_TOP_K", "9")
    assert retriever.get_config().default_top_k == 9


def test_score_threshold_parsing(monkeypatch):
    monkeypatch.setenv("RETRIEVAL_SCORE_THRESHOLD", "")
    assert retriever.get_config().default_score_threshold is None
    monkeypatch.setenv("RETRIEVAL_SCORE_THRESHOLD", "0.65")
    assert retriever.get_config().default_score_threshold == 0.65


def test_default_collection(monkeypatch):
    monkeypatch.delenv("QDRANT_COLLECTION", raising=False)
    assert retriever.get_config().default_collection == "chunks"
    monkeypatch.setenv("QDRANT_COLLECTION", "chunks_exp1")
    assert retriever.get_config().default_collection == "chunks_exp1"


def test_default_strategy_and_rerank_flags(monkeypatch):
    monkeypatch.delenv("RETRIEVAL_STRATEGY", raising=False)
    monkeypatch.delenv("RETRIEVAL_RERANK_ENABLED", raising=False)
    config = retriever.get_config()
    assert config.default_strategy == "hybrid"
    assert config.rerank_enabled is True
    monkeypatch.setenv("RETRIEVAL_STRATEGY", "lexical")
    monkeypatch.setenv("RETRIEVAL_RERANK_ENABLED", "false")
    config = retriever.get_config()
    assert config.default_strategy == "lexical"
    assert config.rerank_enabled is False


def test_lexical_cache_avoids_repeated_scroll(monkeypatch):
    class Point:
        payload = {
            "chunk_id": "doc-1:0",
            "doc_id": "doc-1",
            "bank": "HBL",
            "doc_type": "terms",
            "text": "fee text",
        }

    class FakeClient:
        calls = 0

        def scroll(self, **kwargs):
            self.calls += 1
            return [Point()], None

    fake = FakeClient()
    retriever._SCROLL_CACHE.clear()
    monkeypatch.setenv("RETRIEVAL_LEXICAL_CACHE_TTL_S", "30")
    monkeypatch.setattr(retriever, "get_client", lambda: fake)

    first, _ = retriever.list_chunks("chunks", {"bank": "HBL"})
    second, _ = retriever.list_chunks("chunks", {"bank": "HBL"})
    assert len(first) == 1
    assert len(second) == 1
    assert fake.calls == 1

    retriever.list_chunks("chunks", {"bank": "UBL"})
    assert fake.calls == 2
    retriever._SCROLL_CACHE.clear()


def test_to_chunk_maps_payload_and_score():
    class Point:
        score = 0.87
        payload = {
            "chunk_id": "doc-1:3",
            "doc_id": "doc-1",
            "bank": "HBL",
            "doc_type": "terms",
            "title": "Terms",
            "url": "https://example.test/terms.pdf",
            "effective_date": "2024-01-01",
            "page": 2,
            "section": "3.1",
            "chunk_index": 3,
            "text": "fee text",
        }

    chunk = retriever.to_chunk(Point())
    assert chunk["chunk_id"] == "doc-1:3"
    assert chunk["score"] == 0.87
    assert chunk["page"] == 2
    assert chunk["chunk_index"] == 3
    assert set(chunk) == {
        "chunk_id",
        "doc_id",
        "bank",
        "doc_type",
        "title",
        "url",
        "effective_date",
        "page",
        "section",
        "chunk_index",
        "text",
        "score",
        "parent_chunk_id",
        "prev_chunk_id",
        "next_chunk_id",
    }


def test_to_chunk_skips_malformed_points():
    class Point:
        score = 0.5
        payload = {"doc_id": "doc-1"}

    assert retriever.to_chunk(Point()) is None
