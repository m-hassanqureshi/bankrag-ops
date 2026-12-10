# Requirements Specification

Source of truth: `docs/spec/assignment.pdf` (MLOps Assignment 03, "Scalable RAG System with RAGOps",
13 sections, 6 pages). Extracted text: `docs/spec/assignment.txt`.

Domain: **banking and fintech policy Q&A** (SBP circulars, bank terms and conditions, schedules of
charges, wallet and fintech terms). Assignment §4's insurance corpus is a candidate dataset, not a
mandate; the instructor confirmed any dataset is acceptable
(`docs/spec/instructor-confirmation.md`, ADR-0002).

Method: every normative sentence in the assignment is decomposed into one atomic `SHALL`
statement with a stable ID. Nothing here is invented. Where the assignment is silent, the gap is
closed by an assumption (A-xx) or a decision record (ADR-000x) in `docs/spec/assumptions.md`.

## ID scheme

| Prefix | Assignment section | Scope |
|---|---|---|
| `ARCH` | 3 | Two pipelines, shared vector store, containerization, contracts, broker |
| `ING` | 3.1 | Offline ingestion pipeline |
| `QRY` | 3.2 | Online query pipeline |
| `DATA` | 4 | Dataset, manifest, evaluation question set |
| `SCALE` | 5, 5.1 | Independent containerization, scaling strategy, required demos |
| `MON` | 6 | Metrics catalogue |
| `LOG` | 6.1 | Structured logging, request IDs, alerts |
| `EVAL` | 7, 7.1 | Automated RAG evaluation |
| `EXP` | 7.2 | Parameter experiments |
| `LOAD` | 8 | Load testing and scalability evaluation |
| `REL` | 9 | Reliability and fault-tolerance scenarios |
| `SUB` | 10 | Submission artifacts |
| `BON` | 11 | Bonus features (separate backlog, outside core milestones) |
| `GRD` | 3.2 (extension) | NeMo Guardrails input and output rails, added by project owner |
| `FE` | 10 (extension) | Minimal deployed frontend, added by project owner |

`GRD` and `FE` extend the prefix list because the owner added guardrails and a frontend as scope.
Both trace to ARCH/QRY/SUB requirements, so they add no untraceable work.

Counts: **128 requirements: 122 core, 6 bonus**. Verified by parsing this file.

## Column meanings

- **Verification**: `unit`, `integration`, `fault`, `measure`, `demo`, `inspect`. Every method maps
  to a command or procedure in `docs/spec/test-plan.md` (Phase 3).
- **Evidence artifact**: the committed file that proves the requirement. Not a claim, a path.
- **Owner (person)**: `Hassan` = core service engineering; `Aaliyan` = platform, data,
  observability, evaluation, delivery. Split is 64/64.

