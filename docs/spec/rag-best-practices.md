# RAG Production Practices Review

Source: "RAG in Production: A Complete Guide", Manushree Shah, published 2026-10-01,
https://www.linkedin.com/pulse/rag-production-complete-guide-manushree-shah-myprf
Retrieved 2026-12-10. Field guide, not a specification: its numbers are typical ranges, not
measured facts, so nothing from it is copied into a result table. Where it conflicts with the
assignment, the assignment wins because it is the graded contract.

## Status legend

| Status | Meaning |
|---|---|
| adopted | Already required, or added to the spec as a result of this review |
| deferred | Recognised as valuable, scheduled as bonus work, explicitly out of core scope |
| rejected | Deliberately not built, with a technical reason recorded |

## 1. Architecture paradigms

| Practice | Status | Where | Note |
|---|---|---|---|
| Modular RAG, decoupled ingestion, embedding, retrieval, generation services | adopted | ARCH-01, ARCH-03, SCALE-01..06 | Already the core architecture |
| Advanced RAG, pre-retrieval rewriting and post-retrieval reranking | deferred | QRY-11, BON-02 | Rewriting is behind a flag and measured; reranking is a bonus arm |
| Graph RAG | rejected | n/a | No entity graph in a document-only corpus, cost exceeds benefit for this scope |
| Agentic RAG, tool routing loops | rejected | ADR-0015 | Non-deterministic multi-step latency is hard to load test and the free tier cannot absorb it |
| Corrective RAG with external web fallback | rejected | ADR-0015 | Banking policy answers must come from the approved corpus; a web page is not an authority |
| Self-RAG self-reflection loops | rejected | ADR-0015 | Output rail plus abstention covers the same risk with one extra call instead of a loop |
| Multi-hop, HyDE | deferred | BON-02 backlog note | Possible later experiment, not in the core grid |

## 2. Ingestion and pre-retrieval

| Practice | Status | Where | Note |
|---|---|---|---|
| Loaders for PDF and web sources, cleaning and boilerplate removal | adopted | ING-01 | PDF first, per A-05 |
| OCR correction | deferred | ING-01 note | Only if the snapshot contains scans; parser test decides, recorded as a finding |
| Chunk size range and overlap range | adopted | ADR-0007, EXP-01 | Ranges are experiment levels, not assumed optima |
| Heading-aware chunking | adopted | ADR-0007 | Section boundaries preserved |
| Hierarchical parent-child chunking | deferred | BON-09 (backlog note) | Lineage pointers are stored now, so parent expansion can be added without re-indexing |
| Metadata enrichment: doc id, chunk id, source URL, timestamps, category | adopted | ING-02, chunk-record schema | Added lineage pointers, `ingested_at`, `classification` in this review |
| Chunk lineage: parent, previous, next | adopted, new | ING-02, chunk-record and payload schemas | Enables neighbour expansion and better citations |
| Permissions in metadata | adopted, new field | `classification` in payload | Full per-user authorisation is out of scope, the field exists for filtering |
| Query rewriting and multi-query expansion | adopted as optional arm | QRY-11 | Default off, measured against baseline |
| Dense plus sparse query preparation | deferred | BON-02 | Tied to hybrid retrieval |
| Domain-aware routing between stores | rejected | ADR-0015 | One corpus, one collection family; routing adds no value here |

## 3. Retrieval and augmentation

| Practice | Status | Where | Note |
|---|---|---|---|
| Dense vector search baseline | adopted | QRY-02, QRY-03 | Core path |
| Hybrid dense plus sparse (BM25) | deferred | BON-02 | Must beat the dense baseline on the same eval set to be kept |
| MMR for result diversity | deferred | BON-02 note | Near-duplicate chunks are the trigger to evaluate it |
| Cross-encoder reranking | deferred | BON-02, ADR-0009 | Host CPU budget is the constraint |
| Contextual compression | rejected | ADR-0015 | Compression can drop an exception or a date and change the answer; the eval set has no safe way to police that inside this scope |
| Prompt templates and answer grounding | adopted | QRY-04, GRD-02 | Template version recorded |
| Context window utilisation budget | adopted, new | QRY-10 | Cap configurable, 80 percent ceiling documented, effect measured |
| Neighbour chunk expansion for citations | deferred | ING-02 lineage | Pointers exist, expansion is a later experiment |

## 4. Production bottlenecks

| Practice | Status | Where | Note |
|---|---|---|---|
| Rate limit handling: queue, exponential backoff, circuit breaker | adopted | QRY-05, LOAD-06, ADR-0005 | Per-provider circuit breaker |
| Vector store mutation, updates and deletes without downtime | adopted, new | ING-13 | Replace and delete by `doc_id` with tombstoning inside one collection operation |
| Index rebuild without affecting queries | adopted | SCALE-03, EXP-02, deployment rollback | Collection per config, swap on success |
| Context window overuse degrades answers | adopted | QRY-10 | Budget enforced, not advisory |
| Decoupled microservices to protect query latency | adopted | ARCH-05, ARCH-09 | RabbitMQ isolation |
| Strict input and output guardrails | adopted | GRD-01..06 | NeMo rails plus egress redaction |
| PII and account identifier masking before embedding and before external calls | adopted, new | ING-12, GRD-06, ADR-0016 | Was only log-level redaction before this review |
| Multimodal feature sanitisation | rejected | n/a | Corpus is text PDFs, no image pipeline |

## 5. Evaluation

| Practice | Status | Where | Note |
|---|---|---|---|
| Context precision at k | adopted | EVAL-02 | Ragas context precision |
| Context recall | adopted | EVAL-02 | |
| Faithfulness | adopted | EVAL-02 | |
| Answer relevancy | adopted | EVAL-02 | |
| Answer correctness | adopted | EVAL-02 | Assignment requirement |
| Noise sensitivity | adopted, new | EVAL-09 | Added because irrelevant context is the failure mode our abstention cannot catch |
| Continuous evaluation in CI | deferred | BON-06 | Post submission |

## 6. Changes made as a result of this review

| Change | Requirement | Artifact |
|---|---|---|
| PII redaction before embedding | ING-12 | ADR-0016, `tests/unit/test_pii_redaction.py` |
| Document replace and delete with tombstoning | ING-13 | `tests/integration/test_document_lifecycle.py` |
| Chunk lineage pointers and classification metadata | ING-02 | `chunk-record.schema.json`, `qdrant-payload.schema.json` |
| Context window utilisation budget | QRY-10 | `tests/unit/test_context_budget.py` |
| Query expansion as a measured arm, default off | QRY-11 | `services/evaluation/results/eval_query_expansion.json` |
| Noise sensitivity metric | EVAL-09 | `services/evaluation/results/eval_baseline.json` |
| Egress redaction before provider calls | GRD-06 | `tests/unit/test_egress_redaction.py` |
| Retrieval sophistication decisions recorded | none | ADR-0015 |

## 7. Claims from the article not used as evidence

The article states typical ranges such as chunk sizes of 300 to 1000 tokens, overlap of 10 to 20
percent, and a context utilisation of 70 to 80 percent. Those informed the experiment levels and the
documented budget ceiling, and they are labelled as hypotheses. They are not reported as results.
Our own numbers come only from `services/evaluation/results/` and `loadtests/results/`.
