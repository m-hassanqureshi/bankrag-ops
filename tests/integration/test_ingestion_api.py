"""Ingestion API contract: accept, validate, job status, error envelope.

Runs with the FastAPI TestClient, no broker or embedding calls.

Covers: ING-08, ING-11, REL-05.
"""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))

from pdf_builder import write_pdf  # noqa: E402
from runtime import claim_app_package, release_app_package  # noqa: E402

WORKDIR = Path(tempfile.mkdtemp(prefix="ingestion-api-"))
PDF_PATH = write_pdf(WORKDIR / "raw" / "terms.pdf", [["Monthly account fee applies."]])
DIGEST = hashlib.sha256(PDF_PATH.read_bytes()).hexdigest()
MANIFEST = WORKDIR / "manifest.csv"
MANIFEST.write_text(
    "url,bank,doc_type,title,retrieval_date,sha256,licence,local_path,doc_id\n"
    f"https://example.test/terms.pdf,hbl,terms,Consumer Terms,2025-01-01,{DIGEST},"
    f"public,{PDF_PATH.as_posix()},doc-api-1\n",
    encoding="utf-8",
)
os.environ["INGESTION_JOBS_SNAPSHOT"] = str(WORKDIR / "jobs.json")
os.environ["INGESTION_MANIFEST_PATH"] = str(MANIFEST)
os.environ["INGESTION_INLINE_WORKER"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

claim_app_package()

from app.main import app  # noqa: E402

release_app_package()

client = TestClient(app)

VALID_BODY = {
    "manifest_row_id": "doc-api-1",
    "doc_id": "doc-api-1",
    "url": "https://example.test/terms.pdf",
    "bank": "hbl",
    "doc_type": "terms",
    "title": "Consumer Terms",
    "sha256": DIGEST,
    "dry_run": True,
}


def test_health_reports_contract_dependencies():
    response = client.get("/health")
    assert response.status_code in (200, 503)
    body = response.json()
    assert body["service"] == "ingestion"
    assert set(body["dependencies"]) == {"qdrant", "rabbitmq", "embedding"}
    assert body["status"] in {"ok", "degraded", "unavailable"}


def test_metrics_endpoint_serves_prometheus_text():
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "rag_service_requests_total" in response.text


def test_dry_run_accepts_manifest_row_and_returns_job():
    response = client.post("/v1/documents", json=VALID_BODY)
    assert response.status_code == 202
    body = response.json()
    assert body["job_id"]
    assert body["deduplicated"] is False
    assert response.headers["X-Request-ID"]

    job = client.get(f"/v1/jobs/{body['job_id']}")
    assert job.status_code == 200
    job_body = job.json()
    assert job_body["status"] == "succeeded"
    assert job_body["documents_total"] == 0


def test_request_id_is_echoed_when_supplied():
    response = client.post(
        "/v1/documents",
        json=VALID_BODY,
        headers={"X-Request-ID": "req-test-123"},
    )
    assert response.status_code == 202
    assert response.headers["X-Request-ID"] == "req-test-123"


def test_submitted_hash_must_match_manifest():
    body = dict(VALID_BODY, sha256="f" * 64)
    response = client.post("/v1/documents", json=body)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "HASH_MISMATCH"
    assert error["type"] == "validation"
    assert error["retryable"] is False
    assert "f" * 64 in error["message"]
    assert DIGEST in error["message"]


def test_unknown_manifest_row_is_rejected():
    body = dict(VALID_BODY, manifest_row_id="does-not-exist")
    response = client.post("/v1/documents", json=body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "MANIFEST_ROW_NOT_FOUND"


def test_validation_errors_use_the_error_envelope():
    body = dict(VALID_BODY)
    body.pop("bank")
    response = client.post("/v1/documents", json=body)
    assert response.status_code == 422
    error = response.json()["error"]
    assert set(error) >= {"code", "type", "message", "retryable", "request_id"}
    assert error["type"] == "validation"


def test_unknown_job_returns_404_envelope():
    response = client.get("/v1/jobs/job-missing")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "JOB_NOT_FOUND"
    assert error["request_id"]


def test_job_list_returns_contract_shape():
    response = client.get("/v1/jobs?limit=5")
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["jobs"], list)
    assert isinstance(body["truncated"], bool)


def test_multipart_upload_is_dry_run_accepted():
    files = {"file": ("terms.pdf", PDF_PATH.read_bytes(), "application/pdf")}
    data = {
        "manifest_row_id": "doc-api-1",
        "sha256": DIGEST,
        "dry_run": "true",
    }
    response = client.post("/v1/documents", data=data, files=files)
    assert response.status_code == 202
    assert response.json()["job_id"]


def test_multipart_hash_mismatch_is_rejected():
    files = {"file": ("terms.pdf", b"%PDF-1.4 tampered", "application/pdf")}
    data = {
        "manifest_row_id": "doc-api-1",
        "sha256": "0" * 64,
        "dry_run": "true",
    }
    response = client.post("/v1/documents", data=data, files=files)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "HASH_MISMATCH"
