# ADR-0022: OCR fallback for pages without a usable text layer

- Status: Accepted (amended by ADR-0024)
- Date: 2026-12-31

## Context

The UBL Deposit Terms PDF has pages that produced no text or `(cid:)` glyph placeholders.
Some are English pages with broken font mapping; pages 8-11 and 13-14 are scanned Urdu images.
The pipeline must not silently drop content, and English OCR gibberish must not enter the index.

## Decision

- Parser v5 renders pages with `pypdfium2` and runs Tesseract through `pytesseract` when a
  page is empty or contains three or more `(cid:)` placeholders.
- OCR text is accepted only when it reads as plausible English prose: lowercase words of
  length three or more must be at least half the tokens and at least three common English
  words must appear. Rejected OCR leaves the page empty.
- The ingestion Docker image installs `tesseract-ocr`. Pages recovered by OCR and still-empty
  pages are recorded in document metadata; the pipeline logs both.
- `(cid:)` placeholders are stripped during text normalisation. On documents with five or
  more pages, pages under 120 characters after cleaning are treated as empty.

## Alternatives

- ColPali visual embeddings: deferred. It needs a new multimodal model, multi-vector schema and
  retrieval contract, so it is a separate architecture change.
- Urdu Tesseract plus the current English embedding model: rejected because `bge-small-en-v1.5`
  cannot represent Urdu, so the chunks would be unretrievable by English queries.
- Accept all OCR output: rejected; English OCR of the Urdu scans adds noise to the index.

## Consequences

- English pages with broken font mapping are recovered. The UBL Deposit Terms document went
  from 15 chunks with garbled text to 12 clean chunks covering pages 1-6.
- The Urdu pages remain unindexed until Urdu OCR with a multilingual embedding model, or a
  visual embedding model, is added.
- OCR adds render and Tesseract latency only on affected pages.

## Evidence

- `services/ingestion/app/parser.py`, `services/ingestion/Dockerfile`,
  `services/ingestion/requirements.txt`.
- `tests/unit/test_parser.py` OCR acceptance and rejection tests.
- `docs/evidence/eval-v2-refinement.md`.
