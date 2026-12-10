# Progress

## Current state, 2026-12-10 16:35 local

Tagged release `v0.9.0` on `main`. Working end to end slice on the real corpus with the mock LLM,
green CI, measured load and fault evidence. Traceability now records 32 verified, 40 implemented and
56 still spec-only requirements.

## Released in v0.9.0

| Item | Evidence |
|---|---|
| 13 containers healthy | `docker compose ps`, `checks.md` |
| 6 real documents, 623 chunks | `data/manifest.csv`, `scripts/ingest_manifest.py` |
| Query with citations | `docs/report/technical-report.md` section 3 |
| Abstention, no-context path | `tests/fault_tolerance/results/FT-07.md` |
| Provider failure, typed | `FT-03.md` |
| Duplicate prevention | `FT-05.md` |
| Embedding replica failure | `FT-01.md` |
| Qdrant 3-node cluster and node failure | `FT-02.md`, `infra/qdrant/` |
| Load curve 1 to 100 users | `loadtests/results/summary.csv` |
| Replica sweep 1, 2, 4 | `summary.csv`, report section 4 |
| Rate limit with 429 and Retry-After | `tests/unit/test_gateway_rate_limit.py` |
| Evaluation runner with per-category scores | `services/evaluation/results/` |
| Chunk and overlap and top-k experiments | `docs/plan/experiments.md` section 7 |
| Dashboards, cAdvisor, project scoped Loki | `docs/evidence/dashboards.md` |
| Fresh clone bring-up | `docs/evidence/fresh-clone.md` |
| Live runbook | `infra/live/README.md`, not executed |
| CI green | run 48533513258 |

## Open items

| Item | Owner | State |
|---|---|---|
| 50 question eval set | Aaliyan | drafted and validated, human sign-off pending |
| Ragas metrics with a judge provider | Aaliyan | blocked, needs a key |
| Real provider end to end | Hassan | blocked, no key |
| Overlap and chunk experiment at full scale | Hassan | smoke only, n=4 |
| TLS, Vercel, AWS demo | Hassan | runbook only, no credentials |
| NeMo Guardrails runtime | Hassan | deterministic rail in use |

## Next action

1. Land the 50 question set, run `scripts/run_eval.py --questions questions.jsonl`, record the summary.
2. Supply one provider key, rerun the smoke eval against a real model, then Ragas with a separate judge.
3. Execute the live runbook on the EC2 instance, export dashboards before the free plan ends.
