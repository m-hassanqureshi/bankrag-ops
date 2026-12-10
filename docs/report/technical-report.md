# Technical Report

Status: working-slice report, 2026-12-10. Every number below was produced tonight by a command in
this repo. Unmeasured areas are named as unmeasured.

## 1. What runs

Thirteen containers start with `docker compose up --build -d`: six FastAPI services, Qdrant,
RabbitMQ, nginx, Prometheus, Grafana, Loki, Promtail, cAdvisor, plus a mock LLM in the dev profile.

| Service | Role | State |
|---|---|---|
| gateway | validation, API key, request id, retrieval then generation orchestration | working |
| ingestion | PDF parse, redaction, chunking, embedding, idempotent upsert, RabbitMQ producer and inline worker | working |
| embedding | BAAI/bge-small-en-v1.5, 384 dimensions, CPU, batch API | working |
| retrieval | Qdrant filtered search, score threshold, collection info | working |
| generation | prompt, context budget, provider chain with circuit breaker, citations, abstention, deterministic rails, egress redaction | working with mock provider |
| evaluation | resumable run runner, deterministic citation and abstention scoring | working |
| mockllm | OpenAI-compatible stub for infrastructure testing | working |

## 2. Corpus

Snapshot date 2026-12-10, six public documents, two issuers plus a regulator.

| Metric | Measured |
|---|---|
| Documents in manifest | 6 |
| Documents ingested successfully | 5, one rejected for an unreadable text layer |
| Chunks in Qdrant | 398 |
| Chunk size / overlap | 512 tokens / 10 percent |
| Embedding dimension | 384 |
| Ingestion failures | 1 rejected with a logged reason (SBP glyph copy) |

Source list and SHA-256: `data/manifest.csv`. Licensing: public documents, redistributed by
reference, files not committed.

## 3. End to end behaviour

`POST /v1/query` on the live corpus returned an answer with five citations, each carrying doc_id,
title, page and section. Example: the duplicate statement question cited
`hbl-sobc-2027h1`, page 18, section "12 Duplicate Statements for all types of ...".

Abstention: a query filtered to a non-existent bank returned `abstained=true`, reason `NO_CONTEXT`,
zero citations, and no generation call.

Provider failure: stopping the mock LLM produced a typed `PROVIDER_UNAVAILABLE` chain error surfaced
as HTTP 502 with a request id. No fabricated answer.

## 4. Load measurement

k6, 60 seconds per step, final corpus (398 chunks), mock LLM. Host: 12 logical cores, 32 GB RAM,
Docker Desktop on Windows. Raw files: `loadtests/results/lt-step-u<N>-r1.json`.

| Users | Requests | Throughput | Avg | P50 | P95 | Max | Errors |
|---|---|---|---|---|---|---|---|
| 1 | 1041 | 17.35 rps | 57.1 ms | 56.3 ms | 77.1 ms | 571.8 ms | 0 |
| 10 | 2103 | 34.93 rps | 285.6 ms | 278.7 ms | 427.8 ms | 678.2 ms | 0 |
| 25 | 2256 | 37.26 rps | 668.2 ms | 648.6 ms | 983.7 ms | 1216.1 ms | 0 |
| 50 | 2343 | 38.74 rps | 1285.5 ms | 1259.3 ms | 1850.6 ms | 2538.1 ms | 0 |
| 100 | 2466 | 39.89 rps | 2483.5 ms | 2443.5 ms | 3170.2 ms | 5918.2 ms | 0 |

Reading of the curve: throughput saturates near 37 to 40 requests per second from 25 users upward
while latency grows almost linearly (0.67 s, 1.29 s, 2.48 s average). That is a queueing signature at
a single serialised stage. Error rate stays at zero: the system absorbs load by waiting, because no
rate limit was active during these runs. A token bucket exists and returns 429 when configured, tested
separately.

### Replica scaling at 25 users

`docker-compose.loadtest.yml` removes host port bindings so services can be scaled. Traffic enters
through nginx on port 80, which is re-resolved after each scale. Each run is 60 seconds.

| Replicas, gateway/generation/retrieval | Embedding replicas | Throughput | Avg | P95 | Max | Errors |
|---|---|---|---|---|---|---|
| 1/1/1, direct gateway | 1 | 37.26 rps | 668.2 ms | 983.7 ms | 1216.1 ms | 0 |
| 2/2/2, through nginx | 1 | 41.91 rps | 595.1 ms | 774.5 ms | 10422.8 ms | 0 |
| 4/4/4, through nginx | 1 | 49.84 rps | 499.9 ms | 796.7 ms | 1916.2 ms | 0 |

Interpretation: two replicas give +12 percent throughput and -11 percent average latency, four give
+34 percent and -25 percent. The comparison includes the nginx hop for the scaled runs, which the
single-replica baseline does not have, so the gain is a lower bound. The 10.4 s maximum in the 2
replica run is a first-connection outlier right after nginx restart, not a steady state. Beyond four
replicas the shared single-node Qdrant and the host CPU are the ceiling; no claim is made there.

## 5. Evaluation

Full set: 50 questions, quotas met (15 simple, 10 complex, 10 cross-document, 5 exclusions, 5
unanswerable, 5 irrelevant). Run `eval_run-97e093a7de1a.json`, `eval-v1`, mock LLM, 398 chunks.

| Metric | Value |
|---|---|
| Questions | 50 |
| Answerable | 40 |
| Citation hit rate (doc and page) | 0.80 |
| Abstention items | 10 |
| Abstention correct | 5 (all 5 irrelevant, 0 of 5 unanswerable) |
| False abstentions | 1 |
| Average latency | 72.8 ms |
| Ragas quality metrics | null, no judge provider configured |