## ARCH - System architecture (assignment §3)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| ARCH-01 | 3 | Two independently deployable pipelines (offline ingestion, online query) SHALL exist and SHALL share one Qdrant vector store, with no shared in-process state | inspect + integration | docs/spec/architecture.md | gateway, ingestion, retrieval | core | Hassan |
| ARCH-02 | 3 | Indexing and querying SHALL use the identical embedding artefact and compatible preprocessing, pinned by a shared `embedding_version` recorded in every chunk and every query | integration | docs/spec/contracts/embedding.openapi.yaml | embedding | core | Hassan |
| ARCH-03 | 3 | Each major component SHALL be built as its own container image with a pinned dependency set | inspect | services/*/Dockerfile | all services | core | Aaliyan |
| ARCH-04 | 3 | Every inter-service call SHALL go through a versioned REST contract checked into `docs/spec/contracts/` or a versioned RabbitMQ message, never an in-process import or direct database read | inspect + contract test | docs/spec/contracts/ | all services | core | Hassan |
| ARCH-05 | 3 | Offline ingestion SHALL be separable from online serving so ingestion load cannot block query traffic | fault | tests/fault_tolerance/test_online_during_ingestion.md | gateway, ingestion | core | Hassan |
| ARCH-06 | 3 | Runtime configuration, including API keys, SHALL be supplied through environment variables or secrets; no credential SHALL exist in an image or committed file | inspect + gitleaks | .env.example, checks.md | all services | core | Aaliyan |
| ARCH-07 | 3 | The full system SHALL start with `docker compose up --build -d` after only the documented prerequisite steps, for the default and the `live` profile | demo | checks.md | infra | core | Aaliyan |
| ARCH-08 | 3 | Every service SHALL expose `/health` (liveness plus readiness reflecting real dependencies) and `/metrics` (Prometheus text format) | integration | tests/integration/test_health_metrics.py | all services | core | Aaliyan |
| ARCH-09 | 3 | Services SHALL communicate through REST for synchronous calls and RabbitMQ for asynchronous work; every message SHALL carry `request_id`, `job_id`, schema version and be schema validated at both ends | integration | docs/spec/contracts/messages/ | ingestion, gateway | core | Hassan |

## ING - Offline pipeline (assignment §3.1)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| ING-01 | 3.1 | Ingestion SHALL load and parse the approved documents, then clean and normalise text (whitespace, ligatures, hyphenation, headers and footers) with a recorded parser version | unit | tests/unit/test_parser.py | ingestion | core | Hassan |
| ING-02 | 3.1 | Ingestion SHALL split documents into chunks using configured chunk size and overlap, attaching `doc_id`, `bank`, `doc_type`, `effective_date`, `page`, `section`, `content_hash`, `chunk_index` and the lineage pointers `parent_chunk_id`, `prev_chunk_id`, `next_chunk_id` | unit | tests/unit/test_chunking.py | ingestion | core | Hassan |
| ING-03 | 3.1 | Chunk embeddings SHALL be produced by the embedding service over HTTP in batches; ingestion SHALL NOT load a local embedding model | integration | tests/integration/test_ingestion_embedding.py | ingestion, embedding | core | Hassan |
| ING-04 | 3.1 | Ingestion SHALL upsert vectors plus the full payload schema into Qdrant | integration | tests/integration/test_ingestion_qdrant.py | ingestion, qdrant | core | Hassan |
| ING-05 | 3.1 | Ingestion SHALL index newly added documents incrementally without restarting or interrupting the online pipeline | fault | tests/fault_tolerance/test_online_during_ingestion.md | ingestion | core | Hassan |
| ING-06 | 3.1 | Ingestion SHALL prevent duplicate indexing by deterministic `content_hash`, using upsert keyed on that hash rather than append | unit + integration | tests/unit/test_dedup.py | ingestion, qdrant | core | Hassan |
| ING-07 | 3.1 | Ingestion SHALL isolate per-document failures, log the failing stage and reason, and continue the remaining batch | fault | tests/fault_tolerance/test_invalid_document.md | ingestion | core | Aaliyan |
| ING-08 | 3.1 | Ingestion SHALL expose job submission and job status (`job_id`, counts, per-document errors) over REST | integration | docs/spec/contracts/ingestion.openapi.yaml | ingestion | core | Hassan |
| ING-09 | 3.1 | Document ingestion SHALL be asynchronous: the producer publishes one message per document to a durable RabbitMQ queue and a pool of workers consumes it, so worker count is independent of the API process | measure | tests/integration/test_rabbitmq_pipeline.py | ingestion, rabbitmq | core | Hassan |
| ING-10 | 3.1 | Ingestion SHALL use manual ack, bounded prefetch, at-least-once delivery with idempotent upsert, a retry budget, and a dead-letter queue that records poison messages | fault | tests/fault_tolerance/test_poison_message.md | ingestion, rabbitmq | core | Hassan |
| ING-11 | 3.1 | Ingestion SHALL reject any file whose SHA-256 does not match its `data/manifest.csv` entry and SHALL log the rejection with both hashes | unit + fault | tests/unit/test_manifest_guard.py | ingestion | core | Hassan |
| ING-12 | 3.1 | Ingestion SHALL detect and redact PII and account identifiers before embedding, storing the redaction map locally and never embedding or logging raw values (ADR-0016) | unit + integration | tests/unit/test_pii_redaction.py | ingestion | core | Aaliyan |
| ING-13 | 3.1 | Ingestion SHALL support document replacement and deletion by `doc_id`: new chunks are upserted and stale chunks tombstoned or removed in one collection operation, without stopping queries | fault | tests/integration/test_document_lifecycle.py | ingestion, qdrant | core | Hassan |

## QRY - Online pipeline (assignment §3.2)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| QRY-01 | 3.2 | The system SHALL accept queries through a REST API and return the answer, a citation list and an `abstained` flag | integration | docs/spec/contracts/gateway.openapi.yaml | gateway | core | Hassan |
| QRY-02 | 3.2 | Query text SHALL be embedded by the same model version used at index time | integration | tests/integration/test_embedding_parity.py | embedding | core | Hassan |
| QRY-03 | 3.2 | Retrieval SHALL fetch top-k chunks from Qdrant with metadata filters and return scores plus payloads | integration | tests/integration/test_retrieval.py | retrieval | core | Hassan |
| QRY-04 | 3.2 | Prompts SHALL be built from retrieved context only, under a bounded token budget, with a recorded prompt template version | unit | tests/unit/test_prompt_builder.py | generation | core | Hassan |
| QRY-05 | 3.2 | Generation SHALL call the external LLM with explicit timeout and bounded retries and SHALL surface failures as structured errors, never as fabricated answers | fault | tests/fault_tolerance/test_llm_unavailable.md | generation | core | Hassan |
| QRY-06 | 3.2 | Every non-abstained answer SHALL cite `doc_id`, `title`, `page`, `section`, and every citation SHALL correspond to a retrieved chunk | integration | tests/integration/test_citations.py | generation | core | Hassan |
| QRY-07 | 3.2 | The system SHALL abstain when evidence is insufficient or out of scope, returning `abstained=true`, a reason code and no unsupported claims | integration + measure | tests/integration/test_abstention.py | generation | core | Hassan |
| QRY-08 | 3.2 | Each query SHALL record end-to-end duration, per-stage durations, retrieval statistics, token counts and error class | integration | docs/spec/observability.md | gateway, retrieval, generation | core | Hassan |
| QRY-09 | 3.2 | The gateway SHALL distribute requests across all healthy retrieval and generation replicas without sticky sessions | measure | loadtests/results/scale_r4_u50.csv | gateway | core | Hassan |
| QRY-10 | 3.2, 7.2 | Prompt assembly SHALL enforce a context budget capped at a configurable maximum utilisation of the model window (target ceiling documented as 80 percent, value config, effect measured) | unit + measure | tests/unit/test_context_budget.py | generation | core | Hassan |
| QRY-11 | 3.2, 7.2 | Query rewriting and multi-query expansion SHALL be available behind a config flag, default off, and measured as an experiment arm against the plain query baseline | measure | services/evaluation/results/eval_query_expansion.json | generation, evaluation | core | Aaliyan |

## DATA - Dataset requirements (assignment §4, §4.1)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| DATA-01 | 4 | The corpus SHALL be a single pinned snapshot with source URL, retrieval date, licence note and per-file SHA-256 recorded in `data/manifest.csv` | inspect + unit | data/manifest.csv | data | core | Aaliyan |
| DATA-02 | 4 | The corpus SHALL cover policy coverage, exclusions, eligibility and claim or dispute procedures across at least two banks or fintech issuers | inspect | data/manifest.csv | data | core | Aaliyan |
| DATA-03 | 4.1, 7.1 | The evaluation set SHALL contain at least 50 questions with manually verified reference answers and source `doc_id` plus `page`, meeting the §7.1 quotas, written for banking content (the §4.1 insurance samples are format examples only) | inspect + measure | data/eval/questions.jsonl | evaluation | core | Aaliyan |
| DATA-04 | 4.1 | Every evaluation and experiment result SHALL record corpus snapshot hash and evaluation-set version | inspect | services/evaluation/results/*.json | evaluation | core | Aaliyan |
| DATA-05 | 4 | Only redistributable documents SHALL be committed; restricted sources SHALL be fetched by URL plus checksum through `scripts/download_dataset.py` | inspect | data/raw/SOURCES.md | data | core | Aaliyan |
| DATA-06 | 4 | `data/manifest.csv` SHALL be the single source of documents (`url`, `bank`, `doc_type`, `title`, `retrieval_date`, `sha256`, `licence`) and the README SHALL state the snapshot date | inspect | data/manifest.csv, README.md | data | core | Aaliyan |

## SCALE - Containerization and scalability (assignment §5, §5.1)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| SCALE-01 | 5 | Ingestion SHALL scale through RabbitMQ consumer count, with no duplicate claim of the same document across workers | measure | loadtests/results/ingest_workers_{1,2,4}.csv | ingestion | core | Hassan |
| SCALE-02 | 5 | Embedding SHALL run as multiple replicas with no shared mutable state | measure | loadtests/results/scale_r{1,2,4}_u50.csv | embedding | core | Hassan |
| SCALE-03 | 5, 5.1 | Qdrant SHALL persist to a volume and SHALL run with sharding and replication configured and demonstrated (ADR-0003) | measure + demo | infra/qdrant/README.md | qdrant | core | Hassan |
| SCALE-04 | 5 | Retrieval SHALL run as multiple replicas and remain correct when any replica is removed | measure | loadtests/results/scale_r{1,2,4}_u50.csv | retrieval | core | Hassan |
| SCALE-05 | 5 | Generation SHALL run as multiple replicas and remain correct when any replica is removed | measure | loadtests/results/scale_r{1,2,4}_u50.csv | generation | core | Hassan |
| SCALE-06 | 5 | The API gateway SHALL load balance across replicas and SHALL itself be replicated | measure | loadtests/results/scale_r{1,2,4}_u50.csv | gateway | core | Aaliyan |
| SCALE-07 | 5 | Prometheus, Grafana, Loki and Promtail SHALL be deployable and restartable independently of the application services | demo | checks.md | infra | core | Aaliyan |
| SCALE-08 | 5 | Evaluation SHALL run with parallel workers and SHALL recover from per-question failure | measure | services/evaluation/results/eval_parallel.json | evaluation | core | Aaliyan |
| SCALE-09 | 5.1 | Any stateless service SHALL be scaled with one documented command (`docker compose up -d --scale <svc>=N`) without configuration edits | demo | README.md, checks.md | all services | core | Aaliyan |
| SCALE-10 | 5.1 | All inter-service calls SHALL define timeouts, bounded retries with backoff and a graceful degraded response | fault | tests/fault_tolerance/README.md | all services | core | Aaliyan |
| SCALE-11 | 5.1 | API keys SHALL be injected at runtime only; no key SHALL appear in images, compose files, logs or traces | inspect | checks.md, docs/evidence/log-samples.json | all services | core | Aaliyan |
| SCALE-12 | 5.1 | Compose SHALL define three profiles: `dev` (single Qdrant node, mock LLM), `cluster` (3 Qdrant nodes, replication factor 2), `live` (sized for the EC2 host) | inspect + demo | docker-compose.yml | infra | core | Aaliyan |
| SCALE-13 | 5.1 | The gateway SHALL terminate TLS, restrict CORS to the configured frontend origin, and enforce API key plus per-client rate limiting | integration | docs/spec/contracts/gateway.openapi.yaml | gateway | core | Hassan |
| SCALE-14 | 5.1 | Only the gateway (HTTPS) and Grafana (authenticated) SHALL be reachable publicly; Qdrant, Prometheus, Loki, RabbitMQ and internal services SHALL bind to the private network | inspect | docker-compose.yml, infra/nginx/nginx.conf | infra | core | Hassan |
| SCALE-15 | 5.1 | The live deployment SHALL fit the confirmed EC2 instance ceiling, and any measured ceiling below 100 users x 4 replicas SHALL be reported as the finding rather than extrapolated | measure | docs/evidence/capacity-ceiling.md | infra | core | Aaliyan |

## MON - Monitoring and metrics (assignment §6)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| MON-01 | 6 | Request throughput (requests/second) SHALL be exposed per service and endpoint | measure | docs/spec/observability.md | gateway, retrieval, generation | core | Hassan |
| MON-02 | 6 | End-to-end query latency SHALL be measured from gateway receipt to response | measure | docs/evidence/latency-percentiles.csv | gateway | core | Hassan |
| MON-03 | 6 | P50, P95 and P99 SHALL be derivable from histogram buckets and shown on a dashboard panel | measure | infra/grafana/dashboards/rag-overview.json | gateway | core | Hassan |
| MON-04 | 6 | Embedding, retrieval, guardrail and LLM stage latencies SHALL each be measured separately | measure | docs/spec/observability.md | embedding, retrieval, generation | core | Hassan |
| MON-05 | 6 | Error rate SHALL be exposed per service, labelled by error class, and alerted on | measure | infra/prometheus/rules/rag-alerts.yml | all services | core | Hassan |
| MON-06 | 6 | CPU and memory utilisation SHALL be collected per container | measure | infra/grafana/dashboards/rag-resources.json | infra | core | Aaliyan |
| MON-07 | 6 | Input and output token consumption SHALL be counted per request and per model | measure | infra/grafana/dashboards/rag-llm.json | generation | core | Hassan |
| MON-08 | 6 | Ingestion throughput (documents and chunks per second) and queue depth SHALL be exposed | measure | infra/grafana/dashboards/rag-ingestion.json | ingestion, rabbitmq | core | Aaliyan |
| MON-09 | 6 | Qdrant vector count, query latency and storage utilisation SHALL be exposed | measure | infra/grafana/dashboards/rag-qdrant.json | qdrant, retrieval | core | Aaliyan |
| MON-10 | 6 | Estimated LLM cost SHALL be derived from token counters and a per-model price table in config, labelled `estimated` | measure | docs/spec/observability.md | generation | core | Aaliyan |
| MON-11 | 6 | Prometheus SHALL scrape every service and retain data for the full experiment window | inspect | infra/prometheus/prometheus.yml | infra | core | Aaliyan |
| MON-12 | 6 | Grafana dashboards SHALL be provisioned from version-controlled JSON, with no manual UI-only panels | inspect | infra/grafana/provisioning/ | infra | core | Aaliyan |

## LOG - Centralized logging and alerts (assignment §6.1)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| LOG-01 | 6.1 | Logs SHALL be structured JSON matching `log-record.schema.json` with `timestamp`, `level`, `service`, `request_id`, `duration_ms`, `error`, `retrieved_doc_ids`, `llm_error`, `guardrail` | unit | docs/spec/contracts/log-record.schema.json | all services | core | Hassan |
| LOG-02 | 6.1 | A `request_id` SHALL be generated at the gateway, propagated through HTTP headers and RabbitMQ message headers, and returned in the response | integration | tests/integration/test_request_id.py | gateway, all services | core | Hassan |
| LOG-03 | 6.1 | Logs SHALL exclude credentials, API keys and raw customer text; a redaction filter SHALL enforce this and be unit tested | unit | tests/unit/test_log_redaction.py | all services | core | Hassan |
| LOG-04 | 6.1 | All container logs SHALL be shipped by Promtail to Loki and SHALL be queryable by `service` and `request_id` | demo | docs/evidence/loki-queries.md | infra | core | Aaliyan |
| LOG-05 | 6.1 | At least three alerts SHALL exist (high latency, high error rate, service unavailable); thresholds SHALL be TBD by measurement before being fixed in config | measure | infra/prometheus/rules/rag-alerts.yml | infra | core | Aaliyan |
| LOG-06 | 6.1 | Alert rules SHALL be version-controlled and loaded by Prometheus at start, not configured by hand | inspect | infra/prometheus/rules/ | infra | core | Aaliyan |

## EVAL - RAG evaluation (assignment §7, §7.1)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| EVAL-01 | 7 | An automated evaluation pipeline (Ragas) SHALL run the full evaluation set against the live API without manual steps | integration | services/evaluation/results/eval_baseline.json | evaluation | core | Aaliyan |
| EVAL-02 | 7 | The pipeline SHALL compute Answer Relevancy, Faithfulness, Context Precision, Context Recall and Answer Correctness | measure | services/evaluation/results/eval_baseline.json | evaluation | core | Aaliyan |
| EVAL-03 | 7 | Latency SHALL come from application instrumentation, not from the evaluation framework | measure | docs/evidence/latency-percentiles.csv | gateway | core | Hassan |
| EVAL-04 | 7.1 | Correct abstention SHALL be scored separately for the unanswerable and irrelevant categories | measure | services/evaluation/results/abstention.json | evaluation | core | Aaliyan |
| EVAL-05 | 7 | Each run SHALL persist per-question scores plus config, corpus hash, eval-set version and timestamp | inspect | services/evaluation/results/*.json | evaluation | core | Aaliyan |
| EVAL-06 | 7 | Evaluation SHALL be runnable by one documented command and from CI | demo | Makefile, .github/workflows/ | evaluation | core | Hassan |
| EVAL-07 | 7.2 | The Ragas judge SHALL use a different provider or model from generation, configurable by environment variable | inspect | docs/adr/ADR-0013-evaluation-judge.md | evaluation | core | Hassan |
| EVAL-08 | 7.2 | Evaluation runs SHALL be resumable per question and capped to the verified provider quota, since the free tier cannot finish a full grid in one session | integration | services/evaluation/results/eval_parallel.json | evaluation | core | Aaliyan |
| EVAL-09 | 7 | Noise sensitivity SHALL be computed alongside the assignment metrics, so irrelevant retrieved context that pollutes an answer is visible rather than hidden inside faithfulness | measure | services/evaluation/results/eval_baseline.json | evaluation | core | Aaliyan |

## EXP - Experimental evaluation (assignment §7.2)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| EXP-01 | 7.2 | At least three parameters SHALL be varied: chunk size (256/512/1024), overlap (0/10/20%), top-k (3/5/10), and one of embedding model, LLM, or reranking on/off, with the grid capped to the verified quota | inspect | docs/plan/experiments.md | data, retrieval | core | Aaliyan |
| EXP-02 | 7.2 | Every config SHALL be indexed into its own Qdrant collection and run through the full evaluation set | measure | services/evaluation/results/eval_<config>.json | evaluation | core | Aaliyan |
| EXP-03 | 7.2 | Results SHALL report trade-offs in quality, latency, resource consumption and cost, using measured values only | inspect | docs/report/technical-report.md | evaluation | core | Aaliyan |
| EXP-04 | 7.2 | Each config SHALL be reproducible from one committed config ID (collection, chunking, top-k, model versions) | inspect | docs/plan/experiments.md | ingestion, retrieval | core | Hassan |

## LOAD - Load testing and scalability (assignment §8)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| LOAD-01 | 8 | Load tests (k6 or Locust) SHALL cover 1, 10, 25, 50 and 100 concurrent users | measure | loadtests/results/ | loadtests | core | Aaliyan |
| LOAD-02 | 8 | Each workload SHALL run at 1, 2 and 4 replicas of the scaled service | measure | loadtests/results/ | loadtests | core | Aaliyan |
| LOAD-03 | 8 | Each run SHALL record throughput, average and P95 latency, error rate, CPU, memory, bottleneck and scaling delta | measure | loadtests/results/summary.csv | loadtests | core | Aaliyan |
| LOAD-04 | 8 | Comparative graphs SHALL be generated from measured CSVs, never from illustrative numbers | inspect | docs/report/figures/ | loadtests | core | Aaliyan |
| LOAD-05 | 8 | A simulated OpenAI-compatible LLM endpoint SHALL exist for infrastructure testing, and its results SHALL be reported separately from real end-to-end RAG results | inspect | loadtests/mock_llm/README.md | loadtests | core | Hassan |
| LOAD-06 | 8 | External LLM rate limits SHALL be recorded per provider, organisation and project, sourced only from provider consoles or official documentation with a retrieval date | measure | docs/spec/llm-limits.md | generation | core | Aaliyan |
| LOAD-07 | 8 | Every results file SHALL record host spec, compose profile, replica count, mock or real LLM mode, corpus hash and eval-set version | inspect | loadtests/results/*.csv | loadtests | core | Aaliyan |
| LOAD-08 | 8 | Real-LLM load runs SHALL be limited to 1 and 10 users with bounded request counts; the 25, 50, 100 user and 1, 2, 4 replica sweeps SHALL run against the mock LLM and be labelled as such | inspect | docs/spec/llm-limits.md, loadtests/results/ | loadtests | core | Aaliyan |

## REL - Reliability and fault tolerance (assignment §9)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| REL-01 | 9 | When an embedding replica fails, requests SHALL reach a healthy replica with no failed user request | fault | tests/fault_tolerance/test_embedding_replica_down.md | gateway, embedding | core | Hassan |
| REL-02 | 9 | When a Qdrant node fails, the system SHALL continue where replication and consistency permit, and the test SHALL record which operations still work (search, upsert, collection change) instead of assuming | fault | tests/fault_tolerance/test_qdrant_node_down.md | qdrant, retrieval | core | Hassan |
| REL-03 | 9 | When the LLM provider is unavailable, the service SHALL apply the failover chain (retry, second provider, structured error) and never fabricate an answer | fault | tests/fault_tolerance/test_llm_unavailable.md | generation | core | Hassan |
| REL-04 | 9 | When an invalid document is uploaded, ingestion SHALL log the failure and continue serving | fault | tests/fault_tolerance/test_invalid_document.md | ingestion | core | Hassan |
| REL-05 | 9 | When a duplicate document is uploaded, no second copy of its chunks SHALL be indexed | fault | tests/fault_tolerance/test_duplicate_document.md | ingestion, qdrant | core | Hassan |
| REL-06 | 9 | Under high concurrent load the system SHALL load balance or apply controlled backpressure (429 with `Retry-After`), never collapse into unhandled 5xx | fault | tests/fault_tolerance/test_high_load.md | gateway | core | Aaliyan |
| REL-07 | 9 | When relevant context is unavailable, the system SHALL abstain rather than answer without support | fault | tests/fault_tolerance/test_no_context_abstain.md | generation | core | Hassan |

## SUB - Submission requirements (assignment §10)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| SUB-01 | 10 | The repository SHALL contain complete source, architecture diagram, Dockerfiles and Compose configuration | inspect | README.md, docs/spec/architecture.md | repo | core | Aaliyan |
| SUB-02 | 10 | The README SHALL document installation, deployment, API usage, the dataset snapshot and the evaluation questions with reference answers | inspect | README.md | repo | core | Hassan |
| SUB-03 | 10 | Grafana dashboards, monitoring and centralized logging SHALL be reachable at a live authenticated URL | demo | checks.md | infra | core | Aaliyan |
| SUB-04 | 10 | Load-test scripts and results plus evaluation scripts and results SHALL be committed | inspect | loadtests/, services/evaluation/ | repo | core | Aaliyan |
| SUB-05 | 10 | A technical report SHALL discuss architecture, experiments, bottlenecks, limitations and improvements | inspect | docs/report/technical-report.md | repo | core | Aaliyan |
| SUB-06 | 10 | A live demonstration SHALL be rehearsable end to end from a clean checkout | demo | checks.md | repo | core | Hassan |
| SUB-07 | 10 | Deployment SHALL succeed with `docker compose up --build -d` after documented prerequisites | demo | checks.md | infra | core | Aaliyan |
| SUB-08 | 10 | The public gateway SHALL be served over HTTPS at a documented URL, with Grafana authenticated behind the same domain or a second host | inspect | docs/spec/deployment.md | infra | core | Aaliyan |
| SUB-09 | 10 | An AWS budget alert SHALL be configured on the free-plan account and its configuration exported as evidence | inspect | docs/evidence/aws-budget-alert.md | infra | core | Aaliyan |
| SUB-10 | 10 | The architecture diagram SHALL be committed as Mermaid source plus a rendered SVG | inspect | docs/spec/architecture.md, docs/report/figures/architecture.svg | repo | core | Hassan |
| SUB-11 | 10 | Repo conventions SHALL be enforced: no emoji, icons as inline SVG, no em dashes in documentation or user-facing copy, ASCII punctuation in code | inspect | docs/spec/conventions.md | repo | core | Aaliyan |

## GRD - Guardrails (owner extension)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| GRD-01 | 3.2 | Input rails (NeMo Guardrails) SHALL screen each query for prompt injection, unsafe content and off-domain requests before retrieval | integration | services/generation/rails/ | generation | core | Hassan |
| GRD-02 | 3.2 | Output rails SHALL verify that the answer is grounded in retrieved context and SHALL block or replace ungrounded output with an abstention | integration | tests/integration/test_output_rail.py | generation | core | Hassan |
| GRD-03 | 3.2 | Guardrail decisions SHALL be logged and counted per rail, with their latency contribution measured | measure | infra/grafana/dashboards/rag-guardrails.json | generation | core | Hassan |
| GRD-04 | 3.2 | Rail failure policy SHALL be explicit in config: unsafe content fails closed, unavailable rail fails open with abstention, and the behaviour is asserted by tests | fault | tests/fault_tolerance/test_guardrail_down.md | generation | core | Hassan |
| GRD-05 | 3.2 | Rail configuration (Colang flows, config YAML, model choice) SHALL be version-controlled and its version exposed in responses and logs | inspect | services/generation/rails/config.yml | generation | core | Aaliyan |
| GRD-06 | 3.2 | Any text leaving the system boundary for an external provider SHALL pass an egress redaction check, and a blocked egress SHALL return a typed error rather than sending raw content | unit + integration | tests/unit/test_egress_redaction.py | generation | core | Hassan |

## FE - Frontend (owner extension, not graded)

| ID | § | Requirement (SHALL) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| FE-01 | 10 | A minimal frontend SHALL be deployed and call only the gateway over HTTPS | demo | docs/spec/deployment.md | frontend | core | Aaliyan |
| FE-02 | 10 | The frontend SHALL hold no secrets; it SHALL use only public configuration and gateway-issued credentials with rate limiting | inspect | .env.example | frontend | core | Aaliyan |
| FE-03 | 10 | The UI SHALL be responsive, keyboard accessible and WCAG 2.1 AA contrast compliant, with inline SVG icons, no emoji and no icon fonts | inspect + demo | frontend/README.md | frontend | core | Aaliyan |
| FE-04 | 10 | The UI SHALL render citations, per-stage latency and the abstention state, and SHALL never render placeholder or fabricated answers | integration | tests/integration/test_frontend_states.md | frontend | core | Aaliyan |
| FE-05 | 10 | Frontend deployment SHALL be reproducible from the repo (build command, environment contract, rollback note) | inspect | docs/spec/deployment.md | frontend | core | Aaliyan |

## BON - Bonus features (assignment §11), backlog only

| ID | § | Requirement (SHALL, if approved) | Verification | Evidence artifact | Owning service | Pri | Owner |
|---|---|---|---|---|---|---|---|
| BON-01 | 11 | Redis caching (embedding, retrieval or semantic) MAY be added with measured hit rate and latency delta | measure | docs/adr/ADR-0010-caching.md | gateway | bonus | Aaliyan |
| BON-02 | 11 | Hybrid dense plus sparse retrieval and/or a reranker MAY be added and measured against the dense baseline | measure | services/evaluation/results/eval_rerank.json | retrieval | bonus | Hassan |
| BON-04 | 11 | A Kubernetes deployment with horizontal pod autoscaling MAY be provided | demo | infra/k8s/ | infra | bonus | Aaliyan |
| BON-05 | 11 | Distributed tracing with OpenTelemetry and Grafana Tempo MAY be added | demo | infra/tempo/ | all services | bonus | Hassan |
| BON-06 | 11 | CI/CD with automated RAG evaluation and regression detection MAY be added | integration | .github/workflows/eval.yml | repo | bonus | Aaliyan |
| BON-07 | 11 | Document versioning and incremental re-indexing MAY be added | integration | tests/integration/test_doc_versioning.py | ingestion | bonus | Hassan |

## Ownership split

| Person | Focus | Count |
|---|---|---|
| Hassan | Core service engineering: ingestion, RabbitMQ pipeline, chunking and lineage, embedding parity, retrieval, generation, citations, abstention, guardrails runtime, Qdrant topology, gateway policy, service instrumentation | 64 |
| Aaliyan | Platform and evidence: containers, compose profiles, TLS and exposure, secrets, privacy and PII redaction patterns, monitoring and logging infrastructure, dataset and manifest, evaluation pipeline, load tests, frontend, report | 64 |

Cross-review rule: every PR is reviewed by the other person against the requirement IDs listed in the
PR body. Ownership means primary author, not sole reviewer.

## Ambiguities

Q-01 to Q-05 are resolved and recorded as ADR-0002 to ADR-0013 plus assumptions A-01 to A-16 in
`docs/spec/assumptions.md`. Remaining unknowns are measurement values, not scope: alert thresholds,
capacity ceiling, provider quotas, and evaluation scores. All are marked TBD by measurement.

## Requirement count verification

| Prefix | Count |
|---|---|
| ARCH | 9 |
| ING | 13 |
| QRY | 11 |
| DATA | 6 |
| SCALE | 15 |
| MON | 12 |
| LOG | 6 |
| EVAL | 9 |
| EXP | 4 |
| LOAD | 8 |
| REL | 7 |
| SUB | 11 |
| GRD | 6 |
| FE | 5 |
| BON | 6 |
| **Total** | **128** (122 core, 6 bonus) |
