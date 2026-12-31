# ADR-0009: Reranking Scope

- Status: Accepted (amended by ADR-0023)
- Date: 2026-12-10

## Context

QRY-03 requires top-k retrieval with scores and payloads. Nothing in the core requirement set asks
for a reranker. BON-02 offers hybrid dense plus sparse retrieval or a reranker as bonus work, and
assumption A-10 keeps bonus work out of milestones M0 to M6.

The demo host is CPU only (ADR-0011) and already hosts three Qdrant nodes in the cluster profile
(ADR-0003), the embedding service (ADR-0004) and the generation service. A cross-encoder reranker is a
second model in the hot path, on the same cores, for every query.

A reranker also changes what the evaluation measures. If it were added to the core pipeline after the
baseline numbers exist, the earlier numbers would describe a system that no longer exists.

## Decision

The core pipeline is dense retrieval only, with configurable top-k. No reranker, no hybrid sparse
arm, no provider rerank call in the core milestones.

| Element | Core decision |
|---|---|
| Retrieval | Qdrant dense search, metadata filters, top-k config value, set in .env |
| Fusion | none |
| Reranker | not present in the core pipeline |
| Scoring | cosine similarity from normalised embeddings (ADR-0004) |
| Bonus path | BON-02, separate collection, separate result file |

If BON-02 runs, it is evaluated against the frozen dense baseline using the same evaluation set
version and the same corpus snapshot hash (EVAL-02, EXP-02). Results are written to
`services/evaluation/results/eval_rerank.json` and are never merged into baseline figures.

Any reranker experiment must state the model, the candidate depth (how many retrieved chunks are
reranked) and the added per-query cost in latency and CPU. Those values are measured, not estimated.

## Alternatives

- Cross-encoder reranker on CPU, for example a small BGE reranker. Best precision per unit of compute
  in published retrieval work, but it needs a second model resident and a forward pass over top-k
  candidates on the same CPU that serves embedding. Rejected for core, retained as BON-02.
- Provider rerank API. Removes local CPU cost, adds a paid dependency, another quota to record
  (LOAD-06), another credential and another failure mode, for an optional stage.
- Hybrid dense plus sparse retrieval now. Requires sparse vectors, a second scoring path and fusion
  weighting before a baseline even exists, which delays the measurable baseline and is bonus scope.
- Reranking only the top few candidates with a tiny model. Still requires the model in memory; RAM,
  not call count, is the binding constraint on this host.
- LLM-based relevance scoring of top-k. Reuses the provider interface, but consumes generation quota
  and adds a full model round trip per query, which conflicts with the latency target for interactive
  questions.

## Consequences

Benefits: one model in the hot path, so latency attributes cleanly to embedding, retrieval and
generation (MON-04); a smaller memory footprint on a constrained host; a baseline that is simple to
describe and to reproduce; the decision itself is evidence for the report's trade-off discussion
(EXP-03).

Trade-offs: context precision may be lower than a reranked system, which shows up as weaker Context
Precision and Faithfulness rather than as an error, so it is easy to miss without the evaluation
pipeline. Top-k tuning carries more weight, and a slightly wrong top-k has a larger effect than it
would with a reranker behind it.

Risks:
- A reviewer expects a modern RAG stack to include reranking. Mitigation: the report states the
  decision, its reason and, if BON-02 runs, the measured delta.
- Weak retrieval hides behind decent generation. Mitigation: report Context Recall and Context
  Precision separately (EVAL-02) rather than only end-to-end answer scores.
- Later pressure to add a reranker without measurement. Mitigation: this ADR is the gate; adding one
  requires either BON-02 evidence or a superseding ADR.

## Evidence

Requirements: QRY-03, BON-02, EVAL-02, EXP-01.
Spec: `docs/spec/requirements.md` (QRY-03, BON-02, EVAL-02, EXP-01, EXP-03),
`docs/spec/assumptions.md` (A-02, A-07, A-10).
