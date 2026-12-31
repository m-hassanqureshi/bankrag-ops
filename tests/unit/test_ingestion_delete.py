"""Document deletion support for change-driven pruning."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))

from runtime import claim_app_package, release_app_package  # noqa: E402

claim_app_package()

from app import api  # noqa: E402
from app.jobs import JobDocument, JobStore  # noqa: E402

release_app_package()


def test_job_store_forgets_hash_entries_for_deleted_document(tmp_path):
    store = JobStore(snapshot_path=tmp_path / "jobs.json")
    job = store.create_job(
        [JobDocument(doc_id="doc-1", manifest_row={"doc_id": "doc-1"}, payload_ref="x.pdf")],
        request_id="req-1",
    )
    store.register_hash("a" * 64, job.job_id)
    assert store.find_by_hash("a" * 64) == job.job_id

    store.forget_document("doc-1")

    assert store.find_by_hash("a" * 64) is None
    assert store.get(job.job_id) is not None


def test_delete_document_route_calls_indexer_and_store(monkeypatch):
    calls: list[tuple[str, str]] = []

    class FakeIndexer:
        def delete_document(self, doc_id: str) -> None:
            calls.append(("indexer", doc_id))

    class FakeStore:
        def forget_document(self, doc_id: str) -> None:
            calls.append(("store", doc_id))

    monkeypatch.setattr(api, "get_indexer", lambda: FakeIndexer())
    monkeypatch.setattr(api, "get_store", lambda: FakeStore())

    response = asyncio.run(api.delete_document("doc-1"))

    assert response.status_code == 200
    assert calls == [("indexer", "doc-1"), ("store", "doc-1")]
    assert b"doc-1" in response.body
