# Runbook: High error rate

Alert: `RagHighErrorRate`, critical, 5xx share above 2 percent for 5 minutes.
Requirement: MON-05.

## Confirm

```
curl -s 'http://localhost:9090/api/v1/query?query=sum(rate(rag_service_requests_total{status="5xx"}[5m]))/clamp_min(sum(rate(rag_service_requests_total[5m])),0.001)'
docker compose ps
docker compose logs --tail=200 gateway generation retrieval ingestion
```

## Classify

| Error code | Meaning | First check |
|---|---|---|
| PROVIDER_UNAVAILABLE | whole LLM chain failed | provider status page, circuit state in RAG Generation dashboard |
| RETRIEVAL_UNAVAILABLE | retrieval unreachable | `curl localhost:8083/health` |
| GENERATION_UNAVAILABLE | generation unreachable | `curl localhost:8084/health` |
| EMBEDDING_UNAVAILABLE | embedding unreachable or model not loaded | `curl localhost:8082/health` |
| UPSTREAM_FAILED | a downstream returned 4xx or 5xx | read the embedded message and the request id |
| RATE_LIMITED | client exceeded the token bucket | expected under abuse, check burst configuration |
| VALIDATION_FAILED | bad request | client bug, not an outage |

## Mitigate

- Provider down: the chain already falls back; if both are down the service returns 502 with a request
  id and no answer. Do not retry from the gateway in a loop.
- Service down: restart it with `docker compose up -d <service>`; if it crash loops, read the first
  traceback rather than the last.
- If a bad deploy is suspected, roll back to the previous tag per `infra/live/README.md` section 8.

## Record

Save the failing request id, the error code distribution and the time window. Fault tests FT-03 and
FT-07 are the templates for the write-up.
