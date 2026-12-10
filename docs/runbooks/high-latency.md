# Runbook: High latency

Alert: `RagHighLatencyP95`, warning, P95 above 1.5 s for 10 minutes.
Requirement: MON-05.

## Confirm

```
curl -s 'http://localhost:9090/api/v1/query?query=histogram_quantile(0.95,sum%20by%20(le)%20(rate(rag_service_request_duration_seconds_bucket[5m])))'
docker compose ps
```

Break latency down by service and stage in the RAG Request Stages dashboard.

## Likely causes, in order

1. A single service waiting on an upstream. Check `rag_stage_duration_seconds` by stage, then
   `docker compose logs --tail=100 <service>`.
2. Embedding model cold start or CPU saturation. Check container CPU in RAG Container Resources.
3. Qdrant slow search or upsert. Check the Qdrant dashboard and `GET /collections/chunks`.
4. Load above the measured ceiling. Throughput saturates near 40 requests per second per replica on the
   development host; see `loadtests/results/summary.csv`.

## Mitigate

- Scale the slow stateless service with the loadtest override: `docker compose -f docker-compose.yml
  -f docker-compose.loadtest.yml up -d --scale retrieval=2`, then `docker compose restart nginx`.
- If the queue is deep and ingestion is the cause, pause ingestion; it is offline work.
- If Qdrant is the cause, check disk and segment count before touching the collection.

## Record

Capture the Prometheus query output, the run id, and which change moved the P95. Add the run to
`loadtests/results/summary.csv` if it is a load experiment.
