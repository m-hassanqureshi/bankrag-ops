"""Deduplication: content hash stability, deterministic point ids, restart.

Covers: ING-06, ING-08.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))

from runtime import claim_app_package, release_app_package  # noqa: E402

claim_app_package()

from app.chunker import content_hash  # noqa: E402
from app.jobs import JobDocument, JobStore  # noqa: E402

try:
    from app.indexer import point_id_for  # noqa: E402
except ModuleNotFoundError:  # qdrant-client is optional for the unit run
    point_id_for = None  # type: ignore[assignment]

release_app_package()


def _document(doc_id: str, digest: str) -> JobDocument:
    return JobDocument(
        doc_id=doc_id,
        manifest_row={"doc_id": doc_id, "sha256": digest},
        payload_ref=f"/tmp/{doc_id}.pdf",
    )


def test_same_text_has_same_content_hash():
    text = "The fee is fixed for the first year."
    assert content_hash(text) == content_hash(text)
    assert content_hash(text) != content_hash(text + " Revised.")


def test_point_id_is_stable_for_a_chunk_id():
    if point_id_for is None:
        pytest.skip("qdrant-client is not installed")
    assert point_id_for("doc-1-0000") == point_id_for("doc-1-0000")
    assert point_id_for("doc-1-0000") != point_id_for("doc-1-0001")
    assert len(point_id_for("doc-1-0000")) == 36


def test_hash_index_survives_store_restart(tmp_path):
    snapshot = tmp_path / "jobs.json"
    digest = "c" * 64
    store = JobStore(snapshot)
    job = store.create_job([_document("doc-1", digest)])
    store.register_hash(digest, job.job_id)

    restarted = JobStore(snapshot)
    assert restarted.find_by_hash(digest) == job.job_id
    assert restarted.get(job.job_id) is not None


def test_duplicate_submission_resolves_to_first_job(tmp_path):
    store = JobStore(tmp_path / "jobs.json")
    digest = "d" * 64
    first = store.create_job([_document("doc-1", digest)])
    store.register_hash(digest, first.job_id)
    assert store.find_by_hash(digest) == first.job_id
    assert store.find_by_hash("e" * 64) is None
