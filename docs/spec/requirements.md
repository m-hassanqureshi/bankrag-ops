# Requirements Specification

Source of truth: `docs/spec/assignment.pdf` (MLOps Assignment 03, "Scalable RAG System with RAGOps",
13 sections, 6 pages). Extracted text: `docs/spec/assignment.txt`.

Method: every normative sentence in the assignment is decomposed into one atomic `SHALL`
statement with a stable ID. Nothing here is invented; where the assignment is silent, the gap is
listed in `docs/spec/assumptions.md` (A-xx) or as an open question (Q-xx).

## ID scheme

| Prefix | Assignment section | Scope |
|---|---|---|
| `ARCH` | 3 | Two pipelines, shared vector store, containerization, contracts |
| `ING` | 3.1 | Offline ingestion pipeline |
| `QRY` | 3.2 | Online query pipeline |
| `DATA` | 4 | Dataset, evaluation question set |
| `SCALE` | 5, 5.1 | Independent containerization, scaling strategy, required demos |
| `MON` | 6 | Metrics catalogue |
| `LOG` | 6.1 | Structured logging, request IDs, alerts |
| `EVAL` | 7, 7.1 | Automated RAG evaluation |
| `EXP` | 7.2 | Parameter experiments |
| `LOAD` | 8 | Load testing and scalability evaluation |
| `REL` | 9 | Reliability and fault-tolerance scenarios |
| `SUB` | 10 | Submission artifacts |
| `BON` | 11 | Bonus features (separate backlog, outside core milestones) |

Counts: **96 requirements total, 89 core + 7 bonus** (see verification at end of this file).

## Column meanings

- **Verification**: `unit` = automated unit test; `integration` = automated cross-service test;
  `fault` = fault-injection test; `measure` = recorded measurement run; `demo` = live/manual
  demonstration with a recorded artifact; `inspect` = configuration or artifact review.
- **Evidence artifact**: the file that proves the requirement in the report. Paths are the
  committed artifact, not a claim.
- **Owner (person)**: `Hassan` = core service engineering; `Aaliyan` = platform, data,
  observability, evaluation. Split is 48/48, rationale in "Ownership split".

