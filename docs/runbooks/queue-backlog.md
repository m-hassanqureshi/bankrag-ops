# Runbook: Queue backlog

Alert: `RagQueueBacklog`, warning, ready messages above the configured depth.
Requirement: MON-08, ING-07.

Status: the alert expression is defined but its threshold is still TBD because no backlog run exists.
Do not set a number without a measurement; use the RabbitMQ UI during a real backlog first.

## Confirm

```
curl -s -u rag:rag http://localhost:15672/api/queues | python -c "import json,sys; d=json.load(sys.stdin); print([(q['name'], q['messages_ready'], q['messages_unacknowledged']) for q in d])"
docker compose logs --tail=100 ingestion
```

## Triage

1. If `messages_ready` grows and `messages_unacknowledged` is flat, the worker is not consuming:
   check `INGESTION_INLINE_WORKER` and the worker process.
2. If unacknowledged grows, batches are failing or slow. Check the job errors for a repeated
   `UPSERT_FAILED` or `EMBEDDING_UNAVAILABLE`.
3. Poison messages are retried three times and then routed to `ingest.documents.dlq`. Inspect the DLQ
   before replaying.
4. Qdrant upserts are the slow stage on this host (seconds per document), so a backlog during a bulk
   ingest is expected.

## Mitigate

- Add a second ingestion worker after the demo profile enables it; the store is shared through the
  jobs snapshot and the Qdrant collection.
- Pause producers rather than dropping messages. RabbitMQ keeps durable messages.
- Replay the DLQ only after the root cause is fixed and after recording the message ids.

## Record

Queue depth over time, worker count, per-document duration from the ingestion logs, and the config id.
