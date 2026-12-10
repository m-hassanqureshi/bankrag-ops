# Milestones and Task Plan

Goal: a deployable banking policy RAG system whose reliability, scalability, observability and
quality are demonstrated by committed measurements, not claims.

Plan rules
- One task is at most half a day. If it is bigger, split it.
- Every task lists requirement IDs and an acceptance command. No task without a requirement.
- Every task ends with a commit and a green check. No single giant commit.
- Owner is the primary author. The other person reviews the PR against the listed requirement IDs.
- Bonus work (BON-xx) is not scheduled here. It starts only after M6.

## 1. Milestone map

| Milestone | Outcome | Exit criterion (demonstrable) | Requirements | Lead |
|---|---|---|---|---|
| M0 | Skeleton, compose, CI | `docker compose up --build -d` reaches all healthy, `/health` and `/metrics` answer on every service, CI runs lint and secret scan | ARCH-03, ARCH-06, ARCH-07, ARCH-08, SCALE-07, SCALE-11, SCALE-12 | Aaliyan |
| M1 | Ingestion into Qdrant | one real PDF flows manifest to Qdrant through RabbitMQ, duplicate is skipped, malformed file lands in DLQ, PII placeholders present in payload, replaced document leaves no stale chunks | ING-01 to ING-13, ARCH-02, ARCH-05, DATA-01, DATA-05, DATA-06 | Hassan |
| M2 | Online pipeline | query returns answer with citations, unanswerable query abstains, provider failure returns typed error, guardrails block a probe prompt, prompt context stays under the configured utilisation cap | QRY-01 to QRY-11, GRD-01 to GRD-06, SCALE-13, SCALE-14 | Hassan |
| M3 | Observability | every metric in `observability.md` has live series, five alerts loaded and at least one manually fired, logs searchable by request_id | MON-01 to MON-12, LOG-01 to LOG-06 | Aaliyan |
| M4 | Evaluation | 50 question set frozen, full eval run produces per-question results and a summary row, abstention scored per category, noise sensitivity reported, grid runs resumable | DATA-02 to DATA-04, EVAL-01 to EVAL-09, EXP-01, EXP-02, EXP-04 | Aaliyan |
| M5 | Scale, load, faults | 15 load runs (5 workloads x 3 replica counts) recorded with metadata, 7 fault scenarios each with observed behavior, capacity ceiling stated | SCALE-01 to SCALE-06, SCALE-08, SCALE-09, SCALE-15, LOAD-01 to LOAD-08, REL-01 to REL-07 | Hassan and Aaliyan |
| M6 | Delivery | clean-checkout demo runs, HTTPS live URL works, Grafana reachable, report and README complete, `v1.0.0` tagged | SUB-01 to SUB-11, FE-01 to FE-05, EXP-03 | Aaliyan |

## 2. Task index

52 tasks, 27 per person. `deps` lists task IDs that must be done first.

### M0 Skeleton

| ID | Task | Owner | Reqs | Deps | Acceptance |
|---|---|---|---|---|---|
| T-001 | Compose skeleton: all services with `/health`, `/metrics`, shared networks, health checks | Aaliyan | ARCH-01, ARCH-03, ARCH-07, ARCH-08, SCALE-07 | none | `docker compose up --build -d` then `docker compose ps` all healthy |
| T-002 | CI placeholder: lint, type check, secret scan, contract validation, compose config validation | Aaliyan | ARCH-04, ARCH-06, SUB-11 | T-001 | workflow green on PR |
| T-003 | Settings layer per service and `.env.example` contract | Hassan | ARCH-06, SCALE-11 | T-001 | `python -m pytest tests/unit/test_settings.py` passes |
| T-004 | `data/manifest.csv` schema plus `scripts/download_dataset.py` with hash verify | Aaliyan | DATA-01, DATA-02, DATA-05, DATA-06 | none | downloader fetches one doc, wrong hash is rejected |
| T-005 | Qdrant `dev` and `cluster` configs, collection bootstrap with shard and replication settings | Hassan | SCALE-03, SCALE-12 | T-001 | `make qdrant-bootstrap` creates a collection, `GET /v1/collections/{name}` reports it |
| T-006 | RabbitMQ service, vhost, durable queue, DLQ, exporter wiring | Aaliyan | ARCH-09, ING-09 | T-001 | message published and consumed by a stub worker |

### M1 Ingestion

