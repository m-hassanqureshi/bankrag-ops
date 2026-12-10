# Tonight Execution Plan

Deadline: working demo before 00:00 on 2026-12-11. Start 13:00. Budget 11 hours. Two people, two
machines, mock LLM only for the demo (owner decision 2026-12-10), real corpus fetched and hashed.

## Reality statement

A full 54 task implementation plus real-provider experiments cannot be completed honestly in this
window. This plan prioritises in order: a working end-to-end demo, then evidence for the four graded
dimensions, then the report. Anything unfinished is reported as unfinished. No number is invented.

## Timeboxes

| Window | Goal | Owner | Exit check |
|---|---|---|---|
| 13:00 to 14:00 | Skeleton healthy, ingestion and online code landed and integrated | both agents | `docker compose ps` all healthy, one PDF indexed, one query answered from mock LLM |
| 14:00 to 15:30 | Citations, abstention, guardrail rails wired, metrics visible in Grafana | Hassan | query with citations, unanswerable query abstains, dashboard series live |
| 15:30 to 17:00 | Corpus ingested into Qdrant, 50 question eval set authored and verified | Aaliyan | `python scripts/check_eval_set.py` passes, vector count matches chunks |
| 17:00 to 19:00 | Evaluation run on mock judge substitute, baseline metrics recorded | Aaliyan | `services/evaluation/results/eval_baseline.json` exists with per-question rows |
| 19:00 to 20:30 | Load smoke and matrix at 1, 10, 25 users on mock LLM, scaling delta | Hassan | `loadtests/results/summary.csv` populated, no unhandled 5xx |
| 20:30 to 21:30 | Fault tests: embedding down, invalid doc, duplicate, no context | Hassan | four FT reports in `tests/fault_tolerance/results/` |
| 21:30 to 22:30 | Report, README, dashboard export, evidence index | Aaliyan | report has one section per graded dimension, every claim linked |
| 22:30 to 23:30 | Clean checkout demo rehearsal and fixes | both | timed run from clone to answer, gaps fixed or documented |
| 23:30 to 00:00 | Release tag, checks.md, progress.md, submission | Hassan | `v1.0.0` tag pushed, PRs merged to develop then staging then main |

## Non-negotiables

1. Mock results labelled mock everywhere. No mixed tables.
2. Thresholds stay `TBD by measurement` until measured tonight, then filled from the run that set them.
3. A failed demo check is written down, not deleted.
4. Every commit compiles and the acceptance command in its task file runs.

## Cut list, in order, if time runs short

1. Experiment grid beyond the baseline config.
2. Qdrant cluster profile demonstration (single node with sharding only).
3. Frontend deployment to Vercel (local Next build is enough for the demo).
4. Report depth, never accuracy.

## Parallel split

| Hassan (this machine) | Aaliyan (his machine) |
|---|---|
| Ingestion pipeline, retrieval, generation, guardrails, fault tests, load runs | Corpus ingestion verification, 50 question eval set, evaluation pipeline, dashboards, report, demo rehearsal script |

Branch protocol: both branch from `develop`, push `feat/<task>-<slug>`, PR into `develop`, the other
person reviews by requirement ID. No direct pushes to `develop` after the first integration.
