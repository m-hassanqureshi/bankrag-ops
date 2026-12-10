# LLM Provider Limits

Status: **UNVERIFIED**. Every figure in this file is empty until the owner supplies it from the
provider console or official documentation, with a retrieval date. Values recalled from memory,
blog posts, or third party summaries are not acceptable.

## Why this file exists

Rate limits are per organisation (Groq) and per project (Google Gemini), not per API key or per
replica. Adding generation replicas therefore does not add LLM throughput. LOAD-06 and LOAD-08
depend on these numbers, and EVAL-08 caps run sizes by the verified free-tier quota.

## Groq (primary)

| Field | Value | Source | Retrieved | Verified by |
|---|---|---|---|---|
| Organisation ID | UNVERIFIED | | | |
| Requests per minute | UNVERIFIED | | | |
| Requests per day | UNVERIFIED | | | |
| Tokens per minute | UNVERIFIED | | | |
| Tokens per day | UNVERIFIED | | | |
| Context window per model | UNVERIFIED | | | |
| Models available on free tier | UNVERIFIED | | | |
| 429 behaviour and `Retry-After` semantics | UNVERIFIED | | | |

## Google Gemini (fallback)

| Field | Value | Source | Retrieved | Verified by |
|---|---|---|---|---|
| Project ID | UNVERIFIED | | | |
| Requests per minute | UNVERIFIED | | | |
| Requests per day | UNVERIFIED | | | |
| Tokens per minute | UNVERIFIED | | | |
| Tokens per day | UNVERIFIED | | | |
| Context window per model | UNVERIFIED | | | |
| Models available on free tier | UNVERIFIED | | | |
| 429 behaviour and `Retry-After` semantics | UNVERIFIED | | | |

## Judge provider (evaluation)

| Field | Value | Source | Retrieved | Verified by |
|---|---|---|---|---|
| Provider and model | UNVERIFIED, must differ from generation (EVAL-07) | | | |
| Quota available for judge calls | UNVERIFIED | | | |
| Budget per full evaluation run | UNVERIFIED, formula is questions x metrics x configurations | | | |

## How these numbers are used

| Requirement | Use |
|---|---|
| LOAD-06 | Documented limits per provider, used to explain 429s observed in load runs |
| LOAD-08 | Real-LLM runs restricted to 1 and 10 users with bounded request counts |
| EVAL-08 | Run size capped to the verified judge quota, runs resumable across days |
| MON-10 | Cost is tokens times per-model price from config, labelled `estimated` |
| ADR-0005 | Timeout, retry and backoff values calibrated to the measured limits |

## Recording rule for load and evaluation runs

Every run file records: provider, model, organisation or project scope, whether the mock endpoint
was used, observed 429 count, observed `Retry-After` values, and the host specification.

## TODO

- Owner: fill both provider tables from the consoles, add retrieval dates.
- Owner: confirm whether the judge uses a separate provider account, which changes the quota pool.
- Then: replace `UNVERIFIED` with values and change the status line to VERIFIED with a date.
