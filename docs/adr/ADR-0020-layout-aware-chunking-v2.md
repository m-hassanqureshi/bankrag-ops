# ADR-0020: Layout-aware PDF extraction and chunker v2

- Status: Accepted
- Date: 2026-12-31
- Amends: ADR-0007

## Context

The 2026-12-10 baseline indexed 398 chunks from five legible PDFs. Diagnostics after the
live transcript showed four quality problems:

- pypdf plain-text extraction scrambled table columns, so fee values were detached from their
  labels (for example, UBL POS charges and HBL card fee tables).
- The heading rule ran before the table-row rule, so numbered fee rows became tiny
  heading-only chunks. HBL's schedule had 103 chunks under 30 tokens and 30 duplicate hashes.
- Chunks were embedded as raw fragments without title or section context.
- The UBL Key Fact Statement included Urdu text and duplicated boilerplate, and the SBP
  guideline copy on UBL's domain was unparseable.

## Decision

- Parser v4 extracts page text with `pdfplumber` layout mode and falls back to `pypdf` layout
  then plain mode. Runs of four or more internal spaces become a `|` column separator before
  whitespace collapse. Replacement glyphs `U+FFFD` become apostrophes. Pages with no text are
  recorded in document metadata and logged as a warning. `PARSER_VERSION` is
  `ingest-parser-v4`.
- Chunker v2 (`ingest-chunker-v2`) merges numbered rows inside a table, joins consecutive
  heading lines, folds heading-only sections into the next body section, drops exact duplicate
  chunks by content hash, merges small chunks forward within the token budget, and splits only
  tables larger than the chunk budget by rows while repeating the header row. Small tables stay
  whole. Oversized flags now apply only to a table row or block that cannot be split.
- Ingestion profile defaults change to chunk size 384, overlap 0.15, minimum chunk 60, and
  config id `ingest-default-v2`, leaving room under the 512-token window of
  `bge-small-en-v1.5`.
- Embedding input is prefixed with document title and section (each capped at 80 characters).
  Stored chunk text and payload stay unchanged.
- The UBL Schedule of Charges (July to December 2026) and a readable JS Bank-hosted copy of
  the SBP Guidelines for Business Conduct were added to the manifest.

## Alternatives

- Keep table chunks whole at any size: rejected because multiple chunks exceeded the embedding
  window after layout extraction; tail content was silently truncated.
- Split tables at sentence or token boundaries: rejected because it destroys row semantics.
- Keep the existing UBL-hosted SBP PDF and add OCR: deferred; the JS-hosted copy has a clean
  text layer and avoids a new runtime dependency. OCR remains an open gap for UBL Deposit
  Terms pages 8 to 11 and 13 to 14.
- Add title and section to stored chunk text: rejected because it would duplicate context in
  prompts and citations; prefixing only the embedding input is enough.

## Consequences

- Re-indexing is required. New chunk ids, text, and vectors replace the old points in the same
  collection through stale-chunk deletion.
- Table text is now readable in prompts and embeddings, but layout mode is slower and emits
  warnings for rotated text.
- Chunk counts changed from 398 to 724 across seven documents.
- The two-minute diagnostic script and unit tests cover table splitting, heading merging,
  duplicate drops, and comparison fan-out.

## Evidence

- `tests/unit/test_chunking.py`, `tests/unit/test_parser.py`: 148 unit tests pass.
- `docs/evidence/eval-v2-refinement.md` and `docs/evidence/eval-v2-run.json`.
- Chunk diagnostics on 2026-12-31: HBL schedule small chunks fell from 103 under 30 tokens to a
  handful; all ingested documents produced zero errors.