| ID | Task | Owner | Reqs | Deps | Acceptance |
|---|---|---|---|---|---|
| T-007 | PDF parser, cleaning, `parser_version` | Hassan | ING-01 | T-003 | `pytest tests/unit/test_parser.py` |
| T-008 | Section-aware chunker with size and overlap config | Hassan | ING-02, EXP-04 | T-007 | `pytest tests/unit/test_chunking.py` |
| T-009 | Embedding service with bge-small, batching, `embedding_version` | Hassan | ARCH-02, ING-03, QRY-02 | T-003 | batch of texts returns 384 dims, `/v1/models/current` matches payload |
| T-010 | Ingestion API: job submit, status, retry | Hassan | ING-08 | T-003, T-006 | `pytest tests/integration/test_ingestion_api.py` |
| T-011 | Producer and consumer, manual ack, prefetch, idempotent upsert | Hassan | ING-05, ING-06, ING-09, ARCH-05 | T-006, T-010 | re-publishing the same doc yields no duplicate vectors |
| T-012 | Qdrant upsert with payload schema validation | Hassan | ING-04 | T-005, T-009 | `pytest tests/integration/test_ingestion_qdrant.py` |
| T-013 | Hash guard, per-document isolation, retry budget, DLQ handling | Hassan | ING-07, ING-10, ING-11, REL-04, REL-05 | T-011 | invalid and tampered files rejected, DLQ receives poison message |
| T-014 | Ingestion metrics and ingestion dashboard | Aaliyan | MON-08, LOG-01 | T-011, T-025 | dashboard shows documents and chunks per second |
| T-053 | PII and account identifier redaction at ingest, pattern and NER config, redaction map storage | Aaliyan | ING-12 | T-007 | identifiers replaced with typed placeholders, no raw value in payload or logs |
| T-054 | Document replace and delete by doc_id with tombstoning inside one collection operation | Hassan | ING-13 | T-012 | replaced document yields new chunks only, deleted document becomes unretrievable |

### M2 Online

| ID | Task | Owner | Reqs | Deps | Acceptance |
|---|---|---|---|---|---|
| T-015 | Retrieval service with filters, top-k, empty detection | Hassan | QRY-03 | T-005 | `pytest tests/integration/test_retrieval.py` |
| T-016 | Gateway query endpoint, validation, error envelope | Hassan | QRY-01, QRY-05 | T-009, T-015 | 422 on empty question, typed error on upstream failure |
| T-017 | Prompt builder with token budget and template version, context utilisation cap | Hassan | QRY-04, QRY-10 | T-015 | `pytest tests/unit/test_prompt_builder.py` and budget cap asserted |
| T-018 | Provider interface, ordered failover, circuit breaker, backoff | Hassan | QRY-05, REL-03, SCALE-10 | T-016 | forced 429 falls back to the second provider, then typed error |
| T-019 | Citations bound to retrieved chunks | Hassan | QRY-06 | T-018 | every citation id exists in the retrieval result |
| T-020 | Abstention with reason codes and evidence gate | Hassan | QRY-07 | T-015, T-016 | empty retrieval returns `abstained=true` with reason |
| T-021 | NeMo Guardrails input and output rails with version, plus egress redaction hook | Hassan | GRD-01, GRD-02, GRD-04, GRD-05, GRD-06 | T-018 | injection probe blocked, ungrounded claim abstains, identifier-bearing prompt refused |
| T-022 | nginx edge: TLS, CORS allowlist, API key, rate limit, timeouts | Hassan | SCALE-13, SCALE-14 | T-016 | preflight from a foreign origin is rejected, 429 carries `Retry-After` |
| T-023 | Frontend: query, citations, latency, abstention, SVG icons, a11y | Aaliyan | FE-01, FE-02, FE-03, FE-04 | T-016 | keyboard path and contrast checked, no secrets in bundle |

### M3 Observability

| ID | Task | Owner | Reqs | Deps | Acceptance |
|---|---|---|---|---|---|
| T-024 | Instrument every service against the metric catalogue | Hassan | MON-01, MON-02, MON-04, MON-05, MON-07, QRY-08 | T-014, T-016 | `/metrics` exposes every catalogue name |
| T-025 | Prometheus scrape, retention, rule loading | Aaliyan | MON-11, LOG-05, LOG-06 | T-001 | `promtool check rules` passes, targets up |
| T-026 | Dashboards: overview, stages, resources | Aaliyan | MON-03, MON-06, MON-12 | T-024 | panels render live data from a query run |
| T-027 | Loki and Promtail pipeline with label extraction | Aaliyan | LOG-04 | T-001 | `{service="gateway"}` returns records with request_id |
| T-028 | Request id propagation across HTTP and RabbitMQ | Aaliyan | LOG-02, ARCH-09 | T-024 | response header equals the value in downstream logs |
| T-029 | Log schema, redaction filter, tests | Hassan | LOG-01, LOG-03 | T-003 | `pytest tests/unit/test_log_redaction.py` |
| T-030 | Dashboards: ingestion queue, Qdrant, LLM cost and guardrails | Aaliyan | MON-08, MON-09, MON-10, GRD-03 | T-024 | four dashboards provisioned from JSON |

