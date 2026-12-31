# Deployment

Covers ARCH-06, ARCH-07, SCALE-12 to SCALE-15, SUB-03, SUB-07, SUB-08, SUB-09, FE-05.
Decisions: ADR-0008 (edge), ADR-0011 (targets), ADR-0014 (frontend).

## 1. Prerequisites

| Item | Requirement | Notes |
|---|---|---|
| Docker Engine 24 or newer with Compose v2 | hard | `docker compose version` must succeed |
| 4 GB RAM minimum for `dev`, 8 GB for `live`, more for `cluster` | hard | measured ceiling recorded in `docs/evidence/capacity-ceiling.md` |
| Outbound HTTPS to the LLM providers | hard | blocked egress breaks generation |
| Host with a public IPv4 and a domain or a TLS certificate path | for `live` | certificate is host configuration, never committed |
| Provider API keys | hard | `GROQ_API_KEY`, `GEMINI_API_KEY`, judge key |
| AWS account on free plan | `live` | credit and time limit recorded as a risk |

## 2. Profiles

| Profile | Command | Qdrant | LLM | Use |
|---|---|---|---|---|
| default | `docker compose up --build -d` | 1 node | mock unless keys are set | smoke demo, gate checks |
| `dev` | `docker compose --profile dev up --build -d` | 1 node | mock or real | local iteration |
| `cluster` | `docker compose --profile cluster up -d` | 3 nodes, replication factor 2 | real | replication and sharding demo |
| `loadtest` | `docker compose --profile loadtest up -d` | inherits | mock | 25, 50, 100 user and replica sweeps |
| `live` | `docker compose --profile live up --build -d` | 1 node or cluster if RAM permits | real | EC2 deployment |

`docker compose up --build -d` with no profile must reach all healthy, because ARCH-07 and SUB-07
require exactly that command.

## 3. Environment contract

`.env.example` is the source of keys. Empty values only.

| Key | Owner | Required | Secret |
|---|---|---|---|
| `APP_ENV` | all | yes | no |
| `LOG_LEVEL` | all | yes | no |
| `GATEWAY_API_KEY` | gateway | yes | yes |
| `GATEWAY_CORS_ORIGINS` | gateway | yes | no |
| `GATEWAY_RATE_LIMIT_*` | gateway | yes | no |
| `EMBEDDING_MODEL`, `EMBEDDING_REVISION`, `EMBEDDING_VERSION` | embedding | yes | no |
| `EMBEDDING_BATCH_SIZE`, `EMBEDDING_THREADS` | embedding | yes | no |
| `QDRANT_URL`, `QDRANT_API_KEY`, `QDRANT_COLLECTION`, `QDRANT_SHARD_NUMBER`, `QDRANT_REPLICATION_FACTOR` | retrieval, ingestion | yes | key only |
| `RABBITMQ_URL`, `RABBITMQ_QUEUE`, `RABBITMQ_PREFETCH` | ingestion | yes | url includes password |
| `RETRIEVAL_TOP_K`, `RETRIEVAL_SCORE_THRESHOLD` | retrieval | yes | no |
| `LLM_PROVIDER_ORDER`, `LLM_TIMEOUT_S`, `LLM_MAX_RETRIES`, `LLM_BACKOFF_*` | generation | yes | no |
| `GROQ_API_KEY`, `GROQ_MODEL`, `GROQ_MODELS` | generation | yes | key; MODELS is a comma list for quota fallback |
| `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_MODELS` | generation | yes | key; MODELS is a comma list for quota fallback |
| `GUARDRAIL_ENABLED`, `GUARDRAIL_RAIL_MODEL`, `GUARDRAIL_VERSION` | generation | yes | no |
| `GUARDRAIL_EGRESS_REDACTION` | generation | yes | no |
| `CONTEXT_BUDGET_UTILIZATION_MAX` | generation | yes | no |
| `QUERY_EXPANSION_ENABLED` | generation | yes | no |
| `PII_PATTERN_VERSION`, `PII_NER_MODEL`, `PII_REDACTION_SALT` | ingestion, generation | yes | salt only |
| `EVAL_JUDGE_PROVIDER`, `EVAL_JUDGE_MODEL`, `EVAL_QUESTIONS_PER_RUN` | evaluation | yes | no |
| `GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD` | grafana | yes | password |
| `MOCK_LLM_PORT`, `MOCK_LLM_LATENCY_MS` | mock LLM | loadtest only | no |

Rules: no secret in a compose file, no secret in an image layer, `.dockerignore` excludes `.env`,
logs never print a key (LOG-03, SCALE-11).

## 4. Exposure matrix

