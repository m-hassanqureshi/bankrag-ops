# bankrag-ops

Scalable RAG system with RAGOps for banking and fintech policy Q&A: SBP circulars, bank terms and
conditions, schedules of charges, wallet and fintech terms. Two pipelines share one Qdrant store:
an offline ingestion pipeline fed by RabbitMQ, and an online query pipeline with citations,
abstention and NeMo Guardrails.

Status: Phase 5 skeleton. Services answer `/health` and `/metrics`; no retrieval or generation logic
yet. Milestones and tasks: `docs/plan/milestones.md`.

## Quickstart

```bash
cp .env.example .env      # fill secrets, leave placeholders otherwise
docker compose up --build -d
docker compose ps
curl -s localhost:8080/health
```

Grafana runs on http://localhost:3000 (admin user from `.env`). Qdrant is bound to 127.0.0.1:6333,
RabbitMQ management to 127.0.0.1:15672. Only the gateway enters through nginx and Grafana is exposed
publicly; everything else stays on the internal network.

Local unit tests:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest tests/unit -q
```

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
