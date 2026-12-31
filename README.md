# bankrag-ops

Scalable RAG system with RAGOps for banking and fintech policy Q&A: SBP circulars, bank terms and
conditions, schedules of charges, wallet and fintech terms. Two pipelines share one Qdrant store:
an offline ingestion pipeline fed by RabbitMQ, and an online query pipeline with citations,
abstention and NeMo Guardrails.

Status: working slice on the real corpus, mock LLM by default. Ingestion, retrieval, generation with
citations and abstention, evaluation runner, metrics, logs, dashboards and a 3-node Qdrant profile all
run. Answer quality is unmeasured because no provider key was supplied; see
`docs/report/technical-report.md` section 8. Milestones and tasks: `docs/plan/milestones.md`.

## Quickstart, first run

```bash
cp .env.example .env                  # set GATEWAY_API_KEY and GRAFANA_ADMIN_PASSWORD
python -m pip install -r requirements-dev.txt   # httpx and pytest for the scripts
docker compose up --build -d
docker compose ps                     # wait until every service is healthy

python scripts/download_dataset.py    # fetch the six documents, verify SHA-256
python scripts/ingest_manifest.py --api-key "$GATEWAY_API_KEY"
python scripts/smoke_check.py --api-key "$GATEWAY_API_KEY"
```

The corpus is not committed. The manifest with URLs and hashes is: `data/manifest.csv`.
After ingestion, Qdrant holds about 398 chunks from the five legible documents and the smoke check
ends with `10 checks, 0 failed`. The sixth manifest document, an SBP guideline copy, has a broken
text layer and is rejected with a logged reason rather than indexed as glyph noise (see
`data/raw/SOURCES.md`).

Grafana runs on http://localhost:3000 (admin user from `.env`). Qdrant is bound to 127.0.0.1:6333,
RabbitMQ management to 127.0.0.1:15672, nginx on port 80, and each service is published on
127.0.0.1:8080 to 8090 for local use. Only nginx and Grafana are reachable on all interfaces.

## Change-driven RAGOps

`scripts/ragops_pipeline.py` compares `data/manifest.csv` hashes with `.ragops/state.json`, then
runs only pending stages:

```bash
python scripts/ragops_pipeline.py --plan
python scripts/ragops_pipeline.py --steps ingest,evaluate --api-key "$GATEWAY_API_KEY"
python scripts/ragops_pipeline.py --steps deploy --force \
  --deploy-command "docker compose up -d --build && python scripts/smoke_check.py --api-key $GATEWAY_API_KEY"
```

Stages are `ingest`, `evaluate`, and `deploy`. Evaluation gates deployment on citation hit and
abstention thresholds. Failed stages resume on the next run. `make ragops-plan` and
`make ragops-run` wrap the common commands. GitHub workflows `ragops.yml` and `deploy.yml` cover
scheduled, path-triggered, and manual production runs. See `docs/adr/ADR-0026-change-driven-ragops-pipeline.md`.

## Query example

```bash
curl -s -X POST http://localhost:8080/v1/query \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $GATEWAY_API_KEY" \
  -d '{"question":"What is the charge for a duplicate account statement?"}'
```

The response carries `answer`, `citations` with doc_id, title, page and section, `abstained`,
`guardrails`, `timings` and `tokens`.

## Switching to a real provider

The default `docker compose` profile points the generation service at the mock LLM
(`LLM_BASE_URL=http://mockllm:8090`). To use Groq or Gemini:

1. Fill `GROQ_API_KEY` and `GROQ_MODEL`, or `GEMINI_API_KEY` and `GEMINI_MODEL`, in `.env`.
2. Start the real profile: `docker compose -f docker-compose.yml -f docker-compose.real.yml up -d generation gateway`.
3. Verify: `curl -s http://localhost:8084/v1/providers` reports the configured provider as healthy.

The provider chain, timeouts, retries and circuit breaker are in
`docs/adr/ADR-0005-llm-provider-failover.md`.


Local unit tests, with pip or with uv:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest tests/unit -q

uv run --with pytest --with fastapi --with httpx --with prometheus-client --with pyyaml pytest tests/unit -q
```

## Evidence by graded dimension

| Dimension | File |
|---|---|
| Reliability, 7 fault scenarios | `tests/fault_tolerance/results/` (FT-01 to FT-07, README status table) |
| Scalability | `loadtests/results/summary.csv`, `docs/report/technical-report.md` section 4 |
| Observability | `docs/spec/observability.md`, Grafana at localhost:3000, `checks.md` MON rows |
| Quality | `services/evaluation/results/`, `docs/plan/experiments.md` section 7 |
| Reproducibility | `scripts/download_dataset.py`, `scripts/ingest_manifest.py`, `scripts/smoke_check.py`, `checks.md` |

## Layout

```
services/{gateway,ingestion,embedding,retrieval,generation,evaluation}
common/                     shared settings, logging, request id (M0)
infra/{nginx,qdrant,prometheus,grafana,loki,promtail}
loadtests/{k6,mock_llm,results}
tests/{unit,integration,contract,fault_tolerance}
data/{raw,eval}
scripts/
docs/spec/                  requirements, architecture, contracts, observability, test plan
docs/adr/                   decisions ADR-0001 to ADR-0016
docs/plan/                  milestones, 54 task files, experiment grid
```

## Documentation

| Document | Content |
|---|---|
| `docs/spec/requirements.md` | 128 requirements with verification method, evidence path, owner |
| `docs/spec/architecture.md` | components, flows, scaling model, failure modes, trust boundaries |
| `docs/spec/contracts/` | OpenAPI for 6 services, JSON Schemas, RabbitMQ message schemas |
| `docs/spec/observability.md` | metric catalogue, log fields, alerts, dashboard panels |
| `docs/spec/test-plan.md` | unit and integration scope, 7 fault scenarios, load matrix, eval set spec |
| `docs/spec/rag-best-practices.md` | production RAG practices, adopted, deferred or rejected |
| `docs/plan/milestones.md` | M0 to M6, owners, critical path, risks |

## Branches

`main` = production, `staging` = release candidate, `develop` = integration (default). Work happens
on short-lived `feat/`, `fix/`, `chore/`, `docs/` branches off `develop`. See `CONTRIBUTING.md`.

## Conventions

No emoji, icons as inline SVG, no em dashes, ASCII punctuation in code, no invented numbers.
See `docs/spec/conventions.md`.
