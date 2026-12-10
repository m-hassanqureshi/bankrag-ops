"""Qdrant integration: collection bootstrap, payload shape, idempotent upsert.

Skips when QDRANT_URL is unreachable.

Covers: ING-04, ING-06.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))

from runtime import claim_app_package, qdrant_available, qdrant_url, release_app_package  # noqa: E402

claim_app_package()

from app.chunker import chunk_document  # noqa: E402
from app.indexer import QdrantIndexer  # noqa: E402
from app.parser import Page, ParsedDocument  # noqa: E402

release_app_package()

pytestmark = pytest.mark.skipif(
    not qdrant_available(),
    reason="Qdrant is not reachable at QDRANT_URL",
)

REQUIRED_PAYLOAD_KEYS = {
    "doc_id",
    "bank",
    "doc_type",
    "effective_date",
    "page",
    "section",
    "content_hash",
    "chunk_id",
    "chunk_index",
    "title",
    "url",
    "text",
    "token_count",
    "embedding_version",
    "parser_version",
    "config_id",
    "parent_chunk_id",
    "prev_chunk_id",
    "next_chunk_id",
    "classification",
    "ingested_at",
}


@pytest.fixture()
def indexer():
    collection = f"ingestion_test_{uuid.uuid4().hex[:8]}"
    instance = QdrantIndexer(qdrant_url(), collection, dim=4, shard_number=1)
    instance.ensure_collection(dim=4)
    yield instance
    try:
        instance.client.delete_collection(collection)
    finally:
        instance.close()


def _chunks(count: int = 2):
    parsed = ParsedDocument(
        pages=[Page(number=1, text="Fee clause one. Fee clause two. Fee clause three.")],
        text="Fee clause one. Fee clause two. Fee clause three.",
        effective_date="2025-01-01",
    )
    chunks = chunk_document(
        "doc-qdrant-1",
        parsed,
        bank="hbl",
        doc_type="terms",
        title="Consumer Terms",
        url="https://example.test/terms.pdf",
        chunk_size=10,
        overlap_ratio=0.0,
    )
    return chunks[:count]


def test_upsert_stores_full_payload_and_is_idempotent(indexer):
    chunks = _chunks(2)
    vectors = [[0.1, 0.2, 0.3, 0.4] for _ in chunks]
    written = indexer.upsert(
        chunks,
        vectors,
        embedding_version="bge-small-en-v1.5@test",
        parser_version="ingest-parser-v1",
        config_id="ingest-default-v1",
        ingested_at="2025-01-01T00:00:00+00:00",
    )
    assert written == len(chunks)
    assert indexer.count("doc-qdrant-1") == len(chunks)

    points, _ = indexer.client.scroll(
        collection_name=indexer.collection,
        limit=10,
        with_payload=True,
        with_vectors=False,
    )
    payload = points[0].payload
    assert set(payload) == REQUIRED_PAYLOAD_KEYS
    assert payload["doc_id"] == "doc-qdrant-1"
    assert payload["embedding_version"] == "bge-small-en-v1.5@test"
    assert len(payload["content_hash"]) == 64

    indexer.upsert(
        chunks,
        vectors,
        embedding_version="bge-small-en-v1.5@test",
        parser_version="ingest-parser-v1",
        config_id="ingest-default-v1",
        ingested_at="2025-01-02T00:00:00+00:00",
    )
    assert indexer.count("doc-qdrant-1") == len(chunks)


def test_existing_content_hashes_detects_duplicates(indexer):
    chunks = _chunks(1)
    indexer.upsert(
        chunks,
        [[1.0, 0.0, 0.0, 0.0]],
        embedding_version="bge-small-en-v1.5@test",
        parser_version="ingest-parser-v1",
        config_id="ingest-default-v1",
        ingested_at="2025-01-01T00:00:00+00:00",
    )
    existing = indexer.existing_content_hashes("doc-qdrant-1")
    assert existing[chunks[0].chunk_id] == chunks[0].content_hash


def test_delete_document_removes_all_points(indexer):
    chunks = _chunks(2)
    indexer.upsert(
        chunks,
        [[0.1, 0.0, 0.0, 0.0] for _ in chunks],
        embedding_version="bge-small-en-v1.5@test",
        parser_version="ingest-parser-v1",
        config_id="ingest-default-v1",
        ingested_at="2025-01-01T00:00:00+00:00",
    )
    indexer.delete_document("doc-qdrant-1")
    assert indexer.count("doc-qdrant-1") == 0
