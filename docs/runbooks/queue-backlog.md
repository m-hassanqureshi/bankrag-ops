# Runbook: Queue backlog

Alert: `RagQueueBacklog`, warning, ready messages above 10 for 5 minutes.
Requirement: MON-08, ING-07.

Status: measured on 2026-12-10. A full six-document manifest replay into a clean collection
reached ready depth 6 and drained in 83.8 s with one worker on the demo host. A threshold of 10
is above that complete replay, so a sustained depth above 10 means producers are outpacing the
worker rather than a normal bulk import.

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
