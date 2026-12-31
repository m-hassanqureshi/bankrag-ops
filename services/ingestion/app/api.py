"""Ingestion control plane routes: documents, jobs, retry.

Paths and payloads follow docs/spec/contracts/ingestion.openapi.yaml. A hash
mismatch or an invalid manifest row is rejected before anything is published.
The shared error envelope is raised as ApiError and rendered by main.py.

Covers: ING-05, ING-07, ING-08, ING-09, ING-11, REL-05.
"""

from __future__ import annotations

import asyncio
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from prometheus_client import Counter
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.config import Settings, settings as default_settings
from app.embedder import EmbeddingClient
from app.errors import HashMismatch, IndexingError, ManifestError
from app.indexer import QdrantIndexer
from app.jobs import JobDocument, JobStore
from app.log import configure_logging, log_event
from app.manifest import ManifestGuard, sha256_bytes, verify_digest
from app.producer import publish_document

router = APIRouter(tags=["documents", "jobs"])
logger = configure_logging(default_settings.service, default_settings.log_level)

_SHA256 = re.compile(r"^[a-f0-9]{64}$")

_store: JobStore | None = None
_guard: ManifestGuard | None = None
_indexer: QdrantIndexer | None = None
_embedder: EmbeddingClient | None = None

DOCUMENTS = Counter(
    "rag_ingestion_documents_total",
    "Documents accepted, deduplicated or rejected by the control plane",
    ["outcome"],
)


