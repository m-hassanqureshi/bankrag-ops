"""RabbitMQ pipeline: durable document message, headers, validation.

Skips when RABBITMQ_URL is unreachable. Run inside the compose network to
exercise it, for example:
`docker compose run --rm -e RABBITMQ_URL=amqp://rag:rag@rabbitmq:5672/ ...`

Covers: ING-09, ING-10, ARCH-09.
"""

from __future__ import annotations

import asyncio
import json
import sys
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))

from runtime import (  # noqa: E402
    claim_app_package,
    rabbitmq_available,
    rabbitmq_url,
    release_app_package,
)

claim_app_package()

from app.config import load_settings  # noqa: E402
from app.jobs import JobDocument, JobStore  # noqa: E402
from app.producer import build_document_message, publish_document  # noqa: E402
from app.worker import validate_message  # noqa: E402

release_app_package()

pytestmark = pytest.mark.skipif(
    not rabbitmq_available(),
    reason="RabbitMQ is not reachable at RABBITMQ_URL",
)

ROW = {
    "url": "https://example.test/terms.pdf",
    "bank": "hbl",
    "doc_type": "terms",
    "title": "Consumer Terms",
    "retrieval_date": "2025-01-01",
    "sha256": "a" * 64,
    "licence": "public",
    "local_path": "data/raw/terms.pdf",
    "doc_id": "doc-mq-1",
}


def test_published_message_matches_contract_and_lands_on_queue(tmp_path):
    async def scenario() -> None:
        import aio_pika

        settings = replace(
            load_settings(),
            rabbitmq_url=rabbitmq_url(),
            rabbitmq_queue=f"ingest.test.{uuid.uuid4().hex[:8]}",
        )
        store = JobStore(tmp_path / "jobs.json")
        document = JobDocument(
            doc_id=ROW["doc_id"],
            manifest_row=ROW,
            payload_ref="/tmp/terms.pdf",
            request_id="req-mq-1",
        )
        job = store.create_job([document], request_id="req-mq-1")

        connection = await aio_pika.connect_robust(settings.rabbitmq_url)
        channel = await connection.channel()
        try:
            queue = await channel.declare_queue(settings.rabbitmq_queue, durable=True)
            await publish_document(
                settings,
                job_id=job.job_id,
                request_id="req-mq-1",
                manifest_row=ROW,
                payload_ref="/tmp/terms.pdf",
                dedupe_key=ROW["sha256"],
            )
            message = await queue.get(no_ack=False, timeout=5)
            assert message is not None
            body = json.loads(message.body.decode("utf-8"))
            assert validate_message(body) is None
            assert body["schema_version"] == "v1"
            assert body["dedupe_key"] == ROW["sha256"]
            assert body["manifest_row"]["doc_id"] == ROW["doc_id"]
            assert message.headers["request_id"] == "req-mq-1"
            assert message.headers["job_id"] == job.job_id
            assert message.headers["dedupe_key"] == ROW["sha256"]
            await message.ack()
            await channel.queue_delete(settings.rabbitmq_queue)
        finally:
            await channel.close()
            await connection.close()

    asyncio.run(scenario())


def test_message_schema_validation_rejects_bad_versions():
    body = build_document_message(
        job_id="job-1",
        request_id="req-1",
        manifest_row=ROW,
        payload_ref="/tmp/terms.pdf",
        dedupe_key=ROW["sha256"],
    )
    assert validate_message(body) is None
    assert validate_message(dict(body, schema_version="v2")) == "SCHEMA_VERSION_UNSUPPORTED"
    missing = dict(body)
    missing.pop("dedupe_key")
    assert validate_message(missing) == "MESSAGE_MISSING_FIELDS"
    assert validate_message("not-an-object") == "MESSAGE_NOT_OBJECT"
