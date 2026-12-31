# ADR-0024: Bounded Parent Context Expansion and Urdu OCR Support

- Status: Accepted
- Date: 2026-12-31

## Context

Chunker v2 already stores `parent_chunk_id`, `prev_chunk_id` and `next_chunk_id` in every
Qdrant payload. Retrieval returned only child text, so a chunk from a long fee section could
lose the section head that introduced its label. UBL Deposit Terms pages 8-11 and 13-14 are
Urdu OCR scans. The parser rejected them because the OCR quality gate accepted only English
markers, and the ingestion image installed only the English Tesseract pack.

## Decision

1. Add optional bounded parent expansion in the retrieval service. When
   `RETRIEVAL_EXPAND_CONTEXT=true` or the request sets `expand_context=true`, the service
   fetches missing parent chunks by `parent_chunk_id` and appends at most
   `RETRIEVAL_EXPAND_CONTEXT_MAX_EXTRA` parents after the selected children. Parent scores are
   scaled to 0.9 of the child score. The default is `false` because the first evaluation run
   showed no citation gain and a wall-latency cost.
2. Extend retrieved chunk payload models with the three lineage fields so the generation
   boundary accepts expanded candidates without schema rejection.
3. Install `tesseract-ocr-urd` in the ingestion image and set the compose default OCR language
   to `eng+urd`. The parser accepts Urdu OCR text when the script has at least eight tokens and
   six word-like tokens, and it counts Arabic-script codepoints as readable in the printable
   ratio check.
4. Keep the multilingual embedding switch as a configuration step. FastEmbed 0.9.1 lists
   `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`,
   `intfloat/multilingual-e5-large` and `minishlab/potion-multilingual-128M`. Changing the
   embedding model requires a new collection or full reindex, so the default `bge-small-en-v1.5`
   model and existing collection remain unchanged in this decision.

## Alternatives

- Chunk-level parent text duplicated into every child payload: simple but increases index size
  and stale duplication on re-chunk. Fetching by id keeps one copy of each parent.
- Full section parent expansion without a cap: better recall on long clauses, but unbounded
  context growth and prompt budget pressure. Bounded expansion was chosen for a first measure.
- Switching the whole corpus to multilingual embeddings now: would change all retrieval scores
  and require rerunning every benchmark. The switch is left as an explicit reindex experiment.
- ColPali visual embeddings: handles layout and Urdu better but needs a multimodal embedding
  service, multi-vector collection schema and a separate retrieval path. Not adopted here.
  ADR-0025 records that ColPali, the cross-encoder and a multilingual embedding switch are outside
  the current GPU-free EC2 deployment scope.

## Consequences

Benefits: parent lineage is usable without reindex, expansion can be toggled per request, and
Urdu OCR can now produce text for pages that previously stayed empty. Trade-offs: the parent
fetch adds one Qdrant scroll when expansion is enabled; expanded chunks in the first evaluation
did not improve citation hit; Urdu pages still need a multilingual embedding experiment before
English queries can retrieve them reliably. Risks: accepting Urdu OCR text can admit noisy scans
if the token threshold is too low; the threshold is intentionally conservative.

## Evidence

- `services/retrieval/app/retriever.py`, `services/retrieval/app/strategies.py`
- `services/retrieval/app/main.py`, `services/gateway/app/main.py`
- `services/generation/app/models.py`
- `services/ingestion/app/parser.py`, `services/ingestion/Dockerfile`
- `tests/unit/test_retrieval_strategies.py`, `tests/unit/test_parser.py`
- Frozen 50-question evaluation with expansion enabled: citation hit 0.925, wall latency
  183.7 ms, result `docs/evidence/eval-expand-context-run.json`; hybrid without expansion was
  0.925 and 169.7 ms. Expansion is therefore off by default.
- Live retrieval probe with expansion enabled returned 4 chunks from top-k 3 with
  `expanded_chunks=1` and `expanded_chunks` reported in stats.
