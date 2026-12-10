"""Manifest loading and the SHA-256 guard.

data/manifest.csv is the single source of documents. A file is never parsed
before its digest matches the manifest row; a mismatch is rejected and both
digests are logged.

Covers: ING-11, ING-09, DATA-01, DATA-06.
"""

from __future__ import annotations

import csv
import hashlib
import logging
from dataclasses import asdict, dataclass
from pathlib import Path

from app.errors import HashMismatch, ManifestError

MANIFEST_FIELDS = (
    "url",
    "bank",
    "doc_type",
    "title",
    "retrieval_date",
    "sha256",
    "licence",
    "local_path",
    "doc_id",
)
_DIGEST_CHUNK = 1024 * 1024


@dataclass(frozen=True)
class ManifestRow:
    """One validated manifest row."""

    url: str
    bank: str
    doc_type: str
    title: str
    retrieval_date: str
    sha256: str
    licence: str
    local_path: str
    doc_id: str
    notes: str = ""

    def as_dict(self) -> dict[str, str]:
        data = asdict(self)
        if not data.get("notes"):
            data.pop("notes", None)
        return data


def load_manifest(path: str | Path) -> list[ManifestRow]:
    """Read and validate the manifest. Raises ManifestError on a bad row."""
    manifest_path = Path(path)
    if not manifest_path.exists():
        raise ManifestError(f"manifest not found: {manifest_path}")
    rows: list[ManifestRow] = []
    with manifest_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ManifestError(f"manifest has no header: {manifest_path}")
        missing = [name for name in MANIFEST_FIELDS if name not in reader.fieldnames]
        if missing:
            raise ManifestError(f"manifest missing columns: {','.join(missing)}")
        for line, raw in enumerate(reader, start=2):
            doc_id = (raw.get("doc_id") or "").strip()
            digest = (raw.get("sha256") or "").strip().lower()
            if not doc_id:
                raise ManifestError(f"manifest row {line} has no doc_id")
            if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
                raise ManifestError(f"manifest row {line} has an invalid sha256")
            rows.append(
                ManifestRow(
                    url=(raw.get("url") or "").strip(),
                    bank=(raw.get("bank") or "").strip(),
                    doc_type=(raw.get("doc_type") or "").strip(),
                    title=(raw.get("title") or "").strip(),
                    retrieval_date=(raw.get("retrieval_date") or "").strip(),
                    sha256=digest,
                    licence=(raw.get("licence") or "").strip(),
                    local_path=(raw.get("local_path") or "").strip(),
                    doc_id=doc_id,
                    notes=(raw.get("notes") or "").strip(),
                )
            )
    return rows


def index_by_doc_id(rows: list[ManifestRow]) -> dict[str, ManifestRow]:
    """Map doc_id to row. Duplicate doc_id values are a manifest error."""
    index: dict[str, ManifestRow] = {}
    for row in rows:
        if row.doc_id in index:
            raise ManifestError(f"duplicate doc_id in manifest: {row.doc_id}")
        index[row.doc_id] = row
    return index


def find_row(rows: list[ManifestRow], identifier: str) -> ManifestRow | None:
    """Resolve a manifest_row_id by doc_id, URL or 1-based row number."""
    if not identifier:
        return None
    for row in rows:
        if row.doc_id == identifier or row.url == identifier:
            return row
    if identifier.isdigit():
        position = int(identifier)
        if 1 <= position <= len(rows):
            return rows[position - 1]
    return None


def sha256_bytes(data: bytes) -> str:
    """Lowercase hex SHA-256 of a byte string."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str | Path) -> str:
    """Lowercase hex SHA-256 of a file, streamed."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(_DIGEST_CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_digest(expected: str, actual: str, *, name: str, logger: logging.Logger | None = None) -> None:
    """Raise HashMismatch unless expected equals actual, logging both."""
    expected_lower = expected.strip().lower()
    if expected_lower == actual:
        return
    if logger is not None:
        logger.error(
            f"manifest hash mismatch expected_sha256={expected_lower} "
            f"actual_sha256={actual} file={name}",
            extra={
                "request_id": "-",
                "duration_ms": None,
                "stage": "parse",
                "error": {
                    "code": "HASH_MISMATCH",
                    "type": "validation",
                    "message": "stored file does not match manifest sha256",
                    "retryable": False,
                },
            },
        )
    raise HashMismatch(expected_lower, actual)


def resolve_local_path(row: ManifestRow, manifest_path: str | Path) -> Path:
    """Resolve a repo-relative manifest path from the current or repo root."""
    raw = Path(row.local_path)
    if raw.is_absolute():
        return raw
    candidates = [Path.cwd() / raw, Path(manifest_path).resolve().parent.parent / raw]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]


class ManifestGuard:
    """Loaded manifest used by the API and the worker."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.rows = load_manifest(self.path)
        self.by_doc_id = index_by_doc_id(self.rows)

    def find(self, identifier: str) -> ManifestRow | None:
        return find_row(self.rows, identifier)

    def row_for(self, doc_id: str) -> ManifestRow:
        row = self.by_doc_id.get(doc_id)
        if row is None:
            raise ManifestError(f"unknown doc_id: {doc_id}")
        return row

    def verify_file(self, row: ManifestRow, path: str | Path, logger: logging.Logger | None = None) -> str:
        actual = sha256_file(path)
        verify_digest(row.sha256, actual, name=str(path), logger=logger)
        return actual

    def verify_row_digest(self, row: ManifestRow, submitted: str, logger: logging.Logger | None = None) -> None:
        verify_digest(submitted, row.sha256, name=row.doc_id, logger=logger)

    def local_path(self, row: ManifestRow) -> Path:
        return resolve_local_path(row, self.path)
