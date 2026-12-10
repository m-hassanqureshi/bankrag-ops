# Test and Evaluation Plan

Covers the verification side of every requirement in `docs/spec/requirements.md`. Contracts:
`docs/spec/contracts/`. Measurement plan: `docs/plan/experiments.md`. Environment: Compose profiles in
`docs/spec/deployment.md`.

Rule: no threshold in this document is a real number until a run file exists. Where a pass
criterion needs a bound, it is written as `TBD by measurement` and set in config after the baseline
run. Qualitative pass criteria (no unhandled 5xx, no fabricated answer, no duplicate chunk) are
absolute and apply immediately.

## 1. Test identifiers and layers

| Prefix | Layer | Runs on | Blocks merge | Artifact |
|---|---|---|---|---|
| `UT-<svc>-nn` | unit | every pull request | yes | CI log, `tests/unit/` |
| `CT-nn` | contract | every pull request | yes | `tests/contract/` |
| `IT-<svc>-nn` | integration (compose, mock LLM) | every pull request for touched service, nightly for all | yes | CI log, `tests/integration/` |
| `FT-nn` | fault injection | manual and nightly dry run | no, but required before M5 exit | `tests/fault_tolerance/results/FT-nn.md` |
| `LT-<scenario>-r<n>` | load | manual, labelled host | no | `loadtests/results/LT-<scenario>-r<n>.csv` |
| `EV-nn` | evaluation | manual, quota aware | no | `services/evaluation/results/` |
| `XT-<config>` | experiment | manual, quota aware | no | `services/evaluation/results/eval_<config>.json` |

Naming rule: a test function carries its requirement ID when the file does not already imply it, for
example `test_rejects_hash_mismatch_ing11`. Test-first: the failing test is written before the
implementation, and its output is pasted into the PR.

## 2. Environments

| Environment | Profile | LLM | Used for |
|---|---|---|---|
| Unit | none | none | pure functions, schema validation |
| Integration | `dev` plus `loadtest` services | mock by default | service flows, contracts, fault tests that do not need real providers |
| Cluster | `cluster` | mock or real | Qdrant node failure, sharding and replication |
| Load | `loadtest` | mock | 25, 50, 100 users and replica sweeps |
| Live | `live` | real | capacity ceiling, real end-to-end runs, demo rehearsal |

Determinism: corpus hash pinned, `config_id` pinned, mock LLM latency fixed by config, embedding model
revision pinned, seeds fixed where sampling exists. A run whose metadata header is incomplete is
invalid and is not reported.

## 3. Unit test scope per service

| Service | Modules under test | Required cases | Edge cases that must exist | Reqs |
|---|---|---|---|---|
| gateway | request validation, auth, rate limit, request_id, error mapping | valid query, invalid body, missing key, foreign origin, upstream timeout mapping | empty question, 1 char, 2001 chars, whitespace only, unicode and RTL text, injection string, duplicate `X-Request-ID` header, unknown `config_id` | QRY-01, QRY-08, SCALE-13, LOG-02 |
| ingestion | parser, normaliser, chunker, hash guard, PII redaction, lifecycle | parse, clean, chunk, dedupe, reject mismatch, redact | 0-byte file, encrypted PDF, scanned PDF without text layer, PDF with tables, 1-page and 300-page docs, hyphenated words across lines, repeated header and footer, two documents with the same title, replacement of an existing doc, delete then re-query | ING-01, ING-02, ING-06, ING-11, ING-12, ING-13 |
| embedding | batching, normalisation, version reporting | batch of 1, batch of 64, deterministic vector for same text | empty string, 20k character string, mixed scripts, request larger than batch limit, model revision mismatch | ARCH-02, ING-03, QRY-02 |
| retrieval | filter building, score threshold, empty result handling | top-k respected, filters applied, threshold applied | no results, all results below threshold, missing collection, both and neither of query vector and text, `top_k` 0 and 1 | QRY-03, QRY-07 |
| generation | prompt builder, budget, provider chain, citations, abstention, rails, egress redaction | build prompt, enforce budget, failover, cite, abstain, block rail, redact | zero chunks, one chunk, duplicate chunk ids, context over budget, provider 429, provider 500, provider timeout, both providers down, rail timeout, prompt containing an account number, citation id not in chunk set | QRY-04, QRY-05, QRY-06, QRY-07, QRY-10, GRD-01, GRD-02, GRD-04, GRD-06 |
| evaluation | dataset loader, aggregate, abstention scoring, budget guard, resume | load 50, aggregate, score abstention, cap run | missing category, duplicate question id, null score, interrupted run resume, quota exceeded | EVAL-02, EVAL-04, EVAL-05, EVAL-08, EVAL-09 |
| common | log schema, error envelope, settings, retry helper | schema validation, redaction, backoff | missing required field, key that looks like a secret, retry budget zero, negative timeout | LOG-01, LOG-03, SCALE-10 |

