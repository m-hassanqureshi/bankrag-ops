"""Ingestion worker: consume document.requested.v1, process, ack, retry or DLQ.

Runs as its own process with `python -m app.worker`, or as an inline background
task inside the API when INGESTION_INLINE_WORKER=true so a single container can
demo the full path. Ack is manual. A message is republished with attempt + 1
until the retry budget is spent, then it is published to the dead letter queue
with its failure detail and acked.

Covers: ING-07, ING-09, ING-10, ARCH-09.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import aio_pika

from app.config import Settings, load_settings
from app.embedder import EmbeddingClient
from app.indexer import QdrantIndexer
from app.jobs import JobStore
from app.log import configure_logging, log_event
from app.pipeline import process_document
from app.producer import SCHEMA_VERSION, publish_message

_REQUIRED_BODY_KEYS = (
    "schema_version",
    "job_id",
    "request_id",
    "manifest_row",
    "payload_ref",
    "dedupe_key",
    "attempt",
)


def validate_message(body: Any) -> str | None:
    """Return an error code when the message violates the contract."""
    if not isinstance(body, dict):
        return "MESSAGE_NOT_OBJECT"
    missing = [key for key in _REQUIRED_BODY_KEYS if key not in body]
    if missing:
        return "MESSAGE_MISSING_FIELDS"
    if body.get("schema_version") != SCHEMA_VERSION:
        return "SCHEMA_VERSION_UNSUPPORTED"
    if not isinstance(body.get("manifest_row"), dict):
        return "MANIFEST_ROW_INVALID"
    if not str(body["manifest_row"].get("doc_id") or ""):
        return "MANIFEST_ROW_INVALID"
    if len(str(body.get("dedupe_key") or "")) != 64:
        return "DEDUPE_KEY_INVALID"
    return None


def _dead_letter_body(body: dict[str, Any], outcome_message: str, code: str, stage: str) -> dict[str, Any]:
    payload = dict(body)
    payload["failure"] = {
        "code": code,
        "stage": stage,
        "message": outcome_message,
        "schema_version": SCHEMA_VERSION,
    }
    return payload


async def _republish(settings: Settings, body: dict[str, Any], attempt: int) -> None:
    next_body = dict(body)
    next_body["attempt"] = attempt
    next_body["schema_version"] = SCHEMA_VERSION
    headers = {
        "schema_version": SCHEMA_VERSION,
        "request_id": str(next_body.get("request_id", "")),
        "job_id": str(next_body.get("job_id", "")),
        "doc_id": str(next_body.get("manifest_row", {}).get("doc_id", "")),
        "dedupe_key": str(next_body.get("dedupe_key", "")),
        "attempt": str(attempt),
    }
    await publish_message(
        settings.rabbitmq_url,
        settings.rabbitmq_queue,
        next_body,
        headers=headers,
        message_id=str(next_body.get("dedupe_key", "")),
    )


async def _dead_letter(
    settings: Settings,
    body: dict[str, Any],
    *,
    code: str,
    stage: str,
    message: str,
) -> None:
    headers = {
        "schema_version": SCHEMA_VERSION,
        "request_id": str(body.get("request_id", "")),
        "job_id": str(body.get("job_id", "")),
        "doc_id": str(body.get("manifest_row", {}).get("doc_id", "")),
        "dedupe_key": str(body.get("dedupe_key", "")),
        "attempt": str(body.get("attempt", 1)),
        "x-error-code": code,
        "x-error-stage": stage,
    }
    await publish_message(
        settings.rabbitmq_url,
        settings.dead_letter_queue,
        _dead_letter_body(body, message, code, stage),
        headers=headers,
        message_id=str(body.get("dedupe_key", "")),
    )


async def handle_message(
    message: aio_pika.abc.AbstractIncomingMessage,
    *,
    settings: Settings,
    store: JobStore,
    indexer: QdrantIndexer,
    embedder: EmbeddingClient,
    logger: logging.Logger,
) -> None:
    """Process one delivery. Always settles the delivery exactly once."""
    try:
        try:
            body = json.loads(message.body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            log_event(logger, "error", "message rejected: not json", stage="parse")
            try:
                await _dead_letter(
                    settings,
                    {"dedupe_key": "", "attempt": 1},
                    code="MESSAGE_NOT_JSON",
                    stage="parse",
                    message="message body is not valid JSON",
                )
            except Exception:
                pass
            await message.ack()
            return

        error_code = validate_message(body)
        if error_code is not None:
            log_event(
                logger,
                "error",
                f"message rejected: {error_code}",
                str(body.get("request_id", "")) if isinstance(body, dict) else "",
                stage="parse",
            )
            try:
                await _dead_letter(
                    settings,
                    body if isinstance(body, dict) else {},
                    code=error_code,
                    stage="parse",
                    message="message failed schema validation",
                )
            except Exception:
                pass
            await message.ack()
            return

        request_id = str(body["request_id"])
        job_id = str(body["job_id"])
        attempt = int(body.get("attempt", 1))
        doc_id = str(body["manifest_row"]["doc_id"])

        job = store.get(job_id)
        document = job.documents.get(doc_id) if job is not None else None
        if document is None:
            log_event(
                logger,
                "error",
                "message for unknown job or document",
                request_id,
                job_id=job_id,
                stage="parse",
            )
            await message.ack()
            return
        if document.status == "succeeded":
            log_event(logger, "info", "duplicate delivery skipped", request_id, job_id=job_id)
            await message.ack()
            return

        outcome = await asyncio.to_thread(
            process_document,
            store,
            job_id,
            document,
            request_id=request_id,
            indexer=indexer,
            embedder=embedder,
            settings=settings,
            logger=logger,
            attempt=attempt,
        )

        if outcome.success:
            await message.ack()
            return

        if outcome.retryable and attempt < settings.retry_budget:
            try:
                await _republish(settings, body, attempt + 1)
            except Exception as exc:  # noqa: BLE001 - requeue beats losing the message
                log_event(
                    logger,
                    "error",
                    f"retry publish failed: {type(exc).__name__}",
                    request_id,
                    job_id=job_id,
                )
                await message.nack(requeue=True)
                return
            await message.ack()
            return

        try:
            await _dead_letter(
                settings,
                body,
                code=outcome.code,
                stage=outcome.stage,
                message=outcome.message,
            )
        except Exception as exc:  # noqa: BLE001
            log_event(
                logger,
                "error",
                f"dead letter publish failed: {type(exc).__name__}",
                request_id,
                job_id=job_id,
            )
            await message.nack(requeue=True)
            return
        await message.ack()
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001 - never kill the consumer loop
        log_event(
            logger,
            "error",
            f"message handler error: {type(exc).__name__}",
            stage="parse",
        )
        try:
            await message.nack(requeue=True)
        except Exception:
            pass


async def run_consumer(
    settings: Settings,
    store: JobStore,
    indexer: QdrantIndexer,
    embedder: EmbeddingClient,
    logger: logging.Logger,
    stop_event: asyncio.Event | None = None,
) -> None:
    """Consume until cancelled, reconnecting with a fixed delay."""
    stop_event = stop_event or asyncio.Event()
    while not stop_event.is_set():
        connection = None
        try:
            connection = await aio_pika.connect_robust(settings.rabbitmq_url)
            channel = await connection.channel()
            await channel.set_qos(prefetch_count=settings.prefetch)
            await channel.declare_queue(settings.dead_letter_queue, durable=True)
            queue = await channel.declare_queue(settings.rabbitmq_queue, durable=True)

            async def on_message(message: aio_pika.abc.AbstractIncomingMessage) -> None:
                await handle_message(
                    message,
                    settings=settings,
                    store=store,
                    indexer=indexer,
                    embedder=embedder,
                    logger=logger,
                )

            await queue.consume(on_message, no_ack=False)
            log_event(
                logger,
                "info",
                "worker consuming",
                job_id=None,
            )
            await stop_event.wait()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - broker may not be up yet
            log_event(
                logger,
                "warn",
                f"worker waiting for broker: {type(exc).__name__}",
            )
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=5)
            except asyncio.TimeoutError:
                pass
        finally:
            if connection is not None:
                try:
                    await connection.close()
                except Exception:
                    pass


def main() -> None:
    """Entry point for `python -m app.worker`."""
    settings = load_settings()
    logger = configure_logging(settings.service, settings.log_level)
    store = JobStore(settings.jobs_snapshot, settings.job_list_limit)
    indexer = QdrantIndexer(
        settings.qdrant_url,
        settings.qdrant_collection,
        dim=settings.embedding_dim,
        shard_number=settings.qdrant_shard_number,
        api_key=settings.qdrant_api_key,
    )
    embedder = EmbeddingClient(
        settings.embedding_url,
        settings.embedding_model,
        settings.embedding_version,
        batch_size=settings.embedding_batch_size,
        timeout_s=settings.embedding_timeout_s,
    )
    try:
        asyncio.run(run_consumer(settings, store, indexer, embedder, logger))
    except KeyboardInterrupt:
        pass
    finally:
        indexer.close()


if __name__ == "__main__":
    main()
