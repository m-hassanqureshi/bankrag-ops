# Queue backlog measurement

Date: 2026-12-10. Host: the live EC2 demo instance, one ingestion worker.

## Method

1. Restart ingestion with `INGESTION_INLINE_WORKER=false` and `QDRANT_COLLECTION=chunks_queue_test`
   using `infra/experiments/queue-no-worker.yml`.
2. Purge `ingest.documents`, then submit all six manifest rows through the gateway.
3. Read live depth with `rabbitmqctl list_queues`, not the management API, which lags.
4. Start `python -m app.worker` inside the ingestion container so it shares `/tmp/jobs.json`.
5. Wait for ready depth to reach zero, then delete the test collection and restore normal ingestion.

## Result

| Fact | Value |
|---|---|
| Documents submitted | 6 |
| Accepted | 6 |
| Ready depth after submit | 6 |
| Consumers before worker start | 0 |
| Drain time | 83.8 s |
| Test collection points after drain | 2 |
| Threshold chosen | 10 ready messages, 5 minutes |

A complete corpus replay is six documents and drained in 83.8 s. Ten ready messages for five
minutes is therefore above any normal full import, and a sustained depth means producers are
outpacing the worker. The alert is `RagQueueBacklog` in `infra/prometheus/rules/rag-alerts.yml`.

## Caveats

Only two chunks landed in the test collection before it was checked three seconds after drain.
The queue did empty, so the messages were consumed, but per-document success was not asserted in
this run. The threshold is based on queue depth and drain time, not on chunk counts.
