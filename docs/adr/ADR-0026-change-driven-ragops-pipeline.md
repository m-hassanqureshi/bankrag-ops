# ADR-0026: Change-Driven RAGOps Pipeline

- Status: Accepted
- Date: 2026-12-31

## Context

The ingestion and query pipelines existed as separate services, but promotion was manual:
operators ran download, manifest ingestion, evaluation, and deployment commands by hand. There was
no manifest change detection, no saved stage state, no evaluation gate before deployment, and no
automated trigger for changed corpus files or service code. The repository also lacked a document
delete path needed to prune documents removed from the manifest.

## Decision

1. Add `scripts/ragops_pipeline.py` as the orchestration entry point. It compares the SHA-256 of
   each manifest row with `.ragops/state.json`, computes a manifest fingerprint, and records
   separate fingerprints for the ingest, evaluate, and deploy stages.
2. Supported stages are `ingest`, `evaluate`, and `deploy`. Selection is flexible through
   `--steps ingest,evaluate` or similar, `--force` overrides current state, and `--plan` prints
   changes and pending stages without network calls.
3. The ingest stage submits only added or updated manifest rows through the gateway, polls each
   ingestion job, and deletes removed document IDs. State advances after a stage succeeds. A failed
   stage stops later stages, and the next run resumes at the first pending stage.
4. The evaluate stage starts an evaluation run through the evaluation API, waits for the summary,
   and applies configurable citation-hit and abstention thresholds. Deployment is refused unless
   the current manifest fingerprint has a successful evaluation.
5. The deploy stage runs an optional operator-supplied command. When no command is configured, the
   stage is reported as skipped and the deployed fingerprint does not advance. This keeps local and
   test runs safe without pretending a deployment happened.
6. Add `DELETE /v1/documents/{doc_id}` to ingestion and `DELETE /v1/ingest/documents/{doc_id}` to
   the gateway. Deletion removes the document points in Qdrant and clears hash dedupe entries so a
   later re-ingest with the same hash is not skipped.
7. Add `.github/workflows/ragops.yml` for path changes, a daily schedule, and manual dispatch. It
   runs pipeline unit tests and a plan job on every trigger, and a live job only when pipeline
   secrets exist. Add `.github/workflows/deploy.yml` as a manual production workflow over SSH that
   runs the same pipeline on the EC2 host.
8. Expose `make ragops-plan` and `make ragops-run` for local use.

## Alternatives

- A separate workflow engine such as Airflow or Argo: stronger DAG scheduling, but adds a service
  and operational burden that does not fit the one-host CPU deployment.
- A shell script only: fewer lines, but no unit-testable state, plan, gates, or resume behaviour.
- Always reindex every document on every trigger: simpler, but wastes ingestion and embedding work
  and hides change attribution.
- Automatic production deployment from every branch: convenient, but bypasses the evaluation gate
  and the production environment approval. The manual production workflow keeps that boundary.

## Consequences

Benefits: changed corpus rows are indexed automatically, removed rows can be pruned, failed stages
resume without repeating completed work, and deployment is gated on measured evaluation results.
Trade-offs: `.ragops/state.json` is local operational state and must persist between runs on the
host or be restored from cache in CI. The deploy command is trusted operator configuration and runs
through the local shell. Risks: manifest changes that do not alter a file hash but alter metadata
only are detected only if the manifest fingerprint changes; the current fingerprint uses doc IDs
and SHA-256 values. The live workflow and EC2 deployment workflow require secrets that are not in
the repository and have not been executed in this change.

## Evidence

- `scripts/ragops_pipeline.py`
- `services/ingestion/app/api.py`, `services/ingestion/app/jobs.py`
- `services/gateway/app/main.py`
- `tests/unit/test_ragops_pipeline.py`, `tests/unit/test_ingestion_delete.py`
- `.github/workflows/ragops.yml`, `.github/workflows/deploy.yml`
- `Makefile`: `ragops-plan`, `ragops-run`
- Local unit suite: 175 passed after the change.
- Plan probe: `python scripts/ragops_pipeline.py --plan` reported 7 added documents and pending
  `ingest`, `evaluate`, `deploy` against an empty state file.
