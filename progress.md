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

## 2026-12-31 refinement

Task: fix fee comparison abstentions and chunking/indexing/retrieval quality.

Completed:
- Parser v4 uses pdfplumber layout extraction with column pipes, records image-only pages,
  and logs a warning. Parser version `ingest-parser-v4`.
- Chunker v2 fixes table-row headings, merges consecutive headings, drops heading-only and
  duplicate chunks, splits only oversized tables by rows, default chunk 384, overlap 0.15,
  minimum 60. Chunker version `ingest-chunker-v2`.
- Ingestion embeds title plus section context; corpus adds UBL Schedule of Charges (Jul-Dec
  2026) and JS Bank hosted SBP Guidelines text copy.
- Gateway top-k 10, comparison fan-out per bank, prompt-v2 comparison and missing-bank rules.
- ADRs: ADR-0020, ADR-0021. Evidence: `docs/evidence/eval-v2-refinement.md`.

Verification:
- Unit tests 148 passed.
- Live local stack: 7 of 7 documents ingested, 0 ingestion errors.
- Frozen 50-question mock eval: latest citation hit 0.750 (earlier layout-only run 0.875,
  baseline 0.800), latency 110.5 ms. Follow-up needed on the pdfplumber build.
- OCR fallback added in parser v5. UBL image pages are Urdu; English OCR is rejected and
  those pages stay empty. OCR recovered broken-font English on pages 1, 2, 4, 5.
- Real Groq probes: POS comparison and HBL/UBL/SBP fee structure return answers with
  citations; previously both abstained.

Open issues:
- UBL Deposit Terms pages 8-11 and 13-14 remain image-only and unindexed.
- Full 50-question abstention accuracy with the real provider is not yet measured.
- Changes are local only; live AWS and Vercel deployment needs a reindex and image rollout.

## 2026-12-31 retrieval infrastructure

Completed:
- Modular retrieval strategies in `services/retrieval/app/strategies.py`: dense, lexical BM25,
  hybrid dense plus BM25 with RRF fusion, and deterministic lexical reranking.
- Retrieval API selects strategy and rerank per request or from environment defaults.
- Gateway query planner in `services/gateway/app/planner.py` emits immutable per-bank retrieval
  tasks and carries strategy and rerank settings.
- Compose defaults: `RETRIEVAL_STRATEGY=hybrid`, `RETRIEVAL_RERANK_ENABLED=true`,
  `RETRIEVAL_HYBRID_CANDIDATES=30`.
- ADR-0023 records the module decision and rollback path.

Verification:
- Unit tests: 157 passed.
- Integration retrieval tests against live Qdrant: 13 passed.
- Live local retrieval probe: dense, lexical and hybrid all returned HTTP 200 for
  "HBL POS transaction fee"; hybrid scanned 720 payloads plus 30 dense candidates and returned
  5 chunks.
- Gateway config reports `retrieval_strategy=hybrid`, `retrieval_rerank=true`.
- Frozen 50-question mock evaluation:
  - dense: citation hit 0.775, abstention accuracy 0.500, wall latency 109.1 ms.
  - hybrid without rerank: citation hit 0.875, abstention accuracy 0.500, wall latency 173.0 ms.
  - hybrid plus lexical rerank: citation hit 0.925, abstention accuracy 0.500, wall latency
    169.7 ms.
  - Evidence: `docs/evidence/eval-retrieval-strategies.md`, `docs/evidence/eval-dense-run.json`,
    `docs/evidence/eval-hybrid-run.json`, `docs/evidence/eval-hybrid-no-rerank-run.json`.
- Lexical payload scroll cache added with `RETRIEVAL_LEXICAL_CACHE_TTL_S` default 30 s.
- Optional cross-encoder reranker backend added behind `RETRIEVAL_RERANKER_BACKEND=cross_encoder`
  with lexical fallback; default remains lexical.

Completed follow-up:
- Bounded parent context expansion added (`RETRIEVAL_EXPAND_CONTEXT`, default false). Live
  retrieval probe returned top-k 3 plus one parent with `expanded_chunks=1`.
- Frozen 50-question eval with expansion: citation hit 0.925, wall latency 183.7 ms, equal
  citation to hybrid without expansion at 169.7 ms. Default remains off. Evidence:
  `docs/evidence/eval-expand-context-run.json`.
- Urdu OCR support added: `tesseract-ocr-urd` in ingestion image, OCR language default
  `eng+urd`, Urdu script quality gate, and Arabic-script readable ratio. Unit tests cover the
  Urdu gate.
- ADR-0024 records context expansion, Urdu OCR, and the deferred multilingual embedding switch.

Deployment decision:
- ADR-0025 records the EC2 hardware scope. Keep hybrid dense plus BM25 with lexical reranking;
  keep parent expansion off; do not deploy the cross-encoder on the 2 vCPU, 8 GiB CPU-only host;
  do not adopt ColPali; keep `bge-small-en-v1.5` until a multilingual switch is measured on EC2.

Open issues:
- Multilingual embedding model switch and full reindex were not run; Urdu pages remain
  unindexed in the current collection.
- Cross-encoder and ColPali are deliberately out of scope for the current EC2 host per ADR-0025.

## 2026-12-31 change-driven RAGOps

Completed:
- Added `scripts/ragops_pipeline.py`: manifest SHA-256 change detection, manifest fingerprint,
  per-stage state in `.ragops/state.json`, flexible `--steps`, `--force`, and `--plan`, ordered
  `ingest`, `evaluate`, and `deploy` stages, evaluation gate, resumable failures, and optional
  deploy command hook.
- Added gateway and ingestion document deletion with hash dedupe cleanup for manifest removals.
- Added `.github/workflows/ragops.yml` for path changes, daily schedule, and manual dispatch, and
  `.github/workflows/deploy.yml` for a manual production deployment over SSH.
- Added `make ragops-plan` and `make ragops-run`, plus ADR-0026 and deployment and architecture
  notes.

Verification:
- Unit suite: 175 passed, 1 warning.
- Plan probe: `python scripts/ragops_pipeline.py --plan` reported 7 added documents and pending
  `ingest`, `evaluate`, `deploy` with an empty state file.
- New tests cover change detection, fingerprints, pending-stage selection, stage ordering,
  evaluation gate blocking deploy, resume after failure, skipped deploy, shell command handling,
  job-store hash cleanup, and ingestion delete route.

Open issues:
- GitHub workflows were not executed. `ragops.yml` live job needs `RAGOPS_GATEWAY_URL`,
  `GATEWAY_API_KEY`, and `RAGOPS_EVAL_URL` secrets; `deploy.yml` needs `EC2_HOST`, `EC2_USER`,
  and `EC2_SSH_KEY`.
- Manifest fingerprint covers doc_id and sha256; metadata-only manifest edits do not trigger
  ingestion unless the fingerprint changes.
