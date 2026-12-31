"""Document processing pipeline shared by inline and standalone workers.

Order is fixed: hash guard, parse, redact, chunk, embed, upsert, record. The
redaction happens before chunking and embedding so no raw identifier can reach
a vector or a payload. A failure is recorded against the document and reported
as an outcome; it never raises out of this function.

Covers: ING-01 to ING-13, ADR-0016.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path

from app.chunker import chunk_document
from app.config import Settings
from app.embedder import EmbeddingClient
from app.errors import HashMismatch, IngestionError, InvalidDocument
from app.indexer import QdrantIndexer
from app.jobs import JobDocument, JobStore, utc_now
from app.log import log_event
from app.parser import Page, ParsedDocument, parse_pdf
from app.redaction import redact_pages, save_redaction_map


@dataclass
class PipelineOutcome:
    """Result of one document attempt."""

    doc_id: str
    success: bool
    stage: str
    code: str = ""
    message: str = ""
    retryable: bool = False
    chunks_indexed: int = 0
    duplicates_skipped: int = 0
    duration_ms: float = 0.0


def _redacted_document(parsed: ParsedDocument, version: str) -> tuple[ParsedDocument, dict[str, str]]:
    page_texts = [page.text for page in parsed.pages]
    redacted_pages, mapping, _counts = redact_pages(page_texts, version=version)
    pages = [
        Page(number=page.number, text=text)
        for page, text in zip(parsed.pages, redacted_pages, strict=True)
    ]
    redacted = ParsedDocument(
        pages=pages,
        text="\n\n".join(text for text in redacted_pages if text),
        parser_version=parsed.parser_version,
        effective_date=parsed.effective_date,
        page_count=parsed.page_count,
        metadata=dict(parsed.metadata),
    )
    return redacted, mapping


def embedding_input(chunk) -> str:
    """Prefix title and section so fragments keep document context in the vector."""
    title = " ".join(str(getattr(chunk, "title", "") or "").split())[:80]
    section = " ".join(str(getattr(chunk, "section", "") or "").split())[:80]
    header = " | ".join(part for part in (title, section) if part)
    return f"{header}\n{chunk.text}" if header else chunk.text


def _actual_digest(path: Path) -> str:
    from app.manifest import sha256_file

    return sha256_file(path)


def process_document(
    store: JobStore,
    job_id: str,
    document: JobDocument,
    *,
    request_id: str,
    indexer: QdrantIndexer,
    embedder: EmbeddingClient,
    settings: Settings,
    logger: logging.Logger,
    attempt: int = 1,
) -> PipelineOutcome:
    """Run one document through the pipeline and record its outcome."""
    started = time.perf_counter()
    doc_id = document.doc_id
    stage = "parse"
    store.mark_running(job_id, doc_id, attempt=attempt)

    try:
        path = Path(document.payload_ref)
        expected = str(document.manifest_row.get("sha256") or "")
        stage_started = time.perf_counter()
        if not expected:
            raise InvalidDocument("manifest row has no sha256")
        if not path.exists():
            raise InvalidDocument(f"document file not found: {path.name}")
        actual = _actual_digest(path)
        if actual != expected.strip().lower():
            raise HashMismatch(expected.strip().lower(), actual)
        parsed = parse_pdf(path)
        ocr_pages = parsed.metadata.get("ocr_pages")
        if ocr_pages:
            log_event(
                logger,
                "info",
                "pages recovered with OCR",
                request_id,
                0.0,
                job_id=job_id,
                stage="parse",
                ocr_pages=ocr_pages,
            )
        empty_pages = parsed.metadata.get("empty_pages")
        if empty_pages:
            log_event(
                logger,
                "warning",
                "document has pages without a text layer",
                request_id,
                0.0,
                job_id=job_id,
                stage="parse",
                empty_pages=empty_pages,
            )
        log_event(
            logger,
            "info",
            "document parsed",
            request_id,
            round((time.perf_counter() - stage_started) * 1000, 2),
            job_id=job_id,
            stage="parse",
        )

        stage = "chunk"
        stage_started = time.perf_counter()
        redacted, mapping = _redacted_document(parsed, settings.redaction_version)
        if settings.redaction_map_dir:
            save_redaction_map(mapping, settings.redaction_map_dir, doc_id)
        row = document.manifest_row
        chunks = chunk_document(
            doc_id,
            redacted,
            bank=str(row.get("bank") or ""),
            doc_type=str(row.get("doc_type") or "other"),
            title=str(row.get("title") or doc_id),
            url=str(row.get("url") or ""),
            effective_date=redacted.effective_date,
            chunk_size=settings.chunk_size,
            overlap_ratio=settings.chunk_overlap,
            min_chunk_size=settings.min_chunk_size,
            classification=settings.classification,
        )
        log_event(
            logger,
            "info",
            "document chunked",
            request_id,
            round((time.perf_counter() - stage_started) * 1000, 2),
            job_id=job_id,
            stage="chunk",
        )

        stage = "embed"
        stage_started = time.perf_counter()
        indexer.ensure_collection()
        existing = indexer.existing_content_hashes(doc_id)
        pending = [
            chunk
            for chunk in chunks
            if existing.get(chunk.chunk_id, "") != chunk.content_hash
        ]
        duplicates_skipped = len(chunks) - len(pending)
        if pending:
            vectors, embedding_version = embedder.embed(
                [embedding_input(chunk) for chunk in pending]
            )
        else:
            vectors, embedding_version = [], settings.embedding_version
        log_event(
            logger,
            "info",
            "chunks embedded",
            request_id,
            round((time.perf_counter() - stage_started) * 1000, 2),
            job_id=job_id,
            stage="embed",
        )

        stage = "upsert"
        stage_started = time.perf_counter()
        if pending:
            indexer.upsert(
                pending,
                vectors,
                embedding_version=embedding_version,
                parser_version=settings.parser_version,
                config_id=settings.config_id,
                ingested_at=utc_now(),
            )
        indexer.delete_stale_chunks(doc_id, [chunk.chunk_id for chunk in chunks])
        log_event(
            logger,
            "info",
            "chunks upserted",
            request_id,
            round((time.perf_counter() - stage_started) * 1000, 2),
            job_id=job_id,
            stage="upsert",
        )

        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        store.record_success(
            job_id,
            doc_id,
            chunks_indexed=len(pending),
            duplicates_skipped=duplicates_skipped,
        )
        log_event(
            logger,
            "info",
            "document indexed",
            request_id,
            duration_ms,
            job_id=job_id,
            stage="upsert",
        )
        return PipelineOutcome(
            doc_id=doc_id,
            success=True,
            stage="upsert",
            chunks_indexed=len(pending),
            duplicates_skipped=duplicates_skipped,
            duration_ms=duration_ms,
        )
    except IngestionError as exc:
        stage = exc.stage if exc.stage else stage
        retryable = exc.retryable
        code = exc.code
        detail = exc.message
    except Exception as exc:  # noqa: BLE001 - isolate one document from the batch
        retryable = True
        code = "PIPELINE_ERROR"
        detail = f"unexpected failure: {type(exc).__name__}"

    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    store.record_failure(job_id, doc_id, stage, code, detail, retryable=retryable)
    log_event(
        logger,
        "error",
        "document failed",
        request_id,
        duration_ms,
        job_id=job_id,
        stage=stage,
        error={
            "code": code,
            "type": "validation" if not retryable else "internal",
            "message": detail,
            "retryable": retryable,
        },
    )
    return PipelineOutcome(
        doc_id=doc_id,
        success=False,
        stage=stage,
        code=code,
        message=detail,
        retryable=retryable,
        duration_ms=duration_ms,
    )
