# RabbitMQ messages

Three versioned message schemas in this directory. Each message carries `request_id`, `job_id` and
`schema_version`, and is validated by producer and consumer (ARCH-09). At-least-once delivery,
idempotent consumers.

| Message | Schema | Exchange | Queue | Routing key | DLQ | Ack mode |
|---|---|---|---|---|---|---|
| document.requested.v1 | document.requested.v1.schema.json | rag.documents (topic, durable) | rag.ingest.document | document.requested.v1 | rag.ingest.document.dlq | manual |
| document.indexed.v1 | document.indexed.v1.schema.json | rag.events (topic, durable) | rag.ingest.events | document.indexed.v1 | rag.ingest.events.dlq | manual |
| document.failed.v1 | document.failed.v1.schema.json | rag.events (topic, durable) | rag.ingest.events | document.failed.v1 | rag.ingest.events.dlq | manual |

## Rules

- Ack mode is manual. A message is acked only after the worker has committed its state.
- Prefetch is configuration, see ADR-0006. No value is fixed in these contracts.
- Delivery is at-least-once, so a redelivered message may be processed twice. Correctness comes from
  the idempotent upsert keyed on `dedupe_key`, which equals the document `sha256`.
- The retry budget and redelivery backoff are configuration, see ADR-0006.
- A poison message that exhausts the retry budget is published to the queue's DLQ with its failure
  detail and is not requeued indefinitely.
- `attempt` starts at 1 and is incremented by the producer on republish; consumers use it for
  logging only, never for business logic.
- Message bodies never contain document bytes, prompts, api keys or customer text.
- Queue and exchange names are part of the contract. Renaming requires a new `.vN` schema.
