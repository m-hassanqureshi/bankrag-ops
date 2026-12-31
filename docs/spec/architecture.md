# Architecture

Scope: banking and fintech policy Q&A over a pinned document snapshot (ADR-0002). Two
independently deployable pipelines share one Qdrant store. Decisions referenced here live in
`docs/adr/`.

## 1. Component inventory

| Component | Port | Kind | State | Replicas | Covers |
|---|---|---|---|---|---|
| nginx | 443, 80 | edge proxy, TLS, CORS, rate limit | stateless | 1 (optionally 2 with a shared cert and a second IP) | SCALE-13, SCALE-14 |
| gateway | 8080 | FastAPI, public API, orchestration | stateless | 1 to 4 | QRY-01, QRY-09, SCALE-06 |
| ingestion | 8081 | FastAPI producer plus worker consumers | stateless API, durable state in Qdrant and RabbitMQ | 1 API, N workers | ING-01 to ING-11 |
| embedding | 8082 | local model server, BAAI/bge-small-en-v1.5 | stateless, model file baked or mounted at build | 1 to 4 | ARCH-02, SCALE-02 |
| retrieval | 8083 | Qdrant client, top-k plus filters | stateless | 1 to 4 | QRY-03, SCALE-04 |
| generation | 8084 | prompt build, NeMo Guardrails, provider failover | stateless | 1 to 4 | QRY-04 to QRY-07, GRD-01 to GRD-05 |
| evaluation | 8085 | Ragas runner, resumable per question | stateless, results on volume | 1, parallel workers inside | EVAL-01 to EVAL-08 |
| RabbitMQ | 5672, 15672 | broker, durable queues and DLQ | stateful, volume | 1 (quorum queue study is out of scope) | ING-09, ING-10 |
| Qdrant | 6333, 6334 | vector store | stateful, volume | 1 node dev, 3 nodes cluster | SCALE-03 |
| Prometheus | 9090 | metrics scrape and rules | stateful, volume | 1 | MON-11, LOG-06 |
| Grafana | 3000 | dashboards | stateless plus provisioned config | 1 | MON-12 |
| Loki | 3100 | log store | stateful, volume | 1 | LOG-04 |
| Promtail | none | log shipper | stateless agent | 1 per host | LOG-04 |
| mock LLM | 8090 | OpenAI compatible stub for load tests | stateless | 1 | LOAD-05 |
| frontend | Vercel | Next.js, public | stateless, external | 1 | FE-01 to FE-05 |

## 2. Diagram

```mermaid
flowchart LR
  subgraph edge["Trust boundary: public"]
    nginx["nginx<br/>TLS, CORS, rate limit"]
    graf["Grafana<br/>authenticated"]
    fe["frontend on Vercel"]
  end

  subgraph app["Trust boundary: application network"]
    gw["gateway :8080"]
    ing["ingestion API :8081"]
    wrk["ingestion workers<br/>N consumers"]
    emb["embedding :8082"]
    ret["retrieval :8083"]
    gen["generation :8084<br/>NeMo Guardrails"]
    ev["evaluation :8085"]
    mq["RabbitMQ"]
    mock["mock LLM :8090<br/>loadtest profile"]
  end

  subgraph state["Trust boundary: private state"]
    qd[("Qdrant<br/>dev: 1 node<br/>cluster: 3 nodes")]
    prom["Prometheus"]
    loki["Loki"]
  end

  subgraph ext["External"]
    groq["Groq API"]
    gem["Gemini API"]
    judge["Judge provider"]
  end

  docs["data/raw + manifest.csv"] --> download["scripts/download_dataset.py"]
  download --> ing
  ing -->|"document.requested.v1"| mq
  mq --> wrk
  wrk --> emb
  wrk --> qd
  wrk -->|"document.indexed / failed"| mq

  fe -->|"HTTPS"| nginx
  nginx --> gw
  gw --> emb
  gw --> ret
  gw --> gen
  ret --> qd
  gen -->|"primary"| groq
  gen -->|"fallback"| gem
  ev --> gw
  ev -->|"judge calls"| judge
  gen -.->|"loadtest only"| mock

  gw --> prom
  ret --> prom
  gen --> prom
  emb --> prom
  ing --> prom
  wrk --> prom
  prom --> graf
  prom --> loki
  prom --> loki
  loki --> graf
```