class ApiError(Exception):
    """Failure rendered as the shared error envelope."""

    def __init__(
        self,
        status_code: int,
        code: str,
        error_type: str,
        message: str,
        retryable: bool = False,
        request_id: str = "",
        retry_after_s: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.error_type = error_type
        self.message = message
        self.retryable = retryable
        self.request_id = request_id
        self.retry_after_s = retry_after_s
        self.details = details

    def envelope(self) -> dict[str, Any]:
        error: dict[str, Any] = {
            "code": self.code,
            "type": self.error_type,
            "message": self.message,
            "retryable": self.retryable,
            "request_id": self.request_id or "-",
        }
        if self.retry_after_s is not None:
            error["retry_after_s"] = self.retry_after_s
        if self.details:
            error["details"] = self.details
        return {"error": error}

    def response(self) -> JSONResponse:
        headers = {"X-Request-ID": self.request_id or "-"}
        if self.retry_after_s is not None:
            headers["Retry-After"] = str(self.retry_after_s)
        return JSONResponse(self.envelope(), status_code=self.status_code, headers=headers)


class DocumentRequest(BaseModel):
    """application/json body from the contract."""

    model_config = ConfigDict(extra="forbid")

    manifest_row_id: str = Field(min_length=1)
    doc_id: str | None = Field(default=None, min_length=1)
    url: str = Field(min_length=1)
    bank: str = Field(min_length=1)
    doc_type: Literal["circular", "terms", "schedule_of_charges", "wallet_terms", "other"]
    title: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    dry_run: bool = False

    @field_validator("url")
    @classmethod
    def _url_has_scheme(cls, value: str) -> str:
        if "://" not in value:
            raise ValueError("url must be absolute")
        return value


def get_settings() -> Settings:
    return default_settings


def get_store() -> JobStore:
    global _store
    if _store is None:
        current = get_settings()
        _store = JobStore(current.jobs_snapshot, current.job_list_limit)
    return _store


def get_guard() -> ManifestGuard:
    global _guard
    if _guard is None:
        current = get_settings()
        try:
            _guard = ManifestGuard(current.manifest_path)
        except ManifestError as exc:
            raise ApiError(
                422,
                "MANIFEST_UNAVAILABLE",
                "validation",
                f"manifest could not be loaded: {exc.message}",
            ) from exc
    return _guard


def get_indexer() -> QdrantIndexer:
    global _indexer
    if _indexer is None:
        current = get_settings()
        _indexer = QdrantIndexer(
            current.qdrant_url,
            current.qdrant_collection,
            dim=current.embedding_dim,
            shard_number=current.qdrant_shard_number,
            api_key=current.qdrant_api_key,
        )
    return _indexer


def get_embedder() -> EmbeddingClient:
    global _embedder
    if _embedder is None:
        current = get_settings()
        _embedder = EmbeddingClient(
            current.embedding_url,
            current.embedding_model,
            current.embedding_version,
            batch_size=current.embedding_batch_size,
            timeout_s=current.embedding_timeout_s,
        )
    return _embedder


def reset_singletons() -> None:
    """Test hook: drop cached manifest, store and clients."""
    global _store, _guard, _indexer, _embedder
    if _indexer is not None:
        _indexer.close()
    _store, _guard, _indexer, _embedder = None, None, None, None


def _request_id(request: Request) -> str:
    incoming = request.headers.get("x-request-id", "").strip()
    if incoming and len(incoming) <= 128:
        return incoming
    return uuid.uuid4().hex


def _validation_message(exc: ValidationError) -> str:
    first = exc.errors()[0] if exc.errors() else {}
    location = ".".join(str(part) for part in first.get("loc", ()))
    reason = str(first.get("msg", "invalid value"))
    return f"{location}: {reason}" if location else reason


def _accept(job_id: str, deduplicated: bool, request_id: str) -> JSONResponse:
    return JSONResponse(
        {"job_id": job_id, "deduplicated": deduplicated},
        status_code=202,
        headers={"X-Request-ID": request_id},
    )


async def _read_multipart(request: Request) -> dict[str, Any]:
    form = await request.form()
    fields: dict[str, Any] = {
        "manifest_row_id": form.get("manifest_row_id"),
        "sha256": form.get("sha256"),
        "dry_run": str(form.get("dry_run", "")).lower() in {"1", "true", "yes", "on"},
        "doc_id": form.get("doc_id") or None,
    }
    upload = form.get("file")
    if upload is None:
        raise ApiError(422, "VALIDATION_FAILED", "validation", "file: field required")
    data = await upload.read()
    if not fields["manifest_row_id"]:
        raise ApiError(422, "VALIDATION_FAILED", "validation", "manifest_row_id: field required")
    if not isinstance(fields["sha256"], str) or not _SHA256.match(fields["sha256"]):
        raise ApiError(422, "VALIDATION_FAILED", "validation", "sha256: invalid digest")
    fields["file_bytes"] = data
    fields["filename"] = getattr(upload, "filename", "upload.pdf") or "upload.pdf"
    return fields


def _stage_upload(data: bytes, filename: str) -> Path:
    staging = Path(tempfile.gettempdir()) / "ingestion-uploads"
    staging.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name or "upload.pdf")
    target = staging / f"{uuid.uuid4().hex}-{safe_name}"
    target.write_bytes(data)
    return target


def _submitted_matches_row(row: Any, submitted: dict[str, Any], request_id: str) -> None:
    doc_id = submitted.get("doc_id")
    if doc_id and doc_id != row.doc_id:
        raise ApiError(
            422,
            "DOC_ID_MISMATCH",
            "validation",
            "doc_id does not match the manifest row",
            request_id=request_id,
        )
    sha = str(submitted.get("sha256") or "").lower()
    if sha != row.sha256:
        logger.error(
            f"manifest hash mismatch expected_sha256={row.sha256} actual_sha256={sha} "
            f"doc_id={row.doc_id}"
        )
        raise ApiError(
            422,
            "HASH_MISMATCH",
            "validation",
            f"sha256 mismatch: expected {row.sha256}, submitted {sha}",
            request_id=request_id,
        )


