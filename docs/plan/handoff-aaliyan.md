# Handoff: Aaliyan

Read `docs/plan/tonight.md` first. This file is only your work package and the commands.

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