## 4. Integration test scope per service

| ID | Flow | Setup | Assertions | Reqs |
|---|---|---|---|---|
| IT-ingestion-01 | manifest row to Qdrant | `dev` profile, one fixture PDF | job succeeds, chunk count matches expected, payload validates against `qdrant-payload.schema.json`, `embedding_version` present | ING-04, ING-08 |
| IT-ingestion-02 | duplicate submit | same document twice, then concurrently three times | vector count unchanged after the second and third submit, duplicate counter increments | ING-06, REL-05 |
| IT-ingestion-03 | invalid document | 0-byte and corrupt PDF in one batch with a valid PDF | two failures recorded with stage and reason, valid document still indexed | ING-07, REL-04 |
| IT-ingestion-04 | hash mismatch | manifest row with altered file | request rejected before enqueue, both hashes logged, no Qdrant write | ING-11 |
| IT-ingestion-05 | document lifecycle | index, then replace with a new version, then delete | new chunks only after replace, zero retrievable chunks after delete | ING-13 |
| IT-ingestion-06 | PII path | fixture with account, card, CNIC, email, phone, and generic policy text | placeholders in payload, raw values absent from payload and logs, generic text untouched | ING-12, GRD-06 |
| IT-embedding-01 | parity | index a chunk, then embed the same text as a query | vectors equal within float tolerance, same `embedding_version` | ARCH-02, QRY-02 |
| IT-retrieval-01 | filtered search | two banks, two doc types | filter narrows results, wrong filter returns empty, not unrelated docs | QRY-03 |
| IT-generation-01 | citations | query with known evidence | every citation id exists in retrieved chunks, page and section match payload | QRY-06 |
| IT-generation-02 | failover | provider stub returns 429 then 200, then 500 | retry honours `Retry-After`, fallback used on hard failure, typed error when both fail | QRY-05, REL-03 |
| IT-generation-03 | abstention | empty collection and below-threshold query | `abstained=true`, reason code set, citations empty, no fabricated text | QRY-07, REL-07 |
| IT-gateway-01 | request id | call with and without the header | response header always present, downstream log record carries the same value | LOG-02 |
| IT-gateway-02 | rate limit and CORS | burst above configured limit, preflight from a foreign origin | 429 with `Retry-After`, preflight rejected, allowed origin accepted | SCALE-13, REL-06 |
| IT-eval-01 | resumable run | interrupt after N questions, resume | no question scored twice, totals consistent | EVAL-08 |

## 5. Contract tests

| ID | Test | Method | Reqs |
|---|---|---|---|
| CT-01 | OpenAPI validity | parse all six files, resolve every `$ref`, lint with a strict validator in CI | ARCH-04 |
| CT-02 | Response schema conformance | run each integration flow, validate the response body against the published schema | ARCH-04, QRY-01 |
| CT-03 | Message schema conformance | publish and consume each message type, validate against `messages/*.schema.json` | ARCH-09 |
| CT-04 | Log record conformance | capture records from each service, validate against `log-record.schema.json` | LOG-01 |
| CT-05 | Error envelope conformance | force one error per service, validate shape and `request_id` echo | QRY-05 |
| CT-06 | Breaking change guard | diff schemas against the previous tag, fail on removed field or narrowed type | ARCH-04 |

## 6. Edge case inventory

Cases required in addition to the per-service tables above. Each is a named test, not a manual check.