Per category citation hits: simple 10 of 15, complex 9 of 10, cross-document 9 of 10, exclusions 4 of
5. The abstention result is the honest weak spot: the input rail catches out-of-domain questions, but
an unanswerable banking question still retrieves plausible chunks and the mock model always answers.
Score-threshold abstention cannot fix this, because the unanswerable question scored 0.732 while a
genuine one scored 0.744.

Earlier smoke run on 6 questions gave citation hit 1.00; the full set is the number to quote.

### Corpus quality finding

The SBP guidelines document has a broken text layer: only 5.8 percent of extracted characters are
printable ASCII, and the parser reported a ratio of 0.086. Ingestion now rejects it with
`UNPARSEABLE_DOCUMENT` instead of indexing 225 chunks of glyph noise. The collection dropped from 623
to 398 chunks. Citation hit and abstention did not change measurably, so the noise was not the cause
of the misses, but the index is now clean and the rejection is logged with a reason.

## 6. Bottlenecks observed

| Observation | Evidence | Interpretation |
|---|---|---|
| First upsert of a document took about 22 to 24 seconds | ingestion logs, `stage: upsert` | Qdrant point insert on this Docker volume is slow at low shard count; dominant ingest cost, not parsing |
| Retrieval P95 44 ms, LLM stage P95 83 ms, end to end P95 438 ms | k6 summary | End to end latency is not retrieval or generation dominated under mock; gateway and payload overhead dominate this run |
| Max latency 2989 ms | k6 summary | Warmup outlier while the embedding model and pools initialise |
| Table-heavy schedule pages produce header-only chunks | chunk text for `hbl-sobc-2027h1-0199` | Section-aware splitting needs table handling refinement |

## 7. Defects found and recorded

| Defect | Impact | Status |
|---|---|---|
| Input rail false positive: "What did the addendum waive?" blocked as OFF_DOMAIN | some valid questions abstain | open |
| Ingestion job reports `chunks_indexed=0` for the first successful document | reporting only, points exist | open |
| Collection bootstrap missing at service start | first upsert failed until the collection was created manually | fixed, verified by deleting the collection |
| Gateway maps generation 503 to 502 `UPSTREAM_FAILED` | client sees a generic code | open |
| `test_dedup.py` import binding | resolved with qdrant-client 1.13.3 | fixed |
| Ragas not executed (no judge key) | quality metrics unmeasured | blocked by decision to run mock only |
| Replica sweeps and 25/50/100 user runs not executed | scaling claim limited to 10 users | open |
| NeMo Guardrails runtime not installed, deterministic rail used | rail quality is heuristic | open |

## 8. Limitations

1. No real LLM was called. Answer quality, faithfulness, context precision and recall are unmeasured
   by design tonight.
2. Real-provider failover is implemented and unit tested with stubs, not exercised against Groq or
   Gemini.
3. Qdrant runs single node with shard_number 1. Sharding and replication are configured but not
   demonstrated in the cluster profile.
4. Score threshold abstention is not viable with this embedding model: the unanswerable safe deposit
   box question scores 0.732 and a genuine answered question scores 0.744, so any threshold that
   rejects the unanswerable one also rejects the answerable one. Abstention currently relies on no
   evidence or the input rail, not on a score cut.
5. Horizontal scaling was measured at 25 users only, for 1, 2 and 4 replicas of gateway, generation and
   retrieval. Scaling at 50 and 100 users was not measured, and Qdrant stays a single node.
6. The frontend builds and holds no secrets but was not deployed to Vercel tonight.

## 9. Next steps, in order of value

1. Supply a provider key, run the same pipeline against a real model, and run Ragas with a separate
   judge key.
2. Author the 50 question verified set and run the experiment grid.
3. Remove host port publishing in the `loadtest` profile, then run the 1/2/4 replica sweep.
4. Start the cluster profile and record FT-01 and FT-02 behaviour.
5. Fix the input rail false positive and the ingestion counter.


## 10. Late additions, 15:30 to 18:00

| Item | Result | Evidence |
|---|---|---|
| Qdrant 3-node cluster | formed; peer count 3; collection with shard_number 2 and replication_factor 2 | infra/qdrant/docker-compose.cluster.yml, 	ests/fault_tolerance/results/FT-02.md |
| Qdrant node failure | search and upsert kept working; collection creation blocked until quorum returned; shard marked Dead then recovered; all 220 points present after node 3 returned | FT-02.md |
| Gateway rate limit | token bucket, 429 with Retry-After after burst, disabled by default | `tests/unit/test_gateway_rate_limit.py`, live check 6 x 200 then 429 with 4, 2, 1 |
| End to end smoke | 10 of 10 checks pass | scripts/smoke_check.py, make smoke |
| Validation errors | FastAPI 422 mapped to the project error envelope | services/gateway/app/main.py |
| Chunk size experiment | 256 and 512 index and evaluate; 1024 fails because it exceeds the 512 token model window | docs/plan/experiments.md section 7 |
| Top-k experiment | 50 questions: citation hit 0.725 at 3, 0.800 at 5, 0.900 at 10, latency unchanged under mock | `docs/plan/experiments.md` section 7 |
| Overlap experiment | 50 questions: 0.775 at 0 percent, 0.800 at 10, 0.825 at 20; within noise | same |
| Entity grounding check | enabled it lifts abstention 0.50 to 0.60 but drops citation hit 0.80 to 0.75 with 3 false abstentions; kept disabled | `docs/plan/experiments.md` section 9 |

Cluster caveat: three nodes on one host demonstrate consensus and replication behaviour, not
host-level failure isolation. The first simultaneous start failed with a Raft leader election loop;
starting node 1 first and adding joiners worked. That sequence is documented in the cluster README.
