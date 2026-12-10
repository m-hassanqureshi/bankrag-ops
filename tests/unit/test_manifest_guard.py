"""Manifest guard: digest equality, mismatch logging, bad manifests.

Covers: ING-11, DATA-01, DATA-06.
"""

from __future__ import annotations

import csv
import hashlib
import logging
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))

from runtime import claim_app_package, release_app_package  # noqa: E402

claim_app_package()

from app.errors import HashMismatch, ManifestError  # noqa: E402
from app.manifest import (  # noqa: E402
    MANIFEST_FIELDS,
    ManifestGuard,
    find_row,
    load_manifest,
    resolve_local_path,
    sha256_bytes,
    verify_digest,
)

release_app_package()


def _write_manifest(path: Path, rows: list[dict[str, str]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(MANIFEST_FIELDS))
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path


def _row(doc_id: str, digest: str, local_path: str) -> dict[str, str]:
    return {
        "url": f"https://example.test/{doc_id}.pdf",
        "bank": "hbl",
        "doc_type": "terms",
        "title": f"Terms {doc_id}",
        "retrieval_date": "2025-01-01",
        "sha256": digest,
        "licence": "public",
        "local_path": local_path,
        "doc_id": doc_id,
    }


class _Capture(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def test_verified_file_passes_guard(tmp_path):
    document = tmp_path / "data" / "raw" / "doc-1.pdf"
    document.parent.mkdir(parents=True)
    document.write_bytes(b"%PDF-1.4 fake bytes")
    digest = hashlib.sha256(document.read_bytes()).hexdigest()
    manifest = _write_manifest(
        tmp_path / "data" / "manifest.csv",
        [_row("doc-1", digest, "data/raw/doc-1.pdf")],
    )
    guard = ManifestGuard(manifest)
    row = guard.find("doc-1")
    assert row is not None
    assert guard.verify_file(row, document) == digest
    assert resolve_local_path(row, manifest) == document


def test_digest_mismatch_raises_and_logs_both_hashes(tmp_path):
    document = tmp_path / "doc-2.pdf"
    document.write_bytes(b"actual bytes")
    actual = sha256_bytes(document.read_bytes())
    expected = "0" * 64
    logger = logging.getLogger("test.manifest")
    logger.setLevel(logging.DEBUG)
    capture = _Capture()
    logger.addHandler(capture)
    try:
        with pytest.raises(HashMismatch) as raised:
            verify_digest(expected, actual, name="doc-2.pdf", logger=logger)
    finally:
        logger.removeHandler(capture)
    assert raised.value.expected == expected
    assert raised.value.actual == actual
    assert capture.messages
    assert expected in capture.messages[0]
    assert actual in capture.messages[0]


def test_find_row_accepts_doc_id_url_and_row_number(tmp_path):
    digest = "a" * 64
    manifest = _write_manifest(
        tmp_path / "manifest.csv",
        [_row("doc-1", digest, "docs/one.pdf"), _row("doc-2", "b" * 64, "docs/two.pdf")],
    )
    rows = load_manifest(manifest)
    assert find_row(rows, "doc-2").doc_id == "doc-2"
    assert find_row(rows, "https://example.test/doc-1.pdf").doc_id == "doc-1"
    assert find_row(rows, "2").doc_id == "doc-2"
    assert find_row(rows, "missing") is None


def test_manifest_missing_column_is_rejected(tmp_path):
    manifest = tmp_path / "manifest.csv"
    manifest.write_text("url,bank,doc_id\nhttps://example.test/a.pdf,hbl,doc-1\n", encoding="utf-8")
    with pytest.raises(ManifestError):
        load_manifest(manifest)


def test_manifest_invalid_digest_is_rejected(tmp_path):
    manifest = _write_manifest(
        tmp_path / "manifest.csv",
        [_row("doc-1", "not-a-digest", "docs/one.pdf")],
    )
    with pytest.raises(ManifestError):
        load_manifest(manifest)


def test_missing_manifest_file_is_rejected(tmp_path):
    with pytest.raises(ManifestError):
        load_manifest(tmp_path / "absent.csv")
