# ADR-0023: Modular Retrieval Strategies and Query Planner

- Status: Accepted
- Date: 2026-12-31

## Context

The retrieval path was a single dense-only function. Comparison questions already fanned out per
bank in the gateway, but routing decisions were spread through request handling. Fee tables and
numeric policy clauses need exact lexical matches, while natural questions need dense matching.
ADR-0015 keeps advanced retrieval arms behind measurement, and ADR-0009 keeps reranking out of the
core until evidence exists. The service needs a modular shape so each arm can be switched and
measured independently.

## Decision

1. The gateway builds an immutable query plan before retrieval. The plan contains the bank list,
   comparison flag, strategy, rerank flag and one retrieval task per bank or one task for a
   single-bank question. `services/gateway/app/planner.py` owns this logic; `routing.py` keeps
   pure bank-detection helpers.
2. The retrieval service exposes three strategies behind one entry point:
   - `dense`: existing Qdrant vector search.
   - `lexical`: Okapi BM25 over chunk title, section and text read from Qdrant payloads.
   - `hybrid`: dense plus lexical candidates fused with reciprocal rank fusion (RRF, k=60).
3. A deterministic lexical reranker reorders candidates by query term coverage, number overlap
   and normalized base score. It is enabled by `RETRIEVAL_RERANK_ENABLED` and can be disabled per
   request. It replaces no model and adds no GPU dependency.
4. An optional cross-encoder backend is available with
   `RETRIEVAL_RERANKER_BACKEND=cross_encoder` and `RETRIEVAL_RERANKER_MODEL`. It imports
   `fastembed` lazily and falls back to the lexical reranker when the dependency or model is
   unavailable. The retrieval image does not bundle the model; the default remains lexical.
   ADR-0025 records that the cross-encoder is not deployed on the GPU-free EC2 host.
5. Request fields `strategy` and `rerank` override service defaults. A `query_vector` request with
   no explicit strategy remains dense for compatibility. Lexical and hybrid requests require
   `query_text`.
6. Defaults are `RETRIEVAL_STRATEGY=hybrid`, `RETRIEVAL_RERANK_ENABLED=true`,
   `RETRIEVAL_HYBRID_CANDIDATES=30`, and `RETRIEVAL_LEXICAL_CACHE_TTL_S=30` in compose. Any
   deployment can roll back to `dense` with environment variables, without a code change.
7. Per-request stats report the selected strategy, rerank flag, dense candidate count and lexical
   candidate count. This makes the frozen evaluation comparison attributable.

## Alternatives

- Qdrant sparse vectors with a learned sparse encoder: stronger scaling and better IDF handling,
  but requires a new embedding dependency, collection schema and full reindex. BM25 over payloads
  is simple and works with the current 720 point corpus.
- Cross-encoder reranker: higher precision, but needs a second model in the hot path on a CPU host.
  The lexical reranker is a bounded first step; a cross-encoder can be added behind the same
  interface after measurement.
- LLM query planner: handles free-form intent better, but adds a provider call per question and
  shared quota risk. The current planner is deterministic and testable.
- Separate microservice per module: unnecessary for the current load. Modules stay in-process
  behind functions and dataclasses until independent scaling is measured.

## Consequences

Benefits: hybrid retrieval can recover exact fee and product matches; per-bank fan-out is explicit
in a testable plan; every request records the active strategy; rollback is a configuration change.
Trade-offs: lexical retrieval reads payloads per request, so latency grows with collection size.
Hybrid latency includes one dense search and one scroll. RRF scores are not cosine scores, so any
downstream absolute score threshold must be revisited per strategy.
Risks: the frozen evaluation has not yet been rerun with hybrid and rerank enabled. ADR-0015 still
requires that comparison before declaring a gain. The lexical reranker is a feature model, not a
cross-encoder.

## Evidence

- `services/retrieval/app/strategies.py`
- `services/retrieval/app/retriever.py`
- `services/retrieval/app/main.py`
- `services/gateway/app/planner.py`
- `services/gateway/app/main.py`
- `tests/unit/test_retrieval_strategies.py`
- `tests/unit/test_gateway_planner.py`
- Live local probe on 2026-12-31: dense, lexical and hybrid each returned HTTP 200 for
  "HBL POS transaction fee"; hybrid returned 5 chunks with 30 dense and 30 lexical candidates.
- Frozen 50-question mock evaluation on 2026-12-31: dense citation hit 0.775, hybrid without
  rerank 0.875, hybrid plus lexical rerank 0.925; abstention accuracy 0.500 in all runs. Details:
  `docs/evidence/eval-retrieval-strategies.md`. Both fusion and reranking improve citation hit on
  this set; hybrid plus lexical rerank remains the configured default.
