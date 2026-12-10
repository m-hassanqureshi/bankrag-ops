"""Typed ingestion failures mapped to the shared error envelope.

Every exception carries a stable code, the stage it happened in and whether a
retry may succeed, so the worker can decide between requeue and dead letter.

Covers: ING-07, ING-10, ING-11, REL-04.
"""

from __future__ import annotations


class IngestionError(Exception):
    """Base class for recoverable pipeline failures."""

    code = "INGESTION_ERROR"
    stage = "parse"
    retryable = False

    def __init__(self, message: str, code: str | None = None, retryable: bool | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if retryable is not None:
            self.retryable = retryable


class InvalidDocument(IngestionError):
    """The file is empty, not a PDF, or violates a manifest constraint."""

    code = "INVALID_DOCUMENT"


class UnparseableDocument(IngestionError):
    """The file is a PDF but yields no usable text, or is encrypted."""

    code = "UNPARSEABLE_DOCUMENT"


class HashMismatch(IngestionError):
    """Stored bytes do not match the manifest SHA-256."""

    code = "HASH_MISMATCH"

    def __init__(self, expected: str, actual: str) -> None:
        super().__init__(f"sha256 mismatch: expected {expected}, actual {actual}")
        self.expected = expected
        self.actual = actual


class ManifestError(IngestionError):
    """The manifest is missing or a row cannot be resolved."""

    code = "MANIFEST_INVALID"


class EmbeddingError(IngestionError):
    """The embedding service failed or returned a malformed response."""

    code = "EMBEDDING_FAILED"
    stage = "embed"
    retryable = True


class IndexingError(IngestionError):
    """Qdrant rejected a write."""

    code = "UPSERT_FAILED"
    stage = "upsert"
    retryable = True


class ChunkingError(IngestionError):
    """The chunker could not produce any chunk."""

    code = "CHUNKING_FAILED"
    stage = "chunk"
