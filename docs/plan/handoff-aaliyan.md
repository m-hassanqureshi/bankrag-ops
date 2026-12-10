# Handoff: Aaliyan

Read `docs/plan/tonight.md` first. This file is only your work package and the commands.

## State at handoff, 2026-12-10 15:30 local (develop branch)

The stack runs on Hassan's machine and everything below is measured, not planned.

| Thing | State | Artifact |
|---|---|---|
| 13 containers healthy | yes | `docker compose ps` |
| Corpus | 6 real documents, 623 chunks in Qdrant | `data/manifest.csv`, `loadtests/results/summary.csv` |
| Query with citations | working, 5 citations with page and section | `docs/report/technical-report.md` section 3 |
| Abstention | working for the no-context path | `tests/fault_tolerance/results/FT-07.md` |
| Provider failure | typed error, HTTP 502 | `FT-03.md` |
| Duplicate prevention | working | `FT-05.md` |
| Load | 1, 10, 25, 50, 100 users at one replica | `loadtests/results/summary.csv` |
| Evaluation runner | working, smoke set only, 6 questions | `services/evaluation/results/eval_run-2ac50b9990a4.json` |
| Unit tests | 121 passed, 1 known failure | `checks.md` |

Services are published on 127.0.0.1: 8080 gateway, 8081 ingestion, 8082 embedding, 8083 retrieval,
8084 generation, 8085 evaluation, 8090 mock LLM, 6333 Qdrant, 15672 RabbitMQ UI, 9090 Prometheus,
3000 Grafana. Gateway calls need header `X-API-Key` equal to `GATEWAY_API_KEY` from `.env`.

Do not redo work that is already merged. The evaluation runner, load harness, mock LLM, fault reports
and the report skeleton exist. Extend them; do not replace them.


## Setup on your machine

```bash
git clone https://github.com/m-hassanqureshi/bankrag-ops
cd bankrag-ops
git checkout develop
cp .env.example .env        # fill GATEWAY_API_KEY, Grafana password; leave provider keys empty
docker compose up --build -d
docker compose ps
```

Corpus: `data/manifest.csv` is committed and lists six real public documents with SHA-256.
`python scripts/download_dataset.py` fetches and verifies them; that script is yours, it is task T-004.
Only the manifest and `data/eval/` are tracked. PDFs and other raw files are never committed.

## Your package (do not touch services/ or common/, they are taken)

| Task | Deliverable | Acceptance |
|---|---|---|
| T-031 | `data/eval/questions.jsonl`, 50 banking questions with verified reference answers and citations, quotas 15/10/10/5/5/5 | `python scripts/check_eval_set.py --file data/eval/questions.jsonl` passes |
| T-032, T-034 | Evaluation runner and abstention scoring under `services/evaluation/` only if Hassan has not claimed it; otherwise `scripts/` plus results | `services/evaluation/results/eval_baseline.json` has per-question rows |
| T-025 to T-030 | Grafana dashboards `infra/grafana/dashboards/rag-{stages,resources,qdrant,llm,guardrails,ingestion}.json` and alert rules | dashboards provision without error, panels use catalogue metric names |
| T-037, T-039 | Load runs and `loadtests/results/summary.csv` | metadata header complete per run, mock labelled |
| T-044 | `docs/evidence/capacity-ceiling.md` from measured runs | ceiling and bottleneck named with evidence |
| T-050 | `docs/report/technical-report.md` sections: architecture, experiments, bottlenecks, limitations | every number links to a results file |

## Rules you must follow

1. Metric names come from `docs/spec/observability.md` exactly. No new names without editing that file.
2. Every results file records host spec, profile, replicas, corpus hash, eval set version, mock or real.
3. No emoji, no em dashes, ASCII punctuation, tables over prose.
4. Commit `type(scope): summary`, one logical change per commit, PR into `develop` with requirement IDs
   in the body.
5. If a test fails, write the failure in the PR body. Do not delete the test.

## Conflict-free paths

Yours: `data/eval/`, `infra/grafana/`, `loadtests/results/`, `docs/report/`, `docs/evidence/`,
`scripts/check_eval_set.py`.

Mine: `services/**`, `common/**`, `docker-compose.yml`, `.env.example`, `tests/**`.

If you need a file I own, open the PR with the change and message me instead of pushing it directly.


## Update, 2026-12-10 17:25: the set exists now

The 50 question set is committed at data/eval/questions.jsonl and validates. Your remaining work
changed accordingly:

| Priority | Job | Done when |
|---|---|---|
| 1 | Human verification of the 50 reference answers: read each cited chunk, confirm the answer, change erified_by to your name | all 50 reviewed, any correction committed with the question id |
| 2 | Ragas run with a judge key different from the generation provider | EVAL_JUDGE_PROVIDER and key set, metrics non-null in a run file |
| 3 | Review the five dashboards against docs/evidence/dashboards.md and add the queue backlog alert once a backlog run exists | dashboards render, alert rule loads |
| 4 | Capacity ceiling write-up from loadtests/results/summary.csv | docs/evidence/capacity-ceiling.md names the ceiling and the bottleneck |

Do not rebuild the evaluation runner or the dashboards. They work. Extend, verify, record.