### M4 Evaluation

| ID | Task | Owner | Reqs | Deps | Acceptance |
|---|---|---|---|---|---|
| T-031 | 50 question banking eval set with quotas and verified references | Aaliyan | DATA-02, DATA-03 | T-004 | quota check script passes, categories counted |
| T-032 | Ragas runner: resumable, parallel workers, per-question persistence, single command plus CI | Aaliyan | DATA-04, EVAL-01, EVAL-05, EVAL-06, EVAL-08, SCALE-08 | T-031 | interrupted run resumes without rescoring, `make eval` runs |
| T-033 | Judge provider separation and budget guard | Aaliyan | EVAL-07, LOAD-06 | T-032 | judge provider differs from generation, budget check blocks oversize run |
| T-034 | Abstention scoring for unanswerable and irrelevant | Aaliyan | EVAL-04 | T-032 | report shows both categories separately |
| T-035 | Config registry and collection-per-config pipeline, query expansion flag | Aaliyan | EXP-01, EXP-02, QRY-11 | T-008, T-032 | nine configs indexable, expansion arm runnable, config id echoed in results |
| T-036 | Baseline run plus summary table generation, noise sensitivity included | Aaliyan | EVAL-02, EVAL-03, EVAL-09, EXP-03 | T-034 | `summary.csv` row populated from a real run with all six metrics |

### M5 Scale, load, faults

| ID | Task | Owner | Reqs | Deps | Acceptance |
|---|---|---|---|---|---|
| T-037 | k6 scenarios and result schema with host metadata | Aaliyan | LOAD-01, LOAD-02, LOAD-03, LOAD-07 | T-016 | one smoke run writes a complete CSV |
| T-038 | Mock LLM service, OpenAI compatible, configurable latency | Hassan | LOAD-05 | T-001 | generation reaches it with `LLM_BASE_URL` override |
| T-039 | Replica sweeps 1, 2, 4 at 25, 50, 100 users against mock LLM, graphs | Aaliyan | LOAD-04, LOAD-08, SCALE-02, SCALE-04, SCALE-05, SCALE-06, SCALE-09, QRY-09 | T-037, T-038 | 15 runs recorded, scaling delta computed |
| T-040 | Ingestion worker scaling and throughput runs | Hassan | SCALE-01 | T-011, T-037 | 1, 2, 4 worker runs recorded |
| T-041 | Fault harness: embedding replica down, Qdrant node down | Hassan | REL-01, REL-02 | T-015, T-024, T-039 | both scenarios recorded with observed behavior |
| T-042 | Fault harness: provider down and guardrail down | Hassan | REL-03, GRD-04 | T-018, T-021 | failover and fail policy observed |
| T-043 | Fault harness: invalid, duplicate, high load, no context | Aaliyan | REL-04, REL-05, REL-06, REL-07 | T-013, T-020, T-037 | four scenario reports committed |
| T-044 | Capacity ceiling measurement on the live host | Aaliyan | SCALE-15 | T-039, T-046 | ceiling and bottleneck written to evidence |

### M6 Delivery

| ID | Task | Owner | Reqs | Deps | Acceptance |
|---|---|---|---|---|---|
| T-045 | Harden live profile: resource limits, restart policy, log rotation | Aaliyan | ARCH-07, SCALE-12, SCALE-14 | T-022 | `live` profile reaches healthy on a 2 vCPU host |
| T-046 | EC2 deployment plus AWS budget alert evidence | Aaliyan | SUB-09, SCALE-15 | T-045 | public `/health` returns 200 over HTTPS |
| T-047 | Vercel deploy with CORS allowlist and rollback note | Aaliyan | FE-05, SUB-08 | T-023, T-046 | deployed UI answers a query |
| T-048 | README: install, deploy, API, dataset, eval questions | Hassan | SUB-01, SUB-02 | T-031 | fresh reader can deploy without asking |
| T-049 | Architecture diagram SVG plus report skeleton | Hassan | SUB-10, SUB-05 | none | SVG committed, report sections stubbed with evidence links |
| T-050 | Report content: architecture, experiments, bottlenecks, limits | Aaliyan | SUB-05, EXP-03 | T-036, T-039, T-044 | every claim cites an artifact |
| T-051 | Clean checkout demo rehearsal and checks.md update | Hassan | SUB-06, SUB-07, SUB-03 | T-046, T-047 | timed rehearsal from `git clone` to answer |
| T-052 | Release `v1.0.0`: tags, progress.md, checks.md, final gate | Aaliyan | SUB-04, SUB-11 | all | tag pushed, checks recorded, PR merged to staging then main |