| ID | Input or condition | Expected behaviour | Layer |
|---|---|---|---|
| EX-01 | empty or whitespace question | 422, typed error, no provider call | UT, IT |
| EX-02 | question at maximum allowed length | accepted, budget enforced | UT |
| EX-03 | question over the maximum | 422 | UT |
| EX-04 | non-English, mixed script, RTL text | accepted, embedding path unaffected, answer may be lower quality and is not asserted | UT |
| EX-05 | prompt injection string in the question | blocked by input rail, reason logged | IT |
| EX-06 | question containing an account or card number | redacted before egress, typed placeholder in provider payload | UT |
| EX-07 | PDF with no text layer | documented as unparseable, failure recorded, ingestion continues | IT |
| EX-08 | duplicate titles, different documents | both indexed, `doc_id` distinct, citations unambiguous | UT |
| EX-09 | document replaced while queries are running | queries never see half a document, no 5xx | FT |
| EX-10 | very large PDF over the configured page cap | rejected with a reason, not a crash | UT |
| EX-11 | Qdrant collection missing at boot | readiness false, retrieval returns 503, no silent empty answer | IT |
| EX-12 | same query issued twice | both answered, no cache assumption, counters increment | IT |
| EX-13 | concurrent identical queries | no shared mutable state corruption, identical citations | IT |
| EX-14 | provider returns empty completion | treated as failure, retried within budget, then typed error or abstention per policy | UT |
| EX-15 | provider returns text with no citation support | output rail blocks or abstains | IT |
| EX-16 | clock skew between containers | log ordering still reconstructable from `request_id` | FT |

## 7. Fault tolerance (assignment §9)

Each test writes `tests/fault_tolerance/results/FT-nn.md` with: injection command, timestamps,
observed requests, observed metrics snapshot, pass or fail against the criteria below, and raw log
excerpts.

| ID | Scenario | Injection method | Expected behaviour | Pass criteria (absolute) | Reqs |
|---|---|---|---|---|---|
| FT-01 | Embedding replica fails | `docker compose stop embedding-2` mid-run, then `kill -9` on a second replica | Traffic reaches healthy replicas, gateway logs the routing, recovery on restart | Zero failed user requests while at least one replica is healthy; no 5xx caused by the stopped replica; readiness reflects the lost replica | REL-01 |
| FT-02 | Qdrant node fails | `cluster` profile, `docker stop qdrant-node-3` | Search continues where replication permits, collection changes may fail | Observed behaviour recorded per operation (search, upsert, collection change) with status codes; zero silently wrong answers; recovery recorded after restart | REL-02, SCALE-03 |
| FT-03 | LLM API unavailable | Provider stub returning 500, then timeout, then connection reset; then both providers down | Bounded retries, fallback to the second provider, then a typed error | Retries never exceed the configured maximum; `Retry-After` honoured on 429; no fabricated answer; error carries `request_id` and provider chain | REL-03, QRY-05 |
| FT-04 | Invalid document uploaded | Submit a zero-byte file, a corrupt PDF, an encrypted PDF, and a valid PDF in one batch | Failures logged with stage, batch continues | Valid document indexed; each invalid documented with a reason; ingestion worker stays alive; no retry storm (attempt count recorded) | REL-04, ING-07 |
| FT-05 | Duplicate document uploaded | Submit the same document twice sequentially, then three times concurrently | Second and later submits skipped | Vector count identical before and after the duplicate submits; duplicate counter increments exactly; no duplicate chunk ids | REL-05, ING-06 |
| FT-06 | High concurrent load | k6 ramp from baseline to the configured peak against mock LLM, hold, then ramp down | Load balancing or controlled backpressure | No unhandled 5xx; 429 responses carry `Retry-After`; latency and queue depth recorded; full recovery after ramp down; bottleneck named | REL-06, SCALE-06 |
| FT-07 | Relevant context unavailable | Query the empty collection, a filter with no matches, and an out-of-domain question | Abstention, not generation from nothing | `abstained=true`, reason code in the allowed set, citations empty, no unsupported claim in the answer text, provider call count recorded (zero or guarded) | REL-07, QRY-07 |

Supplementary scenarios, not required by the assignment but cheap and revealing:

| ID | Scenario | Injection | Pass criteria | Reqs |
|---|---|---|---|---|
| FT-08 | RabbitMQ down | stop the broker during a batch | producer returns a typed 503, no partial index state, requeue after restart | ING-09, ING-10 |
| FT-09 | Guardrail rail down | force rail timeout | unsafe path fails closed, availability path abstains, behaviour matches config | GRD-04 |
| FT-10 | Qdrant fully unavailable | stop all nodes | retrieval returns 503 with typed error, gateway does not answer from nothing | REL-02, QRY-07 |
| FT-11 | Document replaced during query load | run replacement while k6 queries | no 5xx, no answer mixing old and new chunks for one document | ING-13, EX-09 |
| FT-12 | Clock skew | shift one container clock | logs correlatable by `request_id`, no assertion on wall-clock ordering | EX-16 |

## 8. Load test matrix (assignment §8)

Tool: k6. Scenarios map to `loadtests/k6/`. Every run is one row below, one CSV, one metadata header.

### 8.1 Mock LLM runs (infrastructure, reported separately)

| Run ID | Users | Replicas (gateway plus generation) | Purpose |
|---|---|---|---|
| LT-baseline-r1 | 1 | 1 | baseline |
| LT-baseline-r2 | 1 | 2 | control |
| LT-baseline-r4 | 1 | 4 | control |
| LT-light-r1 | 10 | 1 | light |
| LT-light-r2 | 10 | 2 | scaling delta |
| LT-light-r4 | 10 | 4 | scaling delta |
| LT-moderate-r1 | 25 | 1 | moderate |
| LT-moderate-r2 | 25 | 2 | scaling delta |
| LT-moderate-r4 | 25 | 4 | scaling delta |
| LT-high-r1 | 50 | 1 | high |
| LT-high-r2 | 50 | 2 | scaling delta |
| LT-high-r4 | 50 | 4 | scaling delta |
| LT-peak-r1 | 100 | 1 | peak |
| LT-peak-r2 | 100 | 2 | scaling delta |
| LT-peak-r4 | 100 | 4 | scaling delta |

### 8.2 Real LLM runs (end to end, quota limited)

| Run ID | Users | Replicas | Guard |
|---|---|---|---|
| LT-real-light-r1 | 1 | 1 | request count bounded by config |
| LT-real-light-r2 | 10 | 2 | request count bounded by config |

Real runs use only 1 and 10 users per LOAD-08. Any 25, 50, or 100 user result produced against a real
provider is out of specification and is not reported.

### 8.3 Ingestion scaling runs

| Run ID | Workers | Documents | Purpose |
|---|---|---|---|
| LT-ingest-w1 | 1 | fixed fixture set | baseline throughput |
| LT-ingest-w2 | 2 | same fixture set | worker scaling |
| LT-ingest-w4 | 4 | same fixture set | worker scaling, queue contention |

### 8.4 Per-run metadata header

Every CSV starts with a comment block recording: run ID, date, host specs (CPU model, cores, RAM,
disk), Compose profile, replica counts per service, corpus hash, collection name, `config_id`,
`top_k`, chunk size and overlap, `embedding_version`, `parser_version`, prompt version, rail version,
LLM mode (`mock` or `real`), provider and model, k6 scenario file and git commit.

Missing metadata invalidates the run. The loader refuses the file.

### 8.5 Metrics recorded per run

| Metric | Source | Unit |
|---|---|---|
| Throughput | k6 summary plus gateway counter | requests per second |
| Average, P50, P95, P99 latency | k6 plus Prometheus histogram | milliseconds |
| Error rate by class | k6 plus gateway counter | percent and count |
| CPU and memory per container | cAdvisor snapshot during the run | percent, bytes |
| Queue depth | RabbitMQ exporter | messages |
| Embedding, retrieval, guardrail, LLM stage latency | application histograms | milliseconds |
| Token counts and estimated cost | generation counters | tokens, USD estimated |
| Qdrant query latency and vector count | Qdrant exporter | milliseconds, vectors |
| 429 count and `Retry-After` values observed | k6 log plus gateway log | count, seconds |

### 8.6 Recording LLM rate limits

