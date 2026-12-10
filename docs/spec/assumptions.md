# Assumptions and Open Questions

Rule: an assumption is written here and work continues; an open question is a blocker and work
stops. Nothing else in the spec set may depend on an unwritten assumption.

Status: Q-01 to Q-05 were answered by the project owner on 2026-12-10. Each answer is now an ADR.
Items the owner marked PROVISIONAL or UNVERIFIED are flagged here and must not be presented as fact.

## Resolved questions

| ID | Question | Answer | Recorded in |
|---|---|---|---|
| Q-01 | Domain: insurance per assignment §4, or banking per brief | Banking and fintech policy corpus. Instructor confirmed any dataset is acceptable; §4 is a candidate, not a mandate | ADR-0002, `docs/spec/instructor-confirmation.md` |
| Q-02 | Is there an instructor-approved dataset snapshot | No shared snapshot. We freeze our own: `data/manifest.csv` plus `scripts/download_dataset.py`, hash verified, ingestion refuses mismatches | ADR-0002, DATA-01, DATA-06, ING-11 |
| Q-03 | Qdrant topology inside Compose | Three profiles: `dev` single node, `cluster` 3 nodes with replication factor 2, `live` sized for the host. Two nodes only as a documented fallback because Raft needs a majority | ADR-0003 |
| Q-04 | LLM provider, limits, budget | Groq primary, Gemini fallback, provider interface with ordered failover and circuit breaker. Rate limits are per organisation and per project, not per replica. Real-LLM load runs limited to 1 and 10 users | ADR-0005, ADR-0013, LOAD-06, LOAD-08 |
| Q-05 | Hardware and deployment target | One EC2 instance, free-plan eligible, at most m7i-flex.large (about 2 vCPU, 8 GiB), exact type pending. Local host specs provisional. Ceiling below 100 users x 4 replicas is a valid finding | ADR-0011, SCALE-15 |

## Assumptions

| ID | Assumption | Status | Impact if wrong |
|---|---|---|---|
| A-01 | Docker Engine with Compose v2 on the demo host, with outbound internet for LLM calls | active | ARCH-07 and SUB-07 fail |
| A-02 | Embeddings run CPU-only with BAAI/bge-small-en-v1.5, 384 dimensions | decided, ADR-0004 | Re-index cost and load numbers change |
| A-03 | Groq free tier is primary and Gemini free tier is fallback, model names from config | PROVISIONAL, quotas UNVERIFIED | Failover order, cost metric, and load realism change |
| A-04 | Live deployment fits one EC2 instance at or below m7i-flex.large | PROVISIONAL, exact instance type pending owner confirmation | Capacity finding and Compose `live` sizing change |
| A-05 | Corpus is primarily PDF; DOCX and HTML are out of core scope | active | Parser scope and ING-01 grow |
| A-06 | Reference answers are written by the two team members and cross-checked by the other | active | EVAL-04 verification procedure changes |
| A-07 | Two-person team, tasks sized at half a day or less | active | Milestone dates in `docs/plan/milestones.md` slip |
| A-08 | Live URLs are served from the EC2 host; Grafana behind authentication | PROVISIONAL, domain and TLS source unknown | SUB-03 and SUB-08 evidence unavailable |
| A-09 | Ragas judge uses a different provider or model from generation and is budgeted per run | decided, ADR-0013 | Evaluation cost and quota planning change |
| A-10 | Bonus work (BON-xx) is not scheduled into M0 to M6 | active | Scope creep into core milestones |
| A-11 | Secrets come from `.env` on the host; no secret manager in scope | active | ARCH-06 evidence stays a file-level check |
| A-12 | Illustrative numbers in assignment §7.2 are never reused as results | active | Report credibility |
| A-13 | Local development host specifications are unknown to the spec and recorded per results file | PROVISIONAL | LOAD-07 metadata incomplete |
| A-14 | Large documents travel through RabbitMQ by path or object key, not by value | active | Message size and memory behaviour change |
| A-15 | The AWS free plan has a credit and time limit whose exact values are unknown | PROVISIONAL, limits UNVERIFIED | Deadline risk in ADR-0011; mitigation is early export |
| A-16 | NeMo Guardrails rail latency on the target CPU is unknown until measured | PROVISIONAL, value UNVERIFIED | GRD-03 latency budget and alert thresholds move |
| A-17 | Vercel free tier is acceptable for the frontend and its domain is not yet chosen | PROVISIONAL | FE-01 and CORS allowlist values change |
| A-18 | Provider price tables for cost estimation are supplied by the owner, not recalled from memory | active | MON-10 stays labelled `estimated` and may stay empty until supplied |
| A-19 | Production RAG guidance in `docs/spec/rag-best-practices.md` is used as design input; its typical ranges inform experiment levels and are never reported as results | active | Report credibility |
| A-20 | PII redaction may over-redact generic banking words; the eval set contains both formatted identifiers and generic wording so the trade-off is measurable | active | ING-12 quality risk |
| A-21 | No external web fallback for retrieval, because a policy answer must come from the approved corpus | decided, ADR-0015 | Abstention rate may be higher than a web-assisted system |

## Unverified values policy

These are UNVERIFIED and must not appear as numbers anywhere in the repo until the owner supplies
them with a date and source:

1. Groq and Gemini rate limits, quotas, and context windows: `docs/spec/llm-limits.md`.
2. Per-model prices used for MON-10: config file, values pending.
3. AWS free plan credit, expiry, and instance eligibility: ADR-0011 is marked PROVISIONAL.
4. Local development host CPU, RAM, and disk: recorded per run in `loadtests/results/*.csv`.
5. Alert thresholds, score thresholds, capacity ceiling: TBD by measurement, set in config only
   after the first measurement run.

## Layout deviations from the brief's starting layout

| Deviation | Reason | Recorded in |
|---|---|---|
| `docs/adr/` holds ADR-0001, moved from `docs/architecture/decisions/` | Brief puts decisions in `docs/adr/` | relocation only |
| `docs/spec/architecture.md` replaces the earlier `docs/architecture/overview.md` placeholder | One spec home, no duplicate source of truth | relocation only |
| `docs/evidence/` added for captured run output | Evidence paths in `requirements.md` need a stable home | ADR-0011 |
| Prefixes `GRD` and `FE` added | Owner added guardrails and a minimal frontend to scope | `requirements.md` |
| `frontend/` added at repo root | FE-01 to FE-05 need a home outside `services/` because it deploys to Vercel | ADR-0014 |
| `INFRA` configs split per tool under `infra/` | Matches brief, no deviation | n/a |
