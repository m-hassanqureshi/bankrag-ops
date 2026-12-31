"""In-memory job store with a JSON snapshot that survives a restart.

A job tracks one document per accepted request. Counts are derived from
document outcomes, so a failed document never blocks the rest of a batch.
The snapshot is rewritten after every state change and reloaded when its mtime
changes, which also lets a separate worker process advance a job that the API
process exposes.

Covers: ING-07, ING-08, ING-10, MON-08.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TERMINAL_STATUSES = ("succeeded", "partial", "failed")
_DOCUMENT_TERMINAL = ("succeeded", "failed")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_job_id() -> str:
    return f"job-{uuid.uuid4().hex[:16]}"


@dataclass
class JobError:
    """Per-document failure detail."""

    doc_id: str
    stage: str
    code: str
    message: str
    retryable: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "stage": self.stage,
            "code": self.code,
            "message": self.message,
        }

    def to_snapshot(self) -> dict[str, Any]:
        data = self.as_dict()
        data["retryable"] = self.retryable
        return data


@dataclass
class JobDocument:
    """One document inside a job."""

    doc_id: str
    manifest_row: dict[str, Any]
    payload_ref: str
    request_id: str = ""
    status: str = "queued"
    attempts: int = 0
    chunks_indexed: int = 0
    duplicates_skipped: int = 0
    error: JobError | None = None

    def to_snapshot(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "manifest_row": self.manifest_row,
            "payload_ref": self.payload_ref,
            "request_id": self.request_id,
            "status": self.status,
            "attempts": self.attempts,
            "chunks_indexed": self.chunks_indexed,
            "duplicates_skipped": self.duplicates_skipped,
            "error": self.error.to_snapshot() if self.error else None,
        }

    @classmethod
    def from_snapshot(cls, data: dict[str, Any]) -> "JobDocument":
        error_data = data.get("error")
        return cls(
            doc_id=data["doc_id"],
            manifest_row=data.get("manifest_row", {}),
            payload_ref=data.get("payload_ref", ""),
            request_id=data.get("request_id", ""),
            status=data.get("status", "queued"),
            attempts=int(data.get("attempts", 0)),
            chunks_indexed=int(data.get("chunks_indexed", 0)),
            duplicates_skipped=int(data.get("duplicates_skipped", 0)),
            error=JobError(**error_data) if error_data else None,
        )


@dataclass
class Job:
    """A batch of documents and their outcomes."""

    job_id: str
    request_id: str = ""
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    documents: dict[str, JobDocument] = field(default_factory=dict)

    @property
    def documents_total(self) -> int:
        return len(self.documents)

    @property
    def documents_done(self) -> int:
        return sum(1 for doc in self.documents.values() if doc.status in _DOCUMENT_TERMINAL)

    @property
    def chunks_indexed(self) -> int:
        return sum(doc.chunks_indexed for doc in self.documents.values())

    @property
    def errors(self) -> list[JobError]:
        return [doc.error for doc in self.documents.values() if doc.error is not None]

    @property
    def failed_documents(self) -> int:
        return sum(1 for doc in self.documents.values() if doc.status == "failed")

    @property
    def status(self) -> str:
        if self.documents_total == 0:
            return "succeeded"
        done = self.documents_done
        if done == 0:
            running = any(doc.status == "running" for doc in self.documents.values())
            return "running" if running else "queued"
        if done < self.documents_total:
            return "running"
        failed = self.failed_documents
        if failed == self.documents_total:
            return "failed"
        return "partial" if failed else "succeeded"

    def public(self) -> dict[str, Any]:
        """Contract shape for GET /v1/jobs/{job_id}."""
        return {
            "job_id": self.job_id,
            "status": self.status,
            "documents_total": self.documents_total,
            "documents_done": self.documents_done,
            "chunks_indexed": self.chunks_indexed,
            "errors": [error.as_dict() for error in self.errors],
        }

    def to_snapshot(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "request_id": self.request_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "documents": [doc.to_snapshot() for doc in self.documents.values()],
        }

    @classmethod
    def from_snapshot(cls, data: dict[str, Any]) -> "Job":
        job = cls(
            job_id=data["job_id"],
            request_id=data.get("request_id", ""),
            created_at=data.get("created_at", utc_now()),
            updated_at=data.get("updated_at", utc_now()),
        )
        for raw in data.get("documents", []):
            document = JobDocument.from_snapshot(raw)
            job.documents[document.doc_id] = document
        return job


class JobStore:
    """Thread-safe job state with a JSON snapshot on every change."""

    def __init__(self, snapshot_path: str | Path = "/tmp/jobs.json", list_limit: int = 50) -> None:
        self._lock = threading.RLock()
        self.path = Path(snapshot_path)
        self.list_limit = max(1, list_limit)
        self._jobs: dict[str, Job] = {}
        self._hash_index: dict[str, str] = {}
        self._mtime_ns: int | None = None
        self._load()

    def _load(self) -> None:
        try:
            if not self.path.exists():
                return
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        jobs: dict[str, Job] = {}
        for item in raw.get("jobs", []):
            try:
                job = Job.from_snapshot(item)
            except (KeyError, TypeError):
                continue
            jobs[job.job_id] = job
        self._jobs = jobs
        self._hash_index = {
            str(key): str(value) for key, value in raw.get("hash_index", {}).items()
        }
        try:
            self._mtime_ns = self.path.stat().st_mtime_ns
        except OSError:
            self._mtime_ns = None

    def _maybe_reload_locked(self) -> None:
        try:
            if not self.path.exists():
                return
            mtime = self.path.stat().st_mtime_ns
        except OSError:
            return
        if self._mtime_ns is None or mtime != self._mtime_ns:
            self._load()

    def _persist_locked(self) -> None:
        payload = {
            "schema_version": "v1",
            "saved_at": utc_now(),
            "hash_index": self._hash_index,
            "jobs": [job.to_snapshot() for job in self._jobs.values()],
        }
        data = json.dumps(payload, ensure_ascii=True)
        targets = [self.path, Path(tempfile.gettempdir()) / self.path.name]
        for target in targets:
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
                tmp.write_text(data, encoding="utf-8")
                os.replace(tmp, target)
                self.path = target
                self._mtime_ns = target.stat().st_mtime_ns
                return
            except OSError:
                continue

    def _touch(self, job: Job) -> None:
        job.updated_at = utc_now()
        self._persist_locked()

    def create_job(
        self,
        documents: list[JobDocument],
        request_id: str = "",
        job_id: str | None = None,
    ) -> Job:
        """Create and persist a job for the accepted documents."""
        with self._lock:
            self._maybe_reload_locked()
            job = Job(job_id=job_id or new_job_id(), request_id=request_id)
            for document in documents:
                job.documents[document.doc_id] = document
            self._jobs[job.job_id] = job
            self._touch(job)
            return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            self._maybe_reload_locked()
            return self._jobs.get(job_id)

    def list_jobs(self, limit: int | None = None) -> tuple[list[Job], bool]:
        """Return jobs newest first and whether the configured cap truncated."""
        with self._lock:
            self._maybe_reload_locked()
            cap = min(limit or self.list_limit, self.list_limit)
            jobs = sorted(self._jobs.values(), key=lambda job: job.created_at, reverse=True)
            return jobs[:cap], len(jobs) > cap

    def register_hash(self, digest: str, job_id: str) -> None:
        with self._lock:
            self._maybe_reload_locked()
            self._hash_index[digest] = job_id
            self._persist_locked()

    def find_by_hash(self, digest: str) -> str | None:
        with self._lock:
            self._maybe_reload_locked()
            return self._hash_index.get(digest)

    def forget_document(self, doc_id: str) -> None:
        """Drop hash dedupe entries for a document that was pruned from the index."""
        with self._lock:
            self._maybe_reload_locked()
            job_ids = {
                job.job_id
                for job in self._jobs.values()
                if doc_id in job.documents
            }
            if not job_ids:
                return
            self._hash_index = {
                digest: job_id
                for digest, job_id in self._hash_index.items()
                if job_id not in job_ids
            }
            self._persist_locked()

    def mark_running(self, job_id: str, doc_id: str, attempt: int = 1) -> None:
        with self._lock:
            self._maybe_reload_locked()
            job = self._jobs.get(job_id)
            if job is None or doc_id not in job.documents:
                return
            document = job.documents[doc_id]
            document.status = "running"
            document.attempts = attempt
            self._touch(job)

    def record_success(
        self,
        job_id: str,
        doc_id: str,
        chunks_indexed: int,
        duplicates_skipped: int = 0,
    ) -> None:
        with self._lock:
            self._maybe_reload_locked()
            job = self._jobs.get(job_id)
            if job is None or doc_id not in job.documents:
                return
            document = job.documents[doc_id]
            document.status = "succeeded"
            document.chunks_indexed = int(chunks_indexed)
            document.duplicates_skipped = int(duplicates_skipped)
            document.error = None
            self._touch(job)

    def record_failure(
        self,
        job_id: str,
        doc_id: str,
        stage: str,
        code: str,
        message: str,
        retryable: bool = True,
    ) -> None:
        with self._lock:
            self._maybe_reload_locked()
            job = self._jobs.get(job_id)
            if job is None or doc_id not in job.documents:
                return
            document = job.documents[doc_id]
            document.status = "failed"
            document.error = JobError(
                doc_id=doc_id,
                stage=stage,
                code=code,
                message=message[:500],
                retryable=retryable,
            )
            self._touch(job)

    def retryable_documents(self, job_id: str) -> list[JobDocument]:
        with self._lock:
            self._maybe_reload_locked()
            job = self._jobs.get(job_id)
            if job is None:
                return []
            return [
                document
                for document in job.documents.values()
                if document.status == "failed"
                and document.error is not None
                and document.error.retryable
            ]

    def reset_for_retry(self, job_id: str) -> list[JobDocument]:
        """Mark retryable failures queued again and return them."""
        with self._lock:
            self._maybe_reload_locked()
            documents = self.retryable_documents(job_id)
            job = self._jobs.get(job_id)
            if job is None or not documents:
                return []
            for document in documents:
                document.status = "queued"
                document.error = None
            self._touch(job)
            return documents
