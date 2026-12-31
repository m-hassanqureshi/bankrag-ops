# ADR-0018: Model-level quota fallback

- Status: Accepted
- Date: 2026-12-10

## Context

ADR-0005 defined an ordered provider chain with one model per provider. On the free tiers, a 429
can mean a per-minute rate limit or a daily token quota. A daily quota does not clear by sleeping,
and the provider's `Retry-After` value is misleading for it, often 60 seconds when the real wait is
hours. With one model per provider, the chain stalls on the exhausted model before it reaches the
next provider. Groq applies daily token limits per model, so another model on the same key can
still answer. The owner asked for automatic model switching on both Groq and Gemini.

## Decision

1. `GROQ_MODELS` and `GEMINI_MODELS` accept comma-separated model lists. `GROQ_MODEL` and
   `GEMINI_MODEL` remain as single-model fallbacks.
2. Each model becomes its own provider instance with a unique key `provider:model`. Circuit
   breakers, health status and failover metrics are keyed by that pair.
3. A 429 whose error body reports a daily or quota limit sets `quota_exhausted` on the provider
   error. The chain moves to the next model immediately, with no sleep and no retry.
4. A 429 without quota markers keeps the ADR-0005 behaviour: honour `Retry-After` up to the cap,
   then retry, then fail over.
5. `provider_chain` in a typed failure still lists provider names, not keys, so the public error
   contract is unchanged.

## Alternatives

| Option | Why not |
|---|---|
| Keep one model and switch manually | Requires a restart and a human during a demo |
| Treat every 429 as a quota and switch | Throws away transient rate limits that a short retry would survive |
| Sleep for `Retry-After` on daily quota | The value is wrong for daily caps and stalls the request |
| Rotate API keys instead of models | More accounts, same per-key limits, and key rotation is harder to audit |

## Consequences

- One request can try several models before failing. Worst-case latency grows with the number of
  configured models.
- Answer quality varies by model. The list order is a quality order chosen by the operator.
- The health payload is longer: one entry per model, with a `key` field.
- The circuit breaker opens per model, so an exhausted model is skipped for the cooldown window
  without blocking the rest.
- Quota detection is a body-text heuristic (`tokens per day`, `TPD`, `quota`, `per day`). A provider
  that changes its wording would fall back to the transient path.

## Evidence

- `services/generation/app/config.py`, `chain.py`, `providers/openai_compat.py`, `main.py`
- `tests/unit/test_provider_failover.py`: quota switch without sleep, transient 429 still sleeps,
  model list expansion
- Live check after deploy: `/v1/providers` lists six models, query answers from the first available