## ARCH — System architecture (assignment §3)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| ARCH-01 | 3 | Two independently deployable pipelines (offline ingestion, online query) SHALL exist and SHALL share one Qdrant vector store, with no shared in-process state | inspect + integration | docs/spec/architecture.md | gateway, ingestion, retrieval | core | Hassan |
| ARCH-02 | 3 | Indexing and querying SHALL use the identical embedding model artefact and compatible preprocessing, pinned by a shared `embedding_version` string recorded in every chunk and query | integration | docs/spec/contracts/embedding.openapi.yaml | embedding | core | Hassan |
| ARCH-03 | 3 | Each major component SHALL be built as its own container image with a pinned dependency set | inspect | services/*/Dockerfile | all services | core | Aaliyan |
| ARCH-04 | 3 | Every inter-service call SHALL go through a versioned REST contract checked into `docs/spec/contracts/` (or a message queue), never an in-process import | inspect + contract test | docs/spec/contracts/ | all services | core | Hassan |
| ARCH-05 | 3 | Offline ingestion SHALL be separable from online serving so that ingestion load cannot block query traffic | fault | tests/fault_tolerance/test_online_during_ingestion.md | gateway, ingestion | core | Hassan |
| ARCH-06 | 3 | All runtime configuration, including API keys, SHALL be supplied through environment variables or secrets; no credential SHALL exist in an image or a committed file | inspect + `gitleaks` run | .env.example, checks.md | all services | core | Aaliyan |
| ARCH-07 | 3 | The full system SHALL start with `docker compose up --build -d` after only the documented prerequisite steps | demo | checks.md | infra | core | Aaliyan |
| ARCH-08 | 3 | Every service SHALL expose `/health` (liveness + readiness reflecting real dependencies) and `/metrics` (Prometheus text format) | integration | tests/integration/test_health_metrics.py | all services | core | Aaliyan |

## ING — Offline pipeline (assignment §3.1)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| ING-01 | 3.1 | Ingestion SHALL load and parse the approved source documents, then clean and normalise text (whitespace, ligatures, hyphenation, page headers/footers) with a recorded parser version | unit | tests/unit/test_parser.py | ingestion | core | Hassan |
| ING-02 | 3.1 | Ingestion SHALL split documents into chunks using configured chunk size and overlap, and attach `doc_id`, `bank`, `doc_type`, `effective_date`, `page`, `section` to each chunk | unit | tests/unit/test_chunking.py | ingestion | core | Hassan |
| ING-03 | 3.1 | Chunk embeddings SHALL be produced by the embedding service over HTTP in batches; ingestion SHALL NOT load a local embedding model | integration | tests/integration/test_ingestion_embedding.py | ingestion, embedding | core | Hassan |
| ING-04 | 3.1 | Ingestion SHALL upsert vectors plus the full payload schema into Qdrant | integration | tests/integration/test_ingestion_qdrant.py | ingestion, qdrant | core | Hassan |
| ING-05 | 3.1 | Ingestion SHALL index newly added documents incrementally without restarting or interrupting the online pipeline | fault | tests/fault_tolerance/test_online_during_ingestion.md | ingestion | core | Hassan |
| ING-06 | 3.1 | Ingestion SHALL prevent duplicate indexing by deterministic `content_hash` (idempotent re-ingest, upsert not append) | unit + integration | tests/unit/test_dedup.py | ingestion, qdrant | core | Hassan |
| ING-07 | 3.1 | Ingestion SHALL isolate per-document failures, log them with the parse/embed stage and reason, and continue the remaining batch | fault | tests/fault_tolerance/test_invalid_document.md, docs/evidence/loki-ingest-failures.json | ingestion | core | Aaliyan |
| ING-08 | 3.1 | Ingestion SHALL expose job submission and job status (`job_id`, counts, per-document errors) over REST | integration | docs/spec/contracts/ingestion.openapi.yaml | ingestion | core | Hassan |

## QRY — Online pipeline (assignment §3.2)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| QRY-01 | 3.2 | The system SHALL accept queries through a REST API and return an answer, a citation list and an `abstained` flag | integration | docs/spec/contracts/gateway.openapi.yaml | gateway | core | Hassan |
| QRY-02 | 3.2 | Query text SHALL be embedded by the same embedding model version used at index time | integration | tests/integration/test_embedding_parity.py | embedding | core | Hassan |
| QRY-03 | 3.2 | Retrieval SHALL fetch top-k chunks from Qdrant with metadata filters and return scores plus payloads | integration | tests/integration/test_retrieval.py | retrieval | core | Hassan |
| QRY-04 | 3.2 | Prompts SHALL be constructed from retrieved context only, under a bounded token budget with a recorded prompt template version | unit | tests/unit/test_prompt_builder.py | generation | core | Hassan |
| QRY-05 | 3.2 | Generation SHALL call the external LLM API with explicit timeout and bounded retries and SHALL surface failures as structured errors, never as fabricated answers | fault | tests/fault_tolerance/test_llm_unavailable.md | generation | core | Hassan |
| QRY-06 | 3.2 | Every non-abstained answer SHALL cite source documents at `doc_id`, `title`, `page`, `section` granularity, and every citation SHALL correspond to a retrieved chunk | integration | tests/integration/test_citations.py | generation | core | Hassan |
| QRY-07 | 3.2 | The system SHALL abstain when retrieved evidence is insufficient or out of scope, returning `abstained=true` with a machine-readable reason code and no unsupported claims | integration + measure | tests/integration/test_abstention.py, docs/evidence/abstention-rates.csv | generation | core | Hassan |
| QRY-08 | 3.2 | Each query SHALL record end-to-end duration, per-stage durations, retrieval statistics, token counts and error class for every request | integration | docs/spec/observability.md | gateway, retrieval, generation | core | Hassan |
| QRY-09 | 3.2 | The gateway SHALL distribute requests across all healthy retrieval and generation replicas without sticky sessions | measure | loadtests/results/scale_r4_u50.csv | gateway | core | Hassan |

## DATA — Dataset requirements (assignment §4, §4.1)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| DATA-01 | 4 | The corpus SHALL be a single pinned, instructor-approved snapshot with source URL, retrieval date, licence note and per-file SHA-256 recorded | inspect | data/raw/SOURCES.md | data | core | Aaliyan |
| DATA-02 | 4 | The corpus SHALL cover policy coverage, exclusions, eligibility and claim procedures | inspect | data/raw/SOURCES.md | data | core | Aaliyan |
| DATA-03 | 4.1, 7.1 | The evaluation set SHALL contain ≥50 questions with manually verified reference answers, each citing a source `doc_id` and `page`, meeting the category quotas in §7.1 | inspect + measure | data/eval/questions.jsonl | evaluation | core | Aaliyan |
| DATA-04 | 4.1 | Every evaluation and experiment result SHALL record the corpus snapshot hash and evaluation-set version used | inspect | services/evaluation/results/*.json | evaluation | core | Aaliyan |
| DATA-05 | 4 | Only redistributable documents SHALL be committed; restricted sources SHALL be referenced by URL plus checksum with a fetch step | inspect | data/raw/SOURCES.md | data | core | Aaliyan |

## SCALE — Containerization and scalability (assignment §5, §5.1)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| SCALE-01 | 5 | Ingestion SHALL scale out through multiple workers consuming a shared job queue with no duplicate document claim | measure | loadtests/results/ingest_workers_{1,2,4}.csv | ingestion | core | Hassan |
| SCALE-02 | 5 | Embedding SHALL run as multiple replicas behind the gateway with no shared mutable state | measure | loadtests/results/scale_r{1,2,4}_u50.csv | embedding | core | Hassan |
| SCALE-03 | 5, 5.1 | Qdrant SHALL persist to a volume and SHALL be deployed with sharding and replication configured and demonstrated | measure + demo | infra/qdrant/README.md, docs/evidence/qdrant-cluster.txt | qdrant | core | Hassan |
| SCALE-04 | 5 | Retrieval SHALL run as multiple replicas and remain correct when any replica is removed | measure | loadtests/results/scale_r{1,2,4}_u50.csv | retrieval | core | Hassan |
| SCALE-05 | 5 | Generation SHALL run as multiple replicas and remain correct when any replica is removed | measure | loadtests/results/scale_r{1,2,4}_u50.csv | generation | core | Hassan |
| SCALE-06 | 5 | The API gateway SHALL perform load balancing across replicas and SHALL itself be replicated | measure | loadtests/results/scale_r{1,2,4}_u50.csv | gateway | core | Aaliyan |
| SCALE-07 | 5 | The monitoring stack (Prometheus, Grafana, Loki, Promtail) SHALL be deployable and restartable independently of the application services | demo | checks.md | infra | core | Aaliyan |
| SCALE-08 | 5 | Evaluation SHALL run with parallel workers and SHALL recover from per-question failure | measure | services/evaluation/results/eval_parallel.json | evaluation | core | Aaliyan |
| SCALE-09 | 5.1 | Any stateless service SHALL be scaled with a single documented command (`docker compose up -d --scale <service>=N`) without configuration edits | demo | README.md, checks.md | all services | core | Aaliyan |
| SCALE-10 | 5.1 | All inter-service calls SHALL define timeouts, bounded retries with backoff and a graceful degraded response | fault | tests/fault_tolerance/README.md | all services | core | Aaliyan |
| SCALE-11 | 5.1 | API keys SHALL be injected at runtime only; no key SHALL appear in images, compose files, logs or traces | inspect | checks.md, docs/evidence/log-samples.json | all services | core | Aaliyan |

## MON — Monitoring and metrics (assignment §6)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| MON-01 | 6 | Request throughput (requests/second) SHALL be exposed per service and per endpoint | measure | docs/spec/observability.md | gateway, retrieval, generation | core | Hassan |
| MON-02 | 6 | End-to-end query latency SHALL be measured from gateway receipt to response | measure | docs/spec/observability.md, docs/evidence/latency-percentiles.csv | gateway | core | Hassan |
| MON-03 | 6 | P50, P95 and P99 latency SHALL be derivable from histogram buckets and shown on a dashboard panel | measure | infra/grafana/dashboards/rag-overview.json | gateway | core | Hassan |
| MON-04 | 6 | Embedding, retrieval and LLM stage latencies SHALL each be measured separately | measure | docs/spec/observability.md | embedding, retrieval, generation | core | Hassan |
| MON-05 | 6 | Error rate SHALL be exposed per service, labelled by error class, and alerted on | measure | infra/prometheus/rules/rag-alerts.yml | all services | core | Aaliyan |
| MON-06 | 6 | CPU and memory utilisation SHALL be collected per container | measure | infra/grafana/dashboards/rag-resources.json | infra | core | Aaliyan |
| MON-07 | 6 | Input and output token consumption SHALL be counted per request and per model | measure | infra/grafana/dashboards/rag-llm.json | generation | core | Hassan |
| MON-08 | 6 | Ingestion throughput (documents and chunks indexed per second) SHALL be exposed | measure | infra/grafana/dashboards/rag-ingestion.json | ingestion | core | Aaliyan |
| MON-09 | 6 | Qdrant vector count, query latency and storage utilisation SHALL be exposed | measure | infra/grafana/dashboards/rag-qdrant.json | qdrant, retrieval | core | Hassan |
| MON-10 | 6 | Estimated LLM API cost SHALL be derived from token counters and a documented per-token price table | measure | docs/spec/observability.md | generation | core | Aaliyan |
| MON-11 | 6 | Prometheus SHALL scrape every service and retain data for the full experiment window | inspect | infra/prometheus/prometheus.yml | infra | core | Aaliyan |
| MON-12 | 6 | Grafana dashboards SHALL be provisioned from version-controlled JSON, with no manual UI-only panels | inspect | infra/grafana/provisioning/ | infra | core | Aaliyan |

## LOG — Centralized logging and alerts (assignment §6.1)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| LOG-01 | 6.1 | Logs SHALL be structured JSON with `timestamp`, `level`, `service`, `request_id`, `duration_ms`, `error`, `retrieved_doc_ids`, `llm_error` fields per `docs/spec/contracts/log-record.schema.json` | unit | docs/spec/contracts/log-record.schema.json | all services | core | Hassan |
| LOG-02 | 6.1 | A `request_id` SHALL be generated at the gateway, propagated to every downstream call and returned in the response header | integration | tests/integration/test_request_id.py | gateway, all services | core | Hassan |
| LOG-03 | 6.1 | Logs SHALL exclude credentials, full prompts containing customer data and any API key material; a redaction filter SHALL enforce this | unit + inspect | tests/unit/test_log_redaction.py | all services | core | Hassan |
| LOG-04 | 6.1 | All container logs SHALL be shipped by Promtail to Loki and SHALL be queryable by `service` and `request_id` | demo | docs/evidence/loki-queries.md | infra | core | Aaliyan |
| LOG-05 | 6.1 | At least three alerts SHALL exist: high latency, high error rate, service unavailable; thresholds SHALL be TBD by measurement before being fixed | measure | infra/prometheus/rules/rag-alerts.yml | infra | core | Aaliyan |
| LOG-06 | 6.1 | Alert rules SHALL be version-controlled and loaded by Prometheus at start, not configured by hand | inspect | infra/prometheus/rules/ | infra | core | Aaliyan |

## EVAL — RAG evaluation (assignment §7, §7.1)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| EVAL-01 | 7 | An automated evaluation pipeline (Ragas or equivalent) SHALL run the full evaluation set against the live API without manual steps | integration | services/evaluation/results/eval_baseline.json | evaluation | core | Aaliyan |
| EVAL-02 | 7 | The pipeline SHALL compute Answer Relevancy, Faithfulness, Context Precision, Context Recall and Answer Correctness | measure | services/evaluation/results/eval_baseline.json | evaluation | core | Aaliyan |
| EVAL-03 | 7 | Latency SHALL be measured by application instrumentation, not by the evaluation framework | measure | docs/evidence/latency-percentiles.csv | gateway | core | Hassan |
| EVAL-04 | 7.1 | Correct abstention SHALL be scored separately for the unanswerable and irrelevant categories | measure | services/evaluation/results/abstention.json | evaluation | core | Aaliyan |
| EVAL-05 | 7 | Each evaluation run SHALL persist per-question scores plus config, corpus hash, eval-set version and timestamp | inspect | services/evaluation/results/*.json | evaluation | core | Aaliyan |
| EVAL-06 | 7 | Evaluation SHALL be runnable by a single documented command and from CI | demo | Makefile, .github/workflows/ | evaluation | core | Aaliyan |

## EXP — Experimental evaluation (assignment §7.2)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| EXP-01 | 7.2 | At least three parameters SHALL be varied across configs: chunk size (256/512/1024), overlap (0/10/20%), top-k (3/5/10), and at least one of embedding model, LLM, or reranking on/off | inspect | docs/plan/experiments.md | data, retrieval | core | Aaliyan |
| EXP-02 | 7.2 | Every config SHALL be indexed into its own Qdrant collection and run through the full evaluation set | measure | services/evaluation/results/eval_<config>.json | evaluation | core | Aaliyan |
| EXP-03 | 7.2 | Results SHALL be reported with trade-offs in quality, latency, resource consumption and cost, using measured values only | inspect | docs/report/technical-report.md | evaluation | core | Aaliyan |
| EXP-04 | 7.2 | Each config SHALL be reproducible from a single committed config ID (collection name, chunking, top-k, model versions) | inspect | docs/plan/experiments.md | ingestion, retrieval | core | Hassan |

## LOAD — Load testing and scalability (assignment §8)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| LOAD-01 | 8 | Load tests (Locust or k6) SHALL cover 1, 10, 25, 50 and 100 concurrent users | measure | loadtests/results/ | loadtests | core | Aaliyan |
| LOAD-02 | 8 | Each workload SHALL be run at 1, 2 and 4 replicas of the scaled service | measure | loadtests/results/ | loadtests | core | Aaliyan |
| LOAD-03 | 8 | Each run SHALL record throughput, average and P95 latency, error rate, CPU, memory, the bottleneck and the scaling delta | measure | loadtests/results/summary.csv | loadtests | core | Aaliyan |
| LOAD-04 | 8 | Comparative graphs SHALL be generated from the measured CSVs, not from illustrative numbers | inspect | docs/report/figures/ | loadtests | core | Aaliyan |
| LOAD-05 | 8 | A simulated LLM endpoint SHALL exist for infrastructure testing, and its results SHALL be reported separately from real end-to-end RAG results | inspect | loadtests/mock_llm/README.md | loadtests | core | Hassan |
| LOAD-06 | 8 | External LLM rate limits SHALL be documented per provider tier and recorded during runs (429 counts, retry-after behaviour) | measure | docs/evidence/llm-rate-limits.md | generation | core | Aaliyan |

## REL — Reliability and fault tolerance (assignment §9)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| REL-01 | 9 | When an embedding replica fails, requests SHALL be routed to a healthy replica with no failed user request | fault | tests/fault_tolerance/test_embedding_replica_down.md | gateway, embedding | core | Hassan |
| REL-02 | 9 | When a Qdrant node fails, retrieval SHALL continue where replication and consistency permit, and SHALL degrade explicitly rather than silently | fault | tests/fault_tolerance/test_qdrant_node_down.md | qdrant, retrieval | core | Hassan |
| REL-03 | 9 | When the LLM API is unavailable, the service SHALL apply bounded retries and return a graceful, typed error | fault | tests/fault_tolerance/test_llm_unavailable.md | generation | core | Hassan |
| REL-04 | 9 | When an invalid document is uploaded, ingestion SHALL log the failure and continue serving | fault | tests/fault_tolerance/test_invalid_document.md | ingestion | core | Hassan |
| REL-05 | 9 | When a duplicate document is uploaded, no second copy of its chunks SHALL be indexed | fault | tests/fault_tolerance/test_duplicate_document.md | ingestion, qdrant | core | Hassan |
| REL-06 | 9 | Under high concurrent load the system SHALL load balance or apply controlled backpressure (429 with `Retry-After`), never collapse into unhandled 5xx | fault | tests/fault_tolerance/test_high_load.md, loadtests/results/backpressure.csv | gateway | core | Aaliyan |
| REL-07 | 9 | When relevant context is unavailable, the system SHALL abstain rather than answer without support | fault | tests/fault_tolerance/test_no_context_abstain.md | generation | core | Hassan |

## SUB — Submission requirements (assignment §10)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| SUB-01 | 10 | The repository SHALL contain complete source, an architecture diagram, Dockerfiles and Docker Compose configuration | inspect | README.md, docs/spec/architecture.md | repo | core | Aaliyan |
| SUB-02 | 10 | The README SHALL document installation, deployment, the API, the dataset and the evaluation questions with reference answers | inspect | README.md | repo | core | Hassan |
| SUB-03 | 10 | Grafana dashboards, monitoring and centralized logging SHALL be reachable at a live URL | demo | checks.md | infra | core | Aaliyan |
| SUB-04 | 10 | Load-test scripts with results and evaluation scripts with results SHALL be committed | inspect | loadtests/, services/evaluation/ | repo | core | Aaliyan |
| SUB-05 | 10 | A technical report SHALL discuss architecture, experiments, bottlenecks, limitations and improvements | inspect | docs/report/technical-report.md | repo | core | Aaliyan |
| SUB-06 | 10 | A live demonstration of the deployed system SHALL be rehearsable end to end from a clean checkout | demo | checks.md | repo | core | Hassan |
| SUB-07 | 10 | Deployment SHALL succeed with `docker compose up --build -d` after documented prerequisites | demo | checks.md | infra | core | Aaliyan |

## BON — Bonus features (assignment §11) — backlog, not in core milestones

| ID | § | Requirement (SHALL, if approved) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| BON-01 | 11 | Redis caching (embedding, retrieval or semantic) MAY be added with a measured cache hit-rate and latency delta | measure | docs/adr/ADR-001x-caching.md | gateway | bonus | Aaliyan |
| BON-02 | 11 | Hybrid dense+sparse retrieval and/or a reranker MAY be added and measured against the dense baseline | measure | services/evaluation/results/eval_rerank.json | retrieval | bonus | Hassan |
| BON-03 | 11 | Asynchronous ingestion via RabbitMQ or Kafka MAY replace the synchronous queue | measure | docs/adr/ADR-001x-async-ingestion.md | ingestion | bonus | Aaliyan |
| BON-04 | 11 | A Kubernetes deployment with horizontal pod autoscaling MAY be provided | demo | infra/k8s/ | infra | bonus | Aaliyan |
| BON-05 | 11 | Distributed tracing with OpenTelemetry and Grafana Tempo MAY be added | demo | infra/tempo/ | all services | bonus | Hassan |
| BON-06 | 11 | CI/CD with automated RAG evaluation and quality regression detection MAY be added | integration | .github/workflows/eval.yml | repo | bonus | Aaliyan |
| BON-07 | 11 | Document versioning and incremental re-indexing MAY be added | integration | tests/integration/test_doc_versioning.py | ingestion | bonus | Hassan |

## Ownership split

| Person | Focus | Requirement count |
|---|---|---|
| Hassan | Core service engineering: ingestion, chunking, embedding parity, retrieval, generation, citations, abstention, Qdrant topology, service resilience, service-side instrumentation | 48 |
| Aaliyan | Platform and evidence: containers/compose, secrets, monitoring stack, dashboards and alerts, logging infrastructure, dataset and evaluation set, Ragas evaluation pipeline, load tests, report | 48 |

Cross-review rule: every PR touches one owner's requirements and gets reviewed by the other person
as a checklist pass against the requirement IDs listed in the PR body.

## Ambiguities and open questions

Recorded as Q-01..Q-05 in `docs/spec/assumptions.md`. Summary: domain conflict (insurance per §4 vs
banking per project brief), Qdrant sharding/replication topology inside Docker Compose, LLM provider
and budget, hardware ceiling for embeddings/load, and whether the instructor-approved dataset
snapshot exists.

## Requirement count verification

| Prefix | Count |
|---|---|
| ARCH | 8 |
| ING | 8 |
| QRY | 9 |
| DATA | 5 |
| SCALE | 11 |
| MON | 12 |
| LOG | 6 |
| EVAL | 6 |
| EXP | 4 |
| LOAD | 6 |
| REL | 7 |
| SUB | 7 |
| BON | 7 |
| **Total** | **96** (89 core, 7 bonus) |