## 3. Offline pipeline

| Step | Actor | Contract | Requirement |
|---|---|---|---|
| 1. Snapshot fetch | `scripts/download_dataset.py` | `data/manifest.csv`, SHA-256 verified | DATA-01, DATA-05, DATA-06 |
| 2. Job submit | operator or gateway | `POST /v1/documents`, returns `job_id` | ING-08 |
| 3. Hash guard | ingestion API | hash mismatch rejects the file before publish | ING-11 |
| 4. Publish | ingestion API | `document.requested.v1` to durable queue, `dedupe_key = sha256` | ARCH-09, ING-09 |
| 5. Parse and clean | worker | recorded `parser_version` | ING-01 |
| 6. Chunk | worker | section-aware, configured size and overlap | ING-02, ADR-0007 |
| 7. Embed | worker to embedding service | `POST /v1/embeddings`, batch | ING-03, ARCH-02 |
| 8. Upsert | worker to Qdrant | idempotent upsert keyed on `content_hash` | ING-04, ING-06 |
| 9. Report | worker | `document.indexed.v1` or `document.failed.v1` | ING-07, ING-10 |

Offline isolation: workers hold no state the online path needs, and Qdrant writes are upserts into a
collection the query path only reads. Ingestion cannot block a query except through Qdrant resource
contention, which is measured, not assumed (ARCH-05, REL-02).

Change-driven orchestration: `scripts/ragops_pipeline.py` detects manifest SHA-256 changes against
`.ragops/state.json`, runs pending `ingest`, `evaluate`, and `deploy` stages, gates deployment on the
frozen evaluation summary, and prunes removed documents through the ingestion delete endpoint.
Stage state advances only after success so failed runs resume at the failed stage. `--plan`,
`--steps`, and `--force` provide flexible execution; ADR-0026 records the decision.

## 4. Online pipeline

| Step | Actor | Failure behaviour | Requirement |
|---|---|---|---|
| 1. TLS and origin check | nginx | 403 on origin mismatch, 429 on rate limit | SCALE-13 |
| 2. Request id | gateway | generated if absent, echoed in response | LOG-02 |
| 3. Input rail | generation (called by gateway) | unsafe: 200 with abstention, closed; rail down: abstain, fail open | GRD-01, GRD-04 |
| 4. Embed query | embedding | retry then 502, replica failover | QRY-02, REL-01 |
| 5. Retrieve | retrieval to Qdrant | retry, then 503 degraded, never empty context silently | QRY-03, REL-02 |
| 6. Gate on evidence | gateway | no chunk above threshold: abstain, `NO_CONTEXT` or `LOW_SCORE` | QRY-07 |
| 7. Prompt | generation | fixed template version, token budget enforced | QRY-04 |
| 8. Generate | generation to provider chain | timeout, 2 retries, backoff plus jitter, second provider, then structured error | QRY-05, REL-03, ADR-0005 |
| 9. Output rail | generation | ungrounded claims: replace with abstention | GRD-02 |
| 10. Respond | gateway | answer, citations, timings, tokens, `abstained` | QRY-01, QRY-06 |

## 5. Scaling model

| Service | Stateless | Scaling mechanism | Blocker on a single host |
|---|---|---|---|
| gateway | yes | `--scale gateway=N`, nginx upstream | CPU and connection count |
| retrieval | yes | `--scale retrieval=N` | Qdrant latency becomes the bottleneck |
| generation | yes | `--scale generation=N` | Provider quota, not CPU |
| embedding | yes | `--scale embedding=N` | CPU cores, one model per container |
| ingestion workers | yes | consumer count on one queue | Parse and embed CPU |
| evaluation | yes | worker pool inside the container | Judge provider quota |
| Qdrant | no | shards and replicas, cluster profile | RAM |
| RabbitMQ | no | single node in scope | disk and memory |
| Prometheus, Grafana, Loki | mixed | independent stack, restartable alone | disk |

Key consequence, stated as a requirement rather than an assumption: extra generation replicas do
not raise LLM throughput because limits are per organisation and per project (ADR-0005, LOAD-06).