@router.post("/v1/documents")
async def post_document(request: Request) -> JSONResponse:
    """Accept one document for asynchronous indexing."""
    request_id = _request_id(request)
    content_type = request.headers.get("content-type", "").lower()
    try:
        if content_type.startswith("application/json"):
            try:
                raw = await request.json()
            except ValueError as exc:
                raise ApiError(
                    422, "VALIDATION_FAILED", "validation", "body is not valid JSON", request_id=request_id
                ) from exc
            try:
                body = DocumentRequest.model_validate(raw)
            except ValidationError as exc:
                raise ApiError(
                    422,
                    "VALIDATION_FAILED",
                    "validation",
                    _validation_message(exc),
                    request_id=request_id,
                ) from exc
            submitted = body.model_dump()
            file_bytes = None
            filename = ""
        else:
            try:
                submitted = await _read_multipart(request)
            except ApiError as exc:
                exc.request_id = exc.request_id or request_id
                raise
            file_bytes = submitted.pop("file_bytes")
            filename = submitted.pop("filename")
    except ApiError as exc:
        exc.request_id = exc.request_id or request_id
        raise

    guard = get_guard()
    row = guard.find(str(submitted["manifest_row_id"]))
    if row is None:
        raise ApiError(
            422,
            "MANIFEST_ROW_NOT_FOUND",
            "validation",
            "manifest_row_id does not match any manifest row",
            request_id=request_id,
        )
    _submitted_matches_row(row, submitted, request_id)

    if file_bytes is not None:
        actual = sha256_bytes(file_bytes)
        try:
            verify_digest(row.sha256, actual, name=filename, logger=logger)
        except HashMismatch as exc:
            raise ApiError(
                422,
                "HASH_MISMATCH",
                "validation",
                f"sha256 mismatch: expected {exc.expected}, actual {exc.actual}",
                request_id=request_id,
            ) from exc
        path = await asyncio.to_thread(_stage_upload, file_bytes, filename)
    else:
        path = guard.local_path(row)
        if not path.exists():
            raise ApiError(
                422,
                "FILE_NOT_FOUND",
                "validation",
                "the manifest file is not present on disk",
                request_id=request_id,
            )
        try:
            await asyncio.to_thread(guard.verify_file, row, path, logger)
        except HashMismatch as exc:
            raise ApiError(
                422,
                "HASH_MISMATCH",
                "validation",
                f"sha256 mismatch: expected {exc.expected}, actual {exc.actual}",
                request_id=request_id,
            ) from exc

    store = get_store()
    existing_job_id = store.find_by_hash(row.sha256)
    if submitted.get("dry_run"):
        job = await asyncio.to_thread(store.create_job, [], request_id)
        DOCUMENTS.labels(outcome="dry_run").inc()
        return _accept(job.job_id, existing_job_id is not None, request_id)
    if existing_job_id is not None:
        DOCUMENTS.labels(outcome="deduplicated").inc()
        return _accept(existing_job_id, True, request_id)

    document = JobDocument(
        doc_id=row.doc_id,
        manifest_row=row.as_dict(),
        payload_ref=str(path),
        request_id=request_id,
    )
    job = await asyncio.to_thread(store.create_job, [document], request_id)
    try:
        await publish_document(
            get_settings(),
            job_id=job.job_id,
            request_id=request_id,
            manifest_row=row.as_dict(),
            payload_ref=str(path),
            dedupe_key=row.sha256,
            attempt=1,
        )
    except Exception as exc:  # noqa: BLE001 - broker outage is a 503
        log_event(
            logger,
            "error",
            f"publish failed: {type(exc).__name__}",
            request_id,
            job_id=job.job_id,
            stage="parse",
        )
        await asyncio.to_thread(
            store.record_failure,
            job.job_id,
            row.doc_id,
            "parse",
            "BROKER_UNAVAILABLE",
            "document could not be enqueued",
            True,
        )
        raise ApiError(
            503,
            "BROKER_UNAVAILABLE",
            "unavailable",
            "the ingestion queue is not reachable; nothing was enqueued",
            retryable=True,
            request_id=request_id,
            retry_after_s=5,
        ) from exc

    await asyncio.to_thread(store.register_hash, row.sha256, job.job_id)
    DOCUMENTS.labels(outcome="accepted").inc()
    log_event(logger, "info", "document accepted", request_id, job_id=job.job_id)
    return _accept(job.job_id, False, request_id)


