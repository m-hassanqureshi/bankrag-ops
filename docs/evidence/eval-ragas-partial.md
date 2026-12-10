# Ragas partial run

Date: 2026-12-10. Host: the live EC2 demo instance. Runner: `scripts/run_ragas.py`, Aaliyan's
data flow, with the field and version fixes recorded below.

## What was measured

| Item | Value |
|---|---|
| Judge provider | gemini |
| Judge model | `gemini-3.5-flash-lite` |
| Judge embeddings | `models/gemini-embedding-001` |
| Questions collected | 50 |
| Answerable questions with a real answer | 32 |
| Questions judged by Ragas | 7 |
| Full run | no, judge free-tier quota exhausted |

Quality means over the seven judged answers:

| Metric | Mean |
|---|---|
| answer_relevancy | 0.9137 |
| faithfulness | 0.8333 |
| context_precision | 0.8611 |
| context_recall | 1.0000 |
| answer_correctness | 0.8527 |
| noise_sensitivity | null, not part of EVAL-02 |

Seven samples is a smoke-level result, not a quality claim for the whole set. It shows the runner
produces non-null Ragas metrics on the live stack. It does not establish set-wide quality.

## Why only seven

The Gemini free tier allows a small number of requests per model per day. The first two-question
smoke returned real scores, then later batches returned 429. The earlier runner version saved
those quota failures as empty scores, so the checkpoint treated the rest as done. That is fixed:
batches of five, a pause between batches, and only rows with at least one non-null score are
checkpointed.

A later 50-question run collected answers while both provider circuits were open from the daily
Groq token cap, so none of its rows were judgeable. That run is not used.

## Deterministic fields are not used from this file

The citation-hit and abstention fields in `eval-ragas-partial.json` come from a collection window
where provider calls were failing, so they are not comparable to the baseline. Use
`docs/evidence/eval-real-aws.json` for deterministic metrics and this file only for the seven
judged quality rows.

## To finish after quota resets

```bash
# on the host, from /opt/bankrag-ops
sudo docker exec ragas-env python scripts/run_ragas.py \
  --questions questions.jsonl --limit 50 --config ragas-aws-v4
```

The checkpoint is `data/eval/.ragas-checkpoint-ragas-aws-v4.json`. Rows with real scores are kept;
all-null rows are retried. At roughly five judge calls per answer, 32 answers need about 160 calls
against the free tier, so expect several pauses.

## Fixes made to Aaliyan's runner

| Problem | Fix |
|---|---|
| `reference` got a list, `reference_answer` is not a Ragas field | pass `reference_contexts` the page list and `reference` the answer string |
| LangChain 1.x broke Ragas 0.2 imports | pin the 0.3 line plus matching `langchain-openai` |
| `text-embedding-004` returns 404 | default to `models/gemini-embedding-001`, configurable |
| all-null batches checkpointed as done | batch judging, save only rows with a real score |
