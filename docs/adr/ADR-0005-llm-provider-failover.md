# ADR-0005: LLM Provider Failover

- Status: Accepted
- Date: 2026-12-10

## Context

QRY-05 requires an explicit timeout, bounded retries and structured errors instead of fabricated
answers. REL-03 requires a failover chain when a provider is unavailable. MON-07 and MON-10 require
token counts per model and an estimated cost, which means the model identity has to be known per
call. LOAD-06 requires quotas to be recorded from provider consoles, and LOAD-08 limits real-LLM
load runs to low user counts because those quotas are shared.

Free tiers are limited per organisation and per project, not per API key and not per replica. Adding
generation replicas therefore does not add LLM capacity (SCALE-05); it only adds concurrency inside
the same allowance. Any design that assumes horizontal scaling buys throughput has to be corrected
here rather than in the load report.

Two providers are available at no cost to the project. Groq is fast and is the primary choice for
interactive latency. Gemini is the fallback, with a different account and a different quota pool.
Both are configured through environment variables and neither is hardcoded.

## Decision

A provider interface inside the generation service only. Nothing outside the generation service
knows a provider name, a model name or a URL.

```text
generate(messages, max_tokens, request_id) -> text | ProviderError
```

Providers are ordered: Groq primary, Gemini fallback. Model names come from `.env`, are never
literal in code, and are recorded per call so token counts and cost map to the model that answered
(MON-07, MON-10).

Per call: one timeout, at most two retries, exponential backoff with jitter, `Retry-After` honoured
on 429. When retries are exhausted on the primary, the same call moves to the fallback provider.
When both fail, the caller receives a structured error with error class, provider chain and the
last provider message, and no answer text (QRY-05, REL-03).

Each provider has its own circuit breaker: closed, open after a configured number of consecutive
failures, open for a configured cooldown, then one half-open probe. While a breaker is open the
provider is skipped, so a known-bad provider costs no timeout budget.

| Setting | Nature |
|---|---|
| per-call timeout | config value, set in .env, calibrated by measuring successful-call latency percentiles |
| max retries | 2, fixed by this ADR |
| backoff base and cap | config values, set in .env |
| breaker failure threshold | config value, set in .env |
| breaker cooldown | config value, set in .env |
| model names | config values, set in .env |

Failure is surfaced, never masked: the gateway returns a structured error, not a partial answer,
and the abstention flag stays false with an error class attached, so a provider outage is never
counted as an abstention or as a correct refusal (QRY-07, EVAL-04).

## Alternatives

- Single provider, no failover. Simplest code, but one outage removes the query pipeline and fails
  REL-03 outright. Rejected.
- `litellm` proxy in front of both providers. Gives unified retries and cost tracking off the shelf,
  but adds another container, another config format and another failure point, and it hides the
  provider chain that the report needs to show. Rejected for core; reasonable later.
- Self-hosted open model. No quota, but no GPU and no headroom on the demo host, and quality on
  banking policy text would need evaluation. Rejected.
- Queued generation with a callback or polling. Decouples slow providers from request latency, but
  changes the API contract from QRY-01 and complicates the frontend. Rejected; note as a scale
  option if latency under load proves unmanageable.
- Retry-only with no second provider. Handles blips, not outages. Rejected as insufficient for
  REL-03.

## Consequences

Benefits: a provider outage degrades latency or returns a clean error instead of a wrong answer;
provider-specific code is confined to one service, so tests can inject a fake provider; quota
accounting is per model because the model is recorded on every call; the breaker prevents a dead
provider from consuming the whole request budget.

Trade-offs: the fallback provider may answer with different quality and a different latency
profile, so results files must record which provider served each call. Two providers mean two sets
of keys, two quotas and two console readings to keep current (LOAD-06). Structured errors push work
to the frontend, which must render them honestly (ADR-0014).

Risks:
- Both free tiers exhausted at once, for example during an evaluation grid. Mitigation: evaluation
  uses a separate judge provider (ADR-0013) and real-LLM load runs stay at 1 and 10 users (LOAD-08).
- A misconfigured model name fails every call on one provider. Mitigation: startup validation that
  issues one cheap probe call per configured provider and logs the result.
- Retries amplify load during a provider incident. Mitigation: breaker plus at most two retries plus
  jitter, and the gateway rate limit as the outer guard (REL-06).
- Silent quality change when a provider updates a model behind a stable name. Mitigation: pin model
  identifiers where the provider supports it and record the resolved model per run.

## Evidence

Requirements: QRY-05, QRY-07, REL-03, MON-07, MON-10, LOAD-06, LOAD-08, SCALE-05.
Spec: `docs/spec/requirements.md` (QRY, REL-03, MON-07, MON-10, LOAD-06, LOAD-08, SCALE-05),
`docs/spec/assumptions.md` (Q-04, A-03, A-09).
