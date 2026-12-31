# ADR-0007: Chunking Strategy

- Status: Accepted (amended by ADR-0020)
- Date: 2026-12-10

## Context

ING-02 requires configured chunk size and overlap with `doc_id`, `bank`, `doc_type`, `effective_date`,
`page`, `section` and `content_hash` attached. QRY-04 requires prompts built from retrieved context
under a bounded token budget, so chunk size and prompt budget are the same arithmetic problem.
EXP-01 varies chunk size (256, 512, 1024) and overlap (0, 10, 20 percent), which means chunking has
to be a parameterised function, not a fixed pipeline stage.

The corpus mixes prose (clauses, definitions) with tables (schedules of charges, fee slabs, profit
rates). A fixed character window splits a table row across two chunks, and the fragment that lands
in retrieval then cites a number with no header to explain it. Section-aware splitting also matters
for citation quality: QRY-06 requires `page` and `section` on every citation, and a chunk that
spans two sections cannot honestly carry one label.

Token counting must match the embedding model, otherwise "512 tokens" means nothing and the prompt
budget is violated silently (ADR-0004).

## Decision

Token-based recursive chunking with section awareness, in three stages.

1. Parse and normalise the document, keeping page markers and heading structure (ING-01).
2. Split on structure first: headings, numbered clauses, and table boundaries. Tables are kept
   intact as a unit. A table larger than the budget becomes its own chunk with `oversized=true`
   rather than being cut mid-row.
3. Pack segments into chunks of the configured size with the configured overlap, never crossing a
   section boundary unless a single section exceeds the budget, in which case it splits recursively
   on paragraph, then sentence, then token boundary.

Defaults: 512 tokens, 10 percent overlap. These are experiment parameters, not claims about the best
setting, and EXP-01/EXP-02 are what decide which configuration is reported.

Token counting uses the embedding model's tokenizer. Configuration is in `.env`:

| Setting | Nature |
|---|---|
| chunk size | config value, set in .env, swept by EXP-01 |
| overlap percentage | config value, set in .env, swept by EXP-01 |
| minimum chunk size | config value, set in .env |
| tokenizer id | must match `embedding_version` (ADR-0004) |

Every chunk carries `doc_id`, `bank`, `doc_type`, `effective_date`, `page`, `section`,
`chunk_index`, `content_hash`, `embedding_version` and `chunker_version` (ING-02). `chunk_index` is
scoped to the document, and `content_hash` is the dedup key for upsert (ING-06).

Chunker changes are versioned. A change to size, overlap or splitting rules produces a new
`chunker_version` and a new collection (EXP-02), never a silent re-chunk of an existing one.

## Alternatives

- Fixed character windows. Trivial and fast, but cuts clauses and tables at arbitrary points, and
  character length is a poor proxy for model tokens, so the prompt budget cannot be trusted.
- Sentence windows. Respects sentence boundaries, but sentence length varies widely, chunks become
  inconsistent in cost, and section context is lost unless carried separately.
- Semantic chunking by embedding similarity between sentences. Can produce coherent boundaries, but
  needs embedding calls before indexing, doubles ingestion cost, is hard to explain in the report,
  and its benefit here is unmeasured.
- Whole document as one chunk. Preserves context completely, exceeds any sane prompt budget, hurts
  precision, and makes citation useless because the only page reference is the document.
- Layout-aware PDF extraction with a heavy document model. Better table fidelity, but adds a large
  dependency and an unverifiable improvement within the time budget.

## Consequences

Benefits: chunks align with clauses and sections, so citations point at something a reader can find;
tables stay readable as units; the token budget matches the embedding tokenizer; size and overlap are
real knobs for EXP-01 rather than constants.

Trade-offs: smaller chunks raise precision and count, which raises ingestion time, embedding calls and
Qdrant point count. Larger chunks improve context recall but cost prompt tokens and dilute precision.
Overlap duplicates text, so vector count is above the true text volume. Table chunks can exceed the
budget, which the prompt builder must tolerate by trimming other context, not by cutting the table
(QRY-04).

Risks:
- A splitter that silently drops text loses recall with no error. Mitigation: a unit test asserting
  character or token coverage above a configured floor for a fixture document.
- Section detection fails on a scanned or badly tagged PDF. Mitigation: fall back to page boundaries
  and mark the chunk as `section=unknown`, and count how often that happens in ingestion metrics.
- Overlap makes dedup harder. Mitigation: dedup is keyed on `content_hash` of the chunk, so overlap
  across neighbouring chunks is intended duplication, not a bug.
- Changing chunking mid-experiment invalidates earlier numbers. Mitigation: `chunker_version` and a
  per-config collection (EXP-02, EXP-04).

## Evidence

Requirements: ING-02, EXP-01, EXP-04, QRY-04, MON-08.
Spec: `docs/spec/requirements.md` (ING-02, ING-06, QRY-04, EXP-01, EXP-04, MON-08),
`docs/spec/assumptions.md` (A-05, A-12).
