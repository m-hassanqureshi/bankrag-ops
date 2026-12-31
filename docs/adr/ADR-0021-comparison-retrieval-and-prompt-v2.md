# ADR-0021: Comparison retrieval fan-out and prompt v2

- Status: Accepted
- Date: 2026-12-31
- Amends: ADR-0015, ADR-0019

## Context

The live transcript showed three failure modes:

- "Compare fee structure of HBL UBL and SBP" produced NO_CONTEXT on every attempt with very low
  retrieval latency because the corpus had no SBP chunks and no UBL fee schedule, and retrieval
  was a single dense query that did not guarantee each bank was represented.
- "Which bank has highest fee for POS transaction" abstained even after fee-schedule content
  existed, because one unfiltered top-k list could omit one bank entirely.
- The prompt told the model to abstain when context was insufficient, but gave no rule for
  comparing banks, naming a bank with no supporting block, or refusing to rank a "best" bank.

## Decision

- Gateway default top-k rises from 5 to 10, matching the measured evaluation result in
  `docs/plan/experiments.md` section 7.
- Gateway detects bank names in the question. Two or more named banks trigger a per-bank
  filtered retrieval fan-out. Comparison words ("compare", "highest", "lowest", "which bank",
  "best", and similar) without named banks fan out across the known corpus banks HBL, UBL, and
  SBP. Results are interleaved per bank, deduplicated by chunk id, and capped at top-k.
- Prompt version `prompt-v2` adds four rules: answer per bank in comparisons, state when a
  named bank or product has no supporting context, do not recommend a best bank or financial
  advice, and answer each part of a multi-part question. `prompt-v1` remains supported for
  reproducibility.
- The SBP Guidelines document is now indexed. SBP is a regulator, so absence of retail fee
  schedules is expected and must be stated rather than filled in.

## Alternatives

- Increase top-k without fan-out: rejected because one bank can still dominate the candidate
  list.
- Hard filter to `doc_type=schedule_of_charges` for fee questions: rejected because
  cross-document questions also need wallet terms and deposit terms; fan-out keeps both.
- Let the model refuse best-bank questions on its own: rejected because the rule must be
  explicit in the prompt and evaluated.

## Consequences

- Comparison queries issue two or three retrieval calls. Average mock latency rose from 72.8 ms
  baseline to 115.1 ms in the final run.
- Citation hit rate on the frozen 50-question set was 0.875 in the layout-only build and
  0.750 in the latest pdfplumber and OCR build. Follow-up is needed on the pdfplumber build
  before treating the eval delta as final. Abstention
  scoring with the mock LLM remains 0.5 because the mock never emits NO_ANSWER; real-provider
  abstention was checked only on probe questions.
- A question mentioning only one bank still uses a single unfiltered retrieval; this is
  unchanged behaviour.

## Evidence

- `services/gateway/app/routing.py`, `services/gateway/app/main.py`.
- `tests/unit/test_gateway_routing.py`, `tests/unit/test_prompt_builder.py`.
- `docs/evidence/eval-v2-refinement.md`, `docs/evidence/eval-v2-run.json`.
- Real Groq probe on 2026-12-31: the POS comparison returned an answer naming UBL at 4.5% or
  PKR 150 and HBL at up to 4%, with citations and no abstention.