## 3. Critical path

```
T-001 -> T-003 -> T-006 -> T-010 -> T-011 -> T-012 -> T-013 -> T-015 -> T-016
      -> T-018 -> T-019 -> T-020 -> T-024 -> T-039 -> T-041 -> T-044 -> T-046 -> T-051 -> T-052
```

Anything on this path slips the demo. T-021 (guardrails), T-031 (eval set), and T-023 (frontend) are
off the critical path and can run in parallel.

## 4. Parallel work order

| Wave | Hassan | Aaliyan |
|---|---|---|
| 1 | T-003, T-005 | T-001, T-002, T-004, T-006 |
| 2 | T-007, T-008, T-009, T-010 | T-014 after T-011, otherwise T-002, T-004 |
| 3 | T-011, T-012, T-013 | T-025, T-026, T-027 |
| 4 | T-015 to T-022 | T-028, T-030, T-031 |
| 5 | T-024, T-029 | T-032 to T-036 |
| 6 | T-038, T-040, T-041, T-042 | T-037, T-039, T-043 |
| 7 | T-048, T-049, T-051 | T-044, T-045, T-046, T-047, T-050, T-052 |

## 5. Top risks

| Risk | Likelihood | Impact | Mitigation | Owner |
|---|---|---|---|---|
| AWS free-plan credit expires or is consumed before the demo | medium | high | Record the demo and export dashboards, results and report before the deadline; budget alert (SUB-09); local fallback profile works | Aaliyan |
| Free-tier LLM and judge quotas cannot finish the grid | high | high | Resumable eval runs, quota-capped grid, mock LLM for all high-load runs, judge provider separate | Aaliyan |
| 100 users x 4 replicas is not reachable on the target host | high | medium | Measure and report the real ceiling as the finding (SCALE-15), do not extrapolate | Aaliyan |
| Qdrant 3-node cluster does not fit host RAM | medium | medium | Documented 2 node fallback recorded in ADR-0003, or single node with sharding only | Hassan |
| PDF parsing quality is poor on scanned circulars | medium | high | Parser tests on real files, OCR scope decision recorded, exclude unparseable docs with evidence | Hassan |
| NeMo Guardrails add unacceptable latency | medium | medium | Rail model configurable, rail latency measured, rails can be narrowed to input-only with an ADR | Hassan |
| Provider deprecates a free-tier model mid-project | medium | medium | Model names are config, provider interface isolates change, failover exists | Hassan |
| Two-person availability drops (exams, work) | medium | high | Tasks are half-day sized, critical path is short, evidence generated continuously instead of at the end | both |
| Secret leak into repo or logs | low | high | gitleaks in CI, redaction filter tested, `.dockerignore` | Aaliyan |
| Results not comparable because host or config changed mid-run | medium | high | Every results file records host, profile, config id, corpus and eval versions (LOAD-07) | Aaliyan |

## 6. Releases

| Version | Tag point | Content |
|---|---|---|
| v0.1.0 | end of M0 | skeleton and compose healthy |
| v0.2.0 | end of M1 | ingestion working end to end |
| v0.3.0 | end of M2 | online pipeline with citations, abstention, guardrails |
| v0.4.0 | end of M3 | observability complete |
| v0.5.0 | end of M4 | evaluation pipeline and grid |
| v0.6.0 | end of M5 | load and fault evidence |
| v1.0.0 | end of M6 | submission |

Tags are created on `main` after the staging check. `develop` carries the work.

## 7. Definition of done, per task

1. Requirement IDs listed in the PR body.
2. Test written first where the task adds behaviour.
3. Acceptance command run and its output pasted in the PR.
4. Evidence path from `requirements.md` exists or is updated.
5. `docs/spec/traceability.md` row moved from `spec'd` to `implemented` or `verified`.
6. Commit follows `type(scope): summary`.
