# Runbook: LLM failover and open circuit

Alert: `RagLlmCircuitOpen`, warning, a provider circuit is open.
Requirement: REL-03, QRY-05, MON-07.

## Confirm

```
curl -s http://localhost:8084/v1/providers
curl -s http://localhost:9090/api/v1/query?query=rag_generation_circuit_state
docker compose logs --tail=100 generation
```

`/v1/providers` reports each provider with `healthy` and `circuit_state`.

## Expected behaviour

1. A provider error is retried with bounded backoff, then the next provider in `LLM_PROVIDER_ORDER`
   is tried.
2. After the configured failure threshold the provider circuit opens for the cooldown.
3. If every provider fails the response is 502 with `PROVIDER_UNAVAILABLE`, `retryable: true`, and a
   request id. No answer text is fabricated.
4. A single provider being open is visible in the response as `fallback_used: true`.

## Triage

| Symptom | Check |
|---|---|
| 429 from a provider | rate limit or quota, read `Retry-After`; the chain honours it |
| 401 or 403 | key rotated or scope wrong; fix configuration, do not retry |
| 5xx from a provider | provider incident, wait for cooldown and let failover work |
| Circuit open longer than cooldown | check that health probes are not counting failures twice |

## Mitigate

- Rotate the key in the environment file and restart only the generation service.
- Reorder providers via `LLM_PROVIDER_ORDER` if the primary is degraded for a long period.
- Do not disable the breaker under load; it protects the quota.

## Record

Provider, status code, retry count, circuit state over the window, and whether a fallback answered.
The mock equivalent is fault test FT-03.
