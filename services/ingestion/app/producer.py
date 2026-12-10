"""RabbitMQ producer for document.requested.v1 messages.

One message per document, durable queue, request_id and job_id in headers and
body, dedupe_key equal to the manifest SHA-256.

Covers: ING-09, ING-10, ARCH-09.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import aio_pika
from aio_pika import DeliveryMode, Message

from app.config import Settings

SCHEMA_VERSION = "v1"
_REQUIRED_MANIFEST_KEYS = (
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


def build_document_message(
    *,
    job_id: str,
    request_id: str,
    manifest_row: dict[str, Any],
    payload_ref: str,
    dedupe_key: str,
    attempt: int = 1,
) -> dict[str, Any]:
    """Build and validate a document.requested.v1 body."""
    missing = [key for key in _REQUIRED_MANIFEST_KEYS if not manifest_row.get(key)]
    if missing:
        raise ValueError(f"manifest row missing fields: {','.join(missing)}")
    if len(dedupe_key) != 64:
        raise ValueError("dedupe_key must be a sha256 hex digest")
    if attempt < 1:
        raise ValueError("attempt starts at 1")
    return {
        "schema_version": SCHEMA_VERSION,
        "job_id": job_id,
        "request_id": request_id,
        "manifest_row": dict(manifest_row),
        "payload_ref": payload_ref,
        "dedupe_key": dedupe_key,
        "attempt": attempt,
        "enqueued_at": datetime.now(timezone.utc).isoformat(),
    }


def message_headers(body: dict[str, Any]) -> dict[str, str]:
    """Headers mirror the body fields that must survive routing."""
    return {
        "schema_version": str(body["schema_version"]),
        "request_id": str(body["request_id"]),
        "job_id": str(body["job_id"]),
        "doc_id": str(body["manifest_row"]["doc_id"]),
        "dedupe_key": str(body["dedupe_key"]),
        "attempt": str(body["attempt"]),
    }


async def publish_message(
    rabbitmq_url: str,
    queue_name: str,
    body: dict[str, Any],
    headers: dict[str, str] | None = None,
    message_id: str | None = None,
) -> None:
    """Publish a persistent JSON message to a durable queue."""
    connection = await aio_pika.connect_robust(rabbitmq_url)
    try:
        channel = await connection.channel()
        await channel.declare_queue(queue_name, durable=True)
        message = Message(
            body=json.dumps(body, ensure_ascii=True).encode("utf-8"),
            headers=headers or {},
            content_type="application/json",
            delivery_mode=DeliveryMode.PERSISTENT,
            message_id=message_id,
        )
        await channel.default_exchange.publish(message, routing_key=queue_name)
    finally:
        await connection.close()


async def publish_document(
    settings: Settings,
    *,
    job_id: str,
    request_id: str,
    manifest_row: dict[str, Any],
    payload_ref: str,
    dedupe_key: str,
    attempt: int = 1,
) -> dict[str, Any]:
    """Publish one document.requested.v1 message and return its body."""
    body = build_document_message(
        job_id=job_id,
        request_id=request_id,
        manifest_row=manifest_row,
        payload_ref=payload_ref,
        dedupe_key=dedupe_key,
        attempt=attempt,
    )
    await publish_message(
        settings.rabbitmq_url,
        settings.rabbitmq_queue,
        body,
        headers=message_headers(body),
        message_id=body["dedupe_key"],
    )
    return body
