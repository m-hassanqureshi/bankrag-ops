# RAG Refinement Evidence (v2), 2026-12-31

## Scope

Fixes for the live transcript failure modes: abstentions on fee comparison questions, poor
chunking of fee tables, missing UBL fee schedule and SBP guideline, and single-query retrieval.

## Corpus and index

- Manifest rows: 7. Documents ingested successfully: 7 of 7.
- Total chunks indexed: 724 (previous baseline: 398 from 5 documents).
- New sources: UBL Schedule of Bank Charges July to December 2026; JS Bank hosted copy of SBP
  Guidelines for Business Conduct for Banks.
- UBL Deposit Terms pages 8-11 and 13-14 remain image-only; the parser now records them in
  metadata and logs a warning instead of dropping them silently.

## Chunking diagnostics before and after

| Measure | v1 baseline | v2 layout-aware |
|---|---|---|
| HBL schedule small chunks under 30 tokens | 103 | 3 |
| HBL schedule duplicate content hashes | 30 | 0 |
| Table text columns | scrambled by pypdf plain mode | pipe-separated from layout gaps |
| UBL POS charge text | values separated from labels | `ATM Withdrawal, POS & E-commerce Charges 4.5% ...` in one chunk |
| SBP chunks | 0 (unparseable) | 92 |

## Unit and live checks

- `pytest tests/unit`: 148 passed, 1 warning, 0 failures (2026-12-31).
- Live local stack: qdrant, embedding, retrieval, generation, ingestion, gateway, evaluation,
  mockllm healthy.
- `scripts/ingest_manifest.py`: 7 documents, 0 failures.
- Frozen 50-question evaluation with mock LLM (latest run after pdfplumber and OCR ingest):
  - citation hit rate: 0.750 (earlier layout-only run 0.875; baseline 0.800)
  - abstention accuracy: 0.500 (mock never emits NO_ANSWER; irrelevant 5/5)
  - average latency: 110.5 ms (baseline 72.8 ms)
  - by category citation hits: simple_factual 9/15, complex_conditional 8/10,
    cross_document 9/10, exclusions 4/5, unanswerable 3/5, irrelevant 0/5
- Result file: `docs/evidence/eval-v2-run.json`.

## OCR and image-only pages

- Parser v5 adds Tesseract OCR fallback through `pypdfium2` and `pytesseract` when a page
  has no text or contains `(cid:)` glyph placeholders. Docker image installs `tesseract-ocr`.
- The UBL Deposit Terms image pages 8-11 and 13-14 are Urdu scans, not English. Tesseract
  with the English language pack returns gibberish and is rejected by an English-prose gate.
  Those pages remain empty and are listed in document metadata.
- OCR recovered English text on UBL Deposit Terms pages 1, 2, 4, and 5 where the font
  mapping was broken. UBL Deposit Terms now has 12 chunks covering pages 1-6.
- Follow-up needed: OCR with the Urdu pack plus a multilingual embedding model, or a visual
  embedding approach such as ColPali, before those Urdu pages can serve English queries.

## Real provider probes (Groq, qwen)

- "WHICH BANK HAS HIGHEST FEE FOR POS TRANSACTION": answered, no abstention, citations 10.
  Answer: UBL has the higher POS transaction fee at 4.5% of the transaction amount or
  PKR 150 whichever is higher; HBL POS fees up to 4% of the transaction amount.
- "CAMPARE FEE STRUCTURE OF HBL UBL AND SBP": answered, no abstention, citations 10. The
  answer begins with HBL's fee structure. SBP is a regulator and has no retail fee schedule,
  which prompt-v2 requires the model to state.
- "What fee does HBL charge for POS transactions?": answered, local POS free, international
  4% of transaction amount.

## Remaining gaps

- Real-provider abstention accuracy is not measured over the full 50-question set.
- UBL Deposit Terms pages 8-11 and 13-14 need OCR before their content can be retrieved.
- The real model output showed `?4?%`-style characters around numbers in terminal rendering;
  the saved JSON answer needs a spot check in the frontend before release.
