# Progress

## Current state, 2026-12-10 15:00 local

Working end to end slice on the real corpus, mock LLM, single replica. Specification set complete to
Gate 4. Phase 5 skeleton done. M1 and M2 substantially implemented, M3 partly (metrics, logs,
overview dashboard), M4 smoke only, M5 partial (one load run, four fault reports), M6 partial
(report written).

## Verified tonight

| Item | Result |
|---|---|
| 13 containers healthy | yes |
| 6 real documents ingested | 623 chunks |
| Query with citations | 5 citations, page and section |
| Abstention no-context | `NO_CONTEXT`, empty citations |
| Provider failure | typed `PROVIDER_UNAVAILABLE`, HTTP 502 |
| Duplicate document | skipped, count unchanged |
| Load, 10 users, 60 s | 34.58 rps, P95 438 ms, 0.048 percent 5xx |
| Evaluation smoke, 6 questions | citation hit 1.00, abstention 1 of 2 |
| Unit tests | 121 passed, 1 known failure |

## Not done, explicitly

- Real provider run (owner chose mock only tonight), so answer quality is unmeasured.
- Ragas metrics, 50 question verified eval set.
- Replica sweeps 1, 2, 4 and 25, 50, 100 user runs.
- Qdrant cluster profile and FT-01, FT-02.
- NeMo Guardrails runtime, deterministic rail used instead.
- Vercel deployment.

## Next action

1. Aaliyan: author `data/eval/questions.jsonl` to the quotas and run the evaluation runner.
2. Hassan: remove published ports in the `loadtest` profile, run the replica sweep, capture cAdvisor.
3. Both: fix the input rail false positive and the ingestion chunk counter, then tag `v0.6.0`.

Deadline note: the full assignment cannot be honestly completed before midnight. This slice plus the
defect list is the deliverable. Everything claimed here was measured; everything not measured is
listed above rather than estimated.
