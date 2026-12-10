# Progress

## Current state, 2026-12-10 17:30 local

Release candidate `v1.0.0-rc.1` on `main`, CI green. Working end to end slice on the real corpus with
the mock LLM. 50 question evaluation baseline recorded. Traceability: 52 verified, 20 implemented, 56 spec-only.

## Verified tonight

| Item | Evidence |
|---|---|
| 15 containers healthy, including cAdvisor | `docker compose ps`, `checks.md` |
| 5 legible documents, 398 chunks | `data/manifest.csv`, `data/raw/SOURCES.md` |
| Unreadable SBP copy rejected with a reason | SBP ratio 0.086, job failed UNPARSEABLE_DOCUMENT |
| Query with citations | report section 3 |
| Abstention, no-context path | FT-07 |
| Provider failure typed | FT-03 |
| Duplicate prevention | FT-05 |
| Embedding replica failure | FT-01 |
| Qdrant 3-node cluster and node failure | FT-02, `infra/qdrant/` |
| Load 1 to 100 users | `loadtests/results/summary.csv` |
| Replica sweep 2 and 4 | same, report section 4 |
| 50 question evaluation baseline | `docs/evidence/eval-baseline.md` |
| Top-k 3, 5, 10 experiment | `docs/plan/experiments.md` section 7 |
| Chunk and overlap experiments | same |
| Entity grounding experiment, kept off | section 9 |
| Rate limit with 429 and Retry-After | `tests/unit/test_gateway_rate_limit.py` |
| Calibrated alerts | `infra/prometheus/rules/rag-alerts.yml`, rules health ok |
| Six dashboards, cAdvisor, scoped Loki | `docs/evidence/dashboards.md` |
| Fresh clone bring-up | `docs/evidence/fresh-clone.md` |
| Live runbook | `infra/live/README.md`, not executed |
| CI green on develop, staging, main | runs 48541646130, 48540803214 |

## Open items

| Item | Owner | State |
|---|---|---|
| Human sign-off of 50 reference answers | Aaliyan | pending |
| Ragas metrics with a judge key | Aaliyan | blocked, no key |
| Real provider end to end | Hassan | blocked, no key |
| Queue backlog alert | Aaliyan | needs a backlog measurement |
| TLS, Vercel and AWS demo | Hassan | runbook only, no credentials |
| NeMo Guardrails runtime | Hassan | deterministic rail in use |

## Next action

1. Aaliyan verifies the 50 answers and runs Ragas once a judge key exists.
2. Hassan executes the live runbook if cloud credentials appear, then exports dashboards.
3. Final tag once the above are either done or explicitly waived.