## 6. Failure modes

| Failure | Detection | Behaviour | Requirement |
|---|---|---|---|
| Embedding replica dies | health check fails, 5xx share rises | nginx and gateway route to healthy replicas, no failed user request | REL-01 |
| Qdrant node dies (cluster) | node health, collection status | search continues within replication factor, collection changes blocked until quorum; exact observed behaviour recorded by the test | REL-02 |
| Qdrant unavailable entirely | health check, timeouts | 503 with typed error, `abstained=false`, no fabricated answer | QRY-05, REL-02 |
| LLM provider 429 | status code, `Retry-After` | wait `Retry-After`, retry within budget, then fall back | QRY-05, LOAD-06 |
| LLM provider down | timeouts, 5xx | 2 retries with jitter, second provider, then typed error | REL-03 |
| Provider chain exhausted | circuit breaker open | `PROVIDER_UNAVAILABLE`, HTTP 503 or 200 abstention per config | GRD-04 |
| Invalid document | parser exception | isolated, `document.failed.v1`, ingestion keeps consuming | ING-07, REL-04 |
| Duplicate document | `dedupe_key` / `content_hash` exists | skipped, reported as duplicate, no second copy | ING-06, REL-05 |
| Poison message | retry budget exceeded | dead letter with headers and error, ingestion continues | ING-10 |
| Queue backlog | queue depth metric | backpressure visible, ingestion throughput reported | MON-08, REL-06 |
| High concurrent load | latency and queue depth | rate limit with `Retry-After`, controlled 429, no unhandled 5xx | REL-06 |
| Guardrail model fails | rail timeout | unsafe path closed, availability path abstains | GRD-04 |
| Grafana or Loki down | health | application keeps serving, monitoring stack restarts independently | SCALE-07 |

## 7. Trust boundaries and secrets

| Boundary | Inside | Outside | Controls |
|---|---|---|---|
| Public edge | frontend (Vercel), Grafana login page | internet | TLS only, CORS allowlist, API key, per-client rate limit, Grafana authentication |
| Application network | gateway, services, RabbitMQ, mock LLM | public edge | no published ports except through nginx, service-to-service HTTP on the internal network |
| Private state | Qdrant, Prometheus, Loki volumes | application network | no host port publication, no credentials in compose files |
| Provider boundary | Groq, Gemini, judge | generation, evaluation | keys from env, TLS, request logging that excludes prompts and keys |
| Build boundary | images, CI | registry | `.env` never copied, `gitleaks` in CI, `.dockerignore` covers `.env` |

Secrets handling: `.env` on the host only; `.env.example` holds empty placeholders; keys are read
through Pydantic settings; logs run through a redaction filter (LOG-03); images carry no secrets
(ARCH-06, SCALE-11); rotation is manual and documented in `docs/spec/deployment.md`.

## 8. Compose profiles

| Profile | Qdrant | LLM | Intended use | Requirement |
|---|---|---|---|---|
| `dev` | 1 node | mock by default, real when key present | local development and unit runs | SCALE-12 |
| `cluster` | 3 nodes, replication factor 2 | real | replication and sharding demonstration, REL-02 | SCALE-03 |
| `live` | 1 node (or cluster if RAM allows, recorded) | real | EC2 deployment | ADR-0011, SCALE-15 |
| `loadtest` | inherits | mock | 25, 50, 100 user and replica sweeps | LOAD-08 |

## 9. Open architectural questions

| ID | Question | Owner | Blocks |
|---|---|---|---|
| AQ-01 | Exact EC2 instance type and whether the cluster profile fits its RAM | owner | SCALE-15, `live` sizing |
| AQ-02 | Local dev host specs, and therefore which host runs the official load tests | owner | LOAD-07 comparability |
| AQ-03 | Whether Qdrant gRPC or REST is used from retrieval, and the resulting latency difference | Hassan | QRY-03 tuning |
| AQ-04 | Rail model choice and its CPU cost on the target host | Hassan | GRD-03 latency budget |
| AQ-05 | Judge provider account, separate from generation | owner | EVAL-08 quota pool |

All numeric thresholds in this document are absent on purpose. They are set after the first
measurement run and recorded in `docs/spec/observability.md` and the ADRs.