| Service | Public | Control |
|---|---|---|
| nginx gateway | yes | TLS, API key, rate limit, CORS allowlist |
| Grafana | yes | authentication, no anonymous access |
| Qdrant | no | internal network only |
| RabbitMQ | no | internal, management UI not published |
| Prometheus, Loki, Promtail | no | internal |
| gateway, ingestion, embedding, retrieval, generation, evaluation | no | internal, reachable only from nginx and peers |
| frontend | yes (Vercel) | static, gateway only, public key with rate limit |

Docker network: one internal bridge network for the application and one for the monitoring stack,
both `internal: true` except the nginx egress network. Verified by `docker compose config` plus a
connectivity check recorded in `checks.md` (SCALE-14).

## 5. TLS

| Item | Detail |
|---|---|
| Terminator | nginx |
| Certificate source | host provided, path mounted read only, never committed |
| Redirect | port 80 redirects to 443 |
| HSTS | enabled only after the certificate is stable |
| Verification | `curl -sS -o /dev/null -w "%{http_code}" https://$GATEWAY_HOST/health` returns 200 |

## 6. Frontend deployment

| Item | Detail |
|---|---|
| Host | Vercel, free tier |
| Build | `npm ci && npm run build`, output per Next.js config |
| Environment | `NEXT_PUBLIC_GATEWAY_URL` only; no secret keys (FE-02) |
| CORS | gateway allowlist includes the Vercel production origin and one preview origin |
| Rollback | redeploy the previous Vercel deployment, documented in the README |
| Verification | query from the deployed UI returns an answer with citations, and an unanswerable question returns the abstention state |

## 7. AWS budget guard

| Item | Detail |
|---|---|
| Budget alert | configured on the account, threshold set to the free-plan credit limit once known |
| Evidence | `docs/evidence/aws-budget-alert.md` with the configuration screenshot or export |
| Risk | credit exhaustion or expiry stops the live demo (ADR-0011) |
| Mitigation | record the demo, export dashboards as JSON and images, commit results and report before the deadline |

## 8. Bring-up sequence

1. `cp .env.example .env` and fill values.
2. `docker compose up --build -d`.
3. `docker compose ps` shows every service healthy.
4. `curl -s localhost:8080/health` returns 200 with dependency status.
5. Ingest one document: `POST /v1/ingest` with a manifest row, poll `GET /v1/ingest/jobs/{job_id}`.
6. Query: `POST /v1/query` with a question that the corpus answers, expect citations.
7. Query an unanswerable question, expect `abstained=true`.
8. Open Grafana, confirm the overview dashboard has live series.
9. Run `make fault-test` and `make load-smoke` if the profile supports it.

Failure of step 3 or 4 blocks the gate. The exact output of steps 3 and 4 belongs in `checks.md`.

## 9. Rollback

| Change | Rollback |
|---|---|
| Application image | `docker compose up -d` with the previous tag from `main` |
| Compose profile | start the previous profile, volumes are preserved |
| Qdrant collection schema | rebuild the collection from `data/manifest.csv`; cost is full re-index |
| Frontend | redeploy previous Vercel deployment |
| Alert rules | revert the rules commit, Prometheus reloads on restart |

## 10. Change-driven RAGOps promotion

`python scripts/ragops_pipeline.py --plan` compares `data/manifest.csv` with `.ragops/state.json`
and prints pending stages. The same command without `--plan` runs `ingest`, `evaluate`, and
`deploy`, or the subset passed to `--steps`. Ingest submits changed rows and deletes removed rows.
Evaluate starts the frozen evaluation and enforces citation-hit and abstention thresholds. Deploy
runs `RAGOPS_DEPLOY_COMMAND` only after the current fingerprint passed evaluation. A missing deploy
command is reported as skipped and does not advance deploy state.

`.github/workflows/ragops.yml` runs pipeline tests and a plan on manifest, service, or workflow
changes, with optional live execution when `RAGOPS_GATEWAY_URL`, `GATEWAY_API_KEY`, and
`RAGOPS_EVAL_URL` secrets exist. The public evaluation base is
`https://bankrag-frontend.vercel.app/v1/evals`; the gateway forwards it to the private evaluation
service under `/v1/runs` with API key authentication. `.github/workflows/deploy.yml` is a manual
`production` environment workflow over SSH to `/opt/bankrag-ops`; configure `EC2_HOST`,
`EC2_USER`, and `EC2_SSH_KEY`.

## 11. Open items

| ID | Item | Owner |
|---|---|---|
| AQ-01 | Exact EC2 instance type and region | owner |
| AQ-06 | Domain name and certificate source for HTTPS | owner |
| AQ-07 | Vercel project and origin URL | owner |
| AQ-08 | AWS free-plan credit and expiry values | owner |
| AQ-09 | Browser key rotation versus a compile-time public env var: either fetch the key at runtime or accept key rotation requiring a redeploy | Aaliyan |
| AQ-10 | Guardrail rail calls draw on the same free-tier LLM quota as generation; no requirement budgets them yet | Hassan |