@router.delete("/v1/documents/{doc_id}")
async def delete_document(doc_id: str) -> JSONResponse:
    """Remove one document and its hash dedupe entries from the index."""
    if not re.fullmatch(r"[A-Za-z0-9._-]+", doc_id):
        raise ApiError(422, "VALIDATION_FAILED", "validation", "invalid doc_id")
    try:
        await asyncio.to_thread(get_indexer().delete_document, doc_id)
    except IndexingError as exc:
        raise ApiError(
            503,
            "QDRANT_UNAVAILABLE",
            "unavailable",
            "document could not be deleted from the index",
            retryable=True,
        ) from exc
    await asyncio.to_thread(get_store().forget_document, doc_id)
    DOCUMENTS.labels(outcome="deleted").inc()
    return JSONResponse({"doc_id": doc_id, "deleted": True}, status_code=200)


@router.get("/v1/jobs/{job_id}")
async def get_job(job_id: str) -> JSONResponse:
    """Return the current state of one job."""
    job = get_store().get(job_id)
    if job is None:
        raise ApiError(404, "JOB_NOT_FOUND", "validation", "unknown job_id", request_id="")
    return JSONResponse(job.public(), status_code=200)


@router.get("/v1/jobs")
async def list_jobs(limit: int | None = None) -> JSONResponse:
    """Return recent jobs, newest first, capped by configuration."""
    if limit is not None and limit < 1:
        raise ApiError(422, "VALIDATION_FAILED", "validation", "limit must be at least 1")
    jobs, truncated = get_store().list_jobs(limit)
    return JSONResponse(
        {"jobs": [job.public() for job in jobs], "truncated": truncated},
        status_code=200,
    )


@router.post("/v1/jobs/{job_id}/retry")
async def retry_job(job_id: str, request: Request) -> JSONResponse:
    """Re-enqueue the retryable failures of a finished job."""
    request_id = _request_id(request)
    store = get_store()
    job = store.get(job_id)
    if job is None:
        raise ApiError(404, "JOB_NOT_FOUND", "validation", "unknown job_id", request_id=request_id)
    if job.status not in ("succeeded", "partial", "failed"):
        raise ApiError(
            409,
            "JOB_RUNNING",
            "validation",
            "job is still running",
            request_id=request_id,
        )
    documents = await asyncio.to_thread(store.retryable_documents, job_id)
    if not documents:
        raise ApiError(
            409,
            "NO_RETRYABLE_FAILURES",
            "validation",
            "job has no retryable failures",
            request_id=request_id,
        )
    await asyncio.to_thread(store.reset_for_retry, job_id)
    for document in documents:
        try:
            await publish_document(
                get_settings(),
                job_id=job_id,
                request_id=request_id,
                manifest_row=document.manifest_row,
                payload_ref=document.payload_ref,
                dedupe_key=str(document.manifest_row.get("sha256") or ""),
                attempt=1,
            )
        except Exception as exc:  # noqa: BLE001
            await asyncio.to_thread(
                store.record_failure,
                job_id,
                document.doc_id,
                "parse",
                "BROKER_UNAVAILABLE",
                "retry could not be enqueued",
                True,
            )
            raise ApiError(
                503,
                "BROKER_UNAVAILABLE",
                "unavailable",
                "the ingestion queue is not reachable; retry was not enqueued",
                retryable=True,
                request_id=request_id,
                retry_after_s=5,
            ) from exc
    log_event(logger, "info", "job retried", request_id, job_id=job_id)
    return _accept(job_id, False, request_id)