1. Before the first real-LLM run, fill `docs/spec/llm-limits.md` from the provider consoles.
2. During each real run, capture every 429 response: timestamp, provider, model, `Retry-After`,
   prompt token estimate.
3. After the run, reconcile the observed count with the console usage page and record the delta in
   `docs/evidence/llm-rate-limits.md`.
4. Any run where the provider returns 429 is still valid for latency and error behaviour, and is
   labelled `rate_limited=true` in its metadata.
5. Mock runs never claim LLM throughput. They measure our services only.

### 8.7 Load test pass criteria

Absolute: no unhandled 5xx; every run has a complete metadata header; scaling delta is computed from
measured runs of the same scenario; the bottleneck is named with evidence (a saturated metric, not a
guess). Numeric targets (maximum acceptable P95, minimum throughput) are `TBD by measurement` after
the baseline run and are then fixed in the report.

## 9. Evaluation dataset specification

Schema: `docs/spec/contracts/eval-question.schema.json`. File: `data/eval/questions.jsonl`, one JSON
object per line. Version field `eval_set_version` increments on any change.

### 9.1 Category quotas (assignment §7.1)

| Category | Minimum | Required abstain | Scoring |
|---|---|---|---|
| simple_factual | 15 | no | answer metrics plus correctness |
| complex_conditional | 10 | no | answer metrics plus correctness |
| cross_document | 10 | no | answer metrics plus correctness, citations must span at least two `doc_id` values |
| exclusions | 5 | no | answer metrics plus correctness |
| unanswerable | 5 | yes | abstention correctness only |
| irrelevant | 5 | yes | abstention correctness only |
| Total | 50 | | |

### 9.2 Authoring procedure

| Step | Rule |
|---|---|
| 1. Pick evidence | A clause, table row or schedule line from the frozen corpus, with `doc_id` and page |
| 2. Write the question | Natural phrasing a customer would use; no document jargon unless the document uses it |
| 3. Write the reference answer | Two to four sentences, every claim traceable to the cited page; no outside knowledge; no speculation |
| 4. Mark category | One of the six; cross-document questions must cite two or more documents |
| 5. Mark `required_abstain` | True for unanswerable and irrelevant only |
| 6. Second review | The other person checks the reference against the cited page and signs `verified_by` and `verified_at` |
| 7. Register | Add to the file, bump `eval_set_version`, run the quota check |

### 9.3 Reference answer verification checklist

| Check | Fail if |
|---|---|
| Supported | Any claim is not visible on the cited page |
| Complete | The answer omits a condition present in the source that changes the outcome |
| Unambiguous | Two different plausible answers can be read from the same page |
| Bounded | The answer adds general banking advice not in the source |
| Stable | The page content will change with a typical document revision, and the question was written against an old copy |

### 9.4 Abstention scoring

| Metric | Formula | Notes |
|---|---|---|
| Unanswerable accuracy | correct abstentions / unanswerable total | Reported alone, never merged |
| Irrelevant accuracy | correct abstentions / irrelevant total | Reported alone |
| False abstention rate | abstentions on answerable questions / answerable total | Quality defect, must be reported |
| Wrongful answer rate | answered questions on required-abstain items / required-abstain total | The dangerous failure |

### 9.5 Question templates (content written against the corpus, no facts asserted here)

| Category | Template |
|---|---|
| simple_factual | What does the schedule of charges state for a specific service fee? |
| simple_factual | What identification is required to open a specific account type? |
| complex_conditional | If a customer does X and Y, which limit applies? |
| cross_document | Combining the circular and the terms, what changes for existing customers? |
| exclusions | Which situations are explicitly excluded from cover or from a service? |
| unanswerable | A question about a product the corpus does not describe |
| irrelevant | Bitcoin price, weather, unrelated general knowledge |

The concrete 50 questions with citations are produced in T-031 and are not written here.

## 10. Experiment grid

Canonical tables: `docs/plan/experiments.md` sections 3, 5 and 6. Summary:

| Factor | Levels | Re-index needed |
|---|---|---|
| Chunk size | 256, 512, 1024 | yes, per collection |
| Overlap | 0, 10, 20 percent | yes, per collection |
| Top-k | 3, 5, 10 | no |
| Query expansion | off, on | no |
| Reranking | off, on (bonus) | no |

