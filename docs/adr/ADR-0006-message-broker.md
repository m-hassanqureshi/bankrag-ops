# ADR-0006: Message Broker

- Status: Accepted
- Date: 2026-12-10

## Context

ING-09 requires document ingestion to be asynchronous: the producer publishes one message per
document to a durable queue and a pool of workers consumes it, so worker count is independent of the
API process. ING-10 requires manual ack, bounded prefetch, at-least-once delivery with idempotent
upsert, a retry budget and a dead-letter queue that records poison messages.

ARCH-09 fixes the transport contract: RabbitMQ for asynchronous work, with `request_id`, `job_id` and
a schema version carried and validated at both ends. ING-07 requires per-document failure isolation
so one bad PDF does not stop a batch, and SCALE-01 requires ingestion to scale by consumer count.

A large upload must not occupy an API worker for the duration of parsing, chunking and embedding.
That is the concrete failure the broker removes: with synchronous ingestion, a 200-page PDF holds a
request slot and the query path loses capacity to an offline job (ARCH-05).

## Decision

RabbitMQ with one durable queue for document jobs, plus one dead-letter queue.

| Element | Decision |
|---|---|
| Exchange | direct, one routing key |
| Queue | durable, one message per document |
| Ack | manual, after the document is fully upserted |
| Prefetch | bounded, config value, set in .env |
| Delivery | at-least-once |
| Duplicate safety | idempotent upsert keyed on `content_hash` (ING-06) |
| Retry | delivery count against a configured budget, then DLQ |
| DLQ | records the message, headers, failure stage and error text |

Message layout: `request_id`, `job_id`, `schema_version`, `doc_id`, `content_hash`, source path or
URL, and the submission timestamp, in headers and in the body. Both ends validate the schema and
reject a mismatch with a log entry rather than a partial parse (ARCH-09, LOG-02).

The producer is the ingestion API, which writes job state and returns a `job_id` immediately. The
consumers are ingestion workers. Worker count changes with `docker compose up -d --scale
ingestion-worker=N`, with no configuration edit (SCALE-01, SCALE-09). Because at-least-once can
deliver the same document twice, the worker's upsert is keyed on `content_hash`, so a redelivery
cannot create a second copy of the same chunks (ING-06, REL-05).

Retry budget is counted per message, not per worker. When the budget is exhausted the message goes
to the DLQ and the job status records that document as failed with its reason, while the rest of the
batch continues (ING-07, ING-10).

## Alternatives

- Synchronous HTTP ingestion inside the request. Removes a container, but a large upload blocks an API
  worker, retries happen inside the request, and a crash mid-document leaves ambiguous job state.
  Directly conflicts with ARCH-05. Rejected.
- Redis Streams. Lighter than RabbitMQ and Redis may appear for bonus caching, but consumer groups,
  pending-entry reclaim, and dead-letter semantics would have to be rebuilt by hand, and the
  resulting ack logic is exactly the part of ING-10 that is easy to get wrong.
- Kafka. Strong ordering and replay, but partition management, broker sizing and operating two
  people's cluster is disproportionate for a document queue with no ordering requirement. Also
  heavy on a single small host (ADR-0011). Rejected.
- AWS SQS. Durable and managed, but requires cloud credentials in the local path, adds egress and a
  second environment for development, and conflicts with the Compose-only deployment story.
- Database-backed job table with a poller. No new container, but polling latency, locking and manual
  visibility-timeout logic reimplement a broker badly.

## Consequences

Benefits: the query path is insulated from ingestion load; worker count scales independently of the
API; poison messages land in a recorded place instead of looping; the queue depth gives a direct
ingestion metric (MON-08); job status is derived from per-document outcomes rather than from one long
request.

Trade-offs: one more stateful container with its own volume, credentials and health check. Delivery
is at-least-once, so every consumer path must be idempotent forever, not just on the happy path.
Ordering is not guaranteed, so job progress is a count of terminal documents, not a position in a
sequence. Two schema copies (headers and body) must be kept in step.

Risks:
- Redelivery loops on a poison document. Mitigation: per-message retry budget and DLQ, tested by
  `tests/fault_tolerance/test_poison_message.md`.
- Unacked messages after a worker crash. Mitigation: manual ack plus requeue on channel close, and a
  fault test that kills a worker mid-document.
- Queue growth outpaces consumers during a large batch. Mitigation: queue depth panel, bounded
  prefetch, and a documented scale command.
- Broker data loss on host restart. Mitigation: durable queue plus a named volume, and the ingest
  fault tests recreate the batch rather than assuming survival.

## Evidence

Requirements: ING-09, ING-10, ING-07, ARCH-09, SCALE-01, MON-08, LOG-02.
Spec: `docs/spec/requirements.md` (ING-07, ING-09, ING-10, ARCH-09, SCALE-01, MON-08, LOG-02),
`docs/spec/assumptions.md` (A-01, A-04).
