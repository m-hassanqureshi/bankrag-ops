"""Document lifecycle on Qdrant: replacement removes stale chunks, delete works.

Skips when QDRANT_URL is unreachable.

Covers: ING-13.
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


@pytest.fixture()
def indexer():
    collection = f"ingestion_lifecycle_{uuid.uuid4().hex[:8]}"
    instance = QdrantIndexer(qdrant_url(), collection, dim=4, shard_number=1)
    instance.ensure_collection(dim=4)
    yield instance
    try:
        instance.client.delete_collection(collection)
    finally:
        instance.close()


def _chunks(text: str):
    parsed = ParsedDocument(pages=[Page(number=1, text=text)], text=text)
    return chunk_document(
        "doc-life-1",
        parsed,
        bank="hbl",
        doc_type="terms",
        title="Consumer Terms",
        url="https://example.test/terms.pdf",
        chunk_size=8,
        overlap_ratio=0.0,
    )


def _upsert(indexer: QdrantIndexer, chunks):
    indexer.upsert(
        chunks,
        [[0.2, 0.2, 0.2, 0.2] for _ in chunks],
        embedding_version="bge-small-en-v1.5@test",
        parser_version="ingest-parser-v1",
        config_id="ingest-default-v1",
        ingested_at="2025-01-01T00:00:00+00:00",
    )


def test_replacement_removes_stale_chunks(indexer):
    old_chunks = _chunks("Alpha clause one. Alpha clause two. Alpha clause three.")
    _upsert(indexer, old_chunks)
    assert indexer.count("doc-life-1") == len(old_chunks)

    new_chunks = _chunks("Alpha clause one revised. Alpha clause two revised.")
    _upsert(indexer, new_chunks)
    indexer.delete_stale_chunks("doc-life-1", [chunk.chunk_id for chunk in new_chunks])

    assert indexer.count("doc-life-1") == len(new_chunks)
    remaining = indexer.existing_content_hashes("doc-life-1")
    assert set(remaining) == {chunk.chunk_id for chunk in new_chunks}
    assert remaining[new_chunks[0].chunk_id] == new_chunks[0].content_hash


def test_delete_document_leaves_nothing_behind(indexer):
    chunks = _chunks("Beta clause one. Beta clause two.")
    _upsert(indexer, chunks)
    indexer.delete_document("doc-life-1")
    assert indexer.count("doc-life-1") == 0