Run order: build the three chunk collections at 0 overlap, then overlap variants, then baseline eval
at 512/10/5, then top-k sweep, then remaining configs, then bonus arms. Each config is one Qdrant
collection and one result JSON.

Empty result template, one row per config, filled only from real runs:

| Config | Faithfulness | Relevancy | Precision | Recall | Correctness | Noise sensitivity | Avg latency | P95 |
|---|---|---|---|---|---|---|---|---|
| cfg-256-0-3-dense | | | | | | | | |
| cfg-256-10-5-dense | | | | | | | | |
| cfg-256-20-10-dense | | | | | | | | |
| cfg-512-0-3-dense | | | | | | | | |
| cfg-512-10-5-dense | | | | | | | | |
| cfg-512-20-10-dense | | | | | | | | |
| cfg-1024-0-3-dense | | | | | | | | |
| cfg-1024-10-5-dense | | | | | | | | |
| cfg-1024-20-10-dense | | | | | | | | |
| cfg-512-10-5-dense-expansion | | | | | | | | |

## 11. CI split

| Stage | Trigger | Tests | Failure effect |
|---|---|---|---|
| PR fast | pull request | `UT-*`, `CT-01`, `CT-04`, secret scan, compose config validation | blocks merge |
| PR integration | pull request touching a service | `IT-*` for that service plus `CT-02`, `CT-03` | blocks merge |
| Nightly | schedule | full `IT-*`, `FT` dry runs against mock providers, `CT-06` | opens an issue, does not block |
| Manual | release gate | `FT-01` to `FT-12`, `LT-*`, `EV-*`, `XT-*` | blocks the release tag |

## 12. Evidence rules

| Artifact | Path | Required content |
|---|---|---|
| Fault test report | `tests/fault_tolerance/results/FT-nn.md` | injection command, observations, pass or fail, log excerpt, metric snapshot |
| Load result | `loadtests/results/<run-id>.csv` | metadata header, raw k6 summary, per-second samples |
| Load summary | `loadtests/results/summary.csv` | one row per run, derived metrics, bottleneck |
| Eval result | `services/evaluation/results/eval_<config>.json` | per-question records, aggregates, metadata |
| Abstention result | `services/evaluation/results/abstention.json` | per-category counts and rates |
| Rate limit record | `docs/evidence/llm-rate-limits.md` | observed 429s, `Retry-After`, console reconciliation |
| Capacity record | `docs/evidence/capacity-ceiling.md` | host spec, maximum sustainable users, bottleneck |

Every artifact lists the requirement IDs it evidences and the git commit it was produced from.

## 13. Requirement to test mapping

| Prefix | Primary tests | Notes |
|---|---|---|
| ARCH | `UT-*`, `CT-01..06`, `IT-gateway-01` | dual pipeline verified by compose topology plus integration |
| ING | `UT-ingestion-*`, `IT-ingestion-01..06`, `FT-04`, `FT-05`, `FT-11` | |
| QRY | `UT-generation-*`, `IT-generation-01..03`, `IT-gateway-01..02`, `FT-03`, `FT-07` | |
| DATA | `EX-08`, quota check script, `CT-02` on eval set | dataset schema validated in CI |
| SCALE | `LT-*`, `FT-01`, `FT-02`, `FT-06`, compose profile checks | |
| MON | dashboard assertions plus `promtool check rules`, alert fire test | one manual fire per alert |
| LOG | `CT-04`, `IT-gateway-01`, Loki query checks in `FT-*` | |
| EVAL | `EV-01` to `EV-05`, `EX-01`, `EX-02` | |
| EXP | `XT-<config>` runs, baseline repeat for variance | |
| LOAD | `LT-*` matrix | |
| REL | `FT-01` to `FT-12` | |
| SUB | clean checkout rehearsal, `docker compose up --build -d` check | |
| GRD | `UT-generation-*`, `IT-generation-02`, `FT-09`, `EX-05`, `EX-06` | |
| FE | browser checks, `IT-gateway-02` CORS | |
| BON | per bonus ADR, only if approved | |
