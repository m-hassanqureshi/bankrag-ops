# Retrieval Strategy Evaluation, 2026-12-31

## Setup

- Evaluation set: `data/eval/questions.jsonl`, 50 questions, eval-v1.
- Provider: mock LLM, prompt-v2, top-k 10, 720 indexed chunks in collection `chunks`.
- Comparing runs were sequential on the same local stack:
  - dense: `RETRIEVAL_STRATEGY=dense`, `RETRIEVAL_RERANK_ENABLED=false`
  - hybrid without rerank: `RETRIEVAL_STRATEGY=hybrid`, `RETRIEVAL_RERANK_ENABLED=false`
  - hybrid with lexical rerank: `RETRIEVAL_STRATEGY=hybrid`, `RETRIEVAL_RERANK_ENABLED=true`,
    lexical reranker, lexical cache TTL 30 s
- All runs use the same gateway planner and corpus snapshot. No model, prompt, chunker or
  collection changed between runs.

## Results

| Config | Citation hit | Abstention accuracy | False abstentions | Wall latency avg ms | Retrieval stage avg ms | Result file |
|---|---|---|---|---|---|---|
| dense | 0.775 | 0.500 | 1 | 109.1 | 3.6 | `docs/evidence/eval-dense-run.json` |
| hybrid without rerank | 0.875 | 0.500 | 1 | 173.0 | 8.3 | `docs/evidence/eval-hybrid-no-rerank-run.json` |
| hybrid + lexical rerank | 0.925 | 0.500 | 1 | 169.7 | 7.9 | `docs/evidence/eval-hybrid-run.json` |
| hybrid + lexical rerank + parent expansion | 0.925 | 0.500 | 1 | 183.7 | not isolated | `docs/evidence/eval-expand-context-run.json` |

Per category citation hits for hybrid: simple_factual 13/15, complex_conditional 10/10,
cross_document 9/10, exclusions 5/5. Dense hits: simple_factual 10/15, complex_conditional 8/10,
cross_document 9/10, exclusions 4/5.

The first question in each run is a cold-start outlier (dense 636.6 ms, hybrid 878.0 ms).
The wall latency average includes container HTTP overhead; the retrieval stage average is the
Qdrant and lexical work reported in gateway timings. Hybrid adds one dense search per task and a
cached payload scroll for lexical BM25.

## Interpretation

Hybrid retrieval plus lexical reranking improves citation hit rate by 15 percentage points on the
same frozen set. The hybrid without reranker arm scores 0.875, so BM25 fusion accounts for 10
points and the lexical reranker accounts for 5 points in this sample. Abstention behaviour is
unchanged because the mock provider never emits the no-answer token; abstention accuracy remains
a deterministic NO_CONTEXT result.

The comparison is one run per arm on a 50-question set. A one-question difference is noise at this
sample size; the 7.5-question gap between dense and hybrid with rerank is larger than that band.
Bounded parent expansion produced the same citation hit rate as hybrid plus rerank and raised
wall latency from 169.7 ms to 183.7 ms. It remains off by default.

The lexical reranker is deterministic and adds no model dependency. An optional cross-encoder
backend exists behind `RETRIEVAL_RERANKER_BACKEND=cross_encoder`, with lexical fallback when
`fastembed` or the model is unavailable. It was not measured in these runs.

## Commands

- Dense run: set `RETRIEVAL_STRATEGY=dense` and `RETRIEVAL_RERANK_ENABLED=false` for gateway and
  retrieval, then run `python scripts/run_eval.py --questions questions.jsonl --limit 50 --version eval-v1`.
- Hybrid run: set `RETRIEVAL_STRATEGY=hybrid` and `RETRIEVAL_RERANK_ENABLED=true`, then rerun the
  same command.
