# Evaluation Baseline

Date: 2026-12-10. Set: `data/eval/questions.jsonl`, version eval-v1, 50 questions. Runner:
`services/evaluation`, mock LLM, collection `chunks` with 398 points.

## Quotas

| Category | Required | Present |
|---|---|---|
| simple_factual | 15 | 15 |
| complex_conditional | 10 | 10 |
| cross_document | 10 | 10 |
| exclusions | 5 | 5 |
| unanswerable | 5 | 5 |
| irrelevant | 5 | 5 |

`python scripts/check_eval_set.py` ends with `eval set valid`.

## Results

Run file: `services/evaluation/results/eval_run-6558f59ea35f.json` (grounding check off, the default).

| Metric | Value |
|---|---|
| Questions | 50 |
| Answerable | 40 |
| Citation hit rate | 0.800 |
| Abstention accuracy | 0.500 (5 of 10) |
| False abstentions | 1 |
| HTTP failures | 0 |
| Latency average | 72.8 ms |
| Ragas metrics | null |

Per category citation hits:

| Category | Hits | Questions |
|---|---|---|
| simple_factual | 10 | 15 |
| complex_conditional | 9 | 10 |
| cross_document | 9 | 10 |
| exclusions | 4 | 5 |
| unanswerable | 2 of 5 abstained correctly | 5 |
| irrelevant | 5 of 5 abstained correctly | 5 |

An earlier run with the entity grounding check on (`eval_run-abf6779e2ca7.json`) gave citation 0.75,
abstention 0.60 and 3 false abstentions, which is why the check ships disabled.

## What this measures and what it does not

Citation hit checks the retrieved document and page, which is a retrieval measure. It does not judge
whether the answer text is correct, faithful or relevant. Those are the Ragas metrics, and they are
null because the demo used the mock LLM with no judge provider. Any statement about answer quality
from these numbers would be false.

## Verification status of the set

The 50 reference answers were extracted from chunk text and eight random items were spot-checked
against the cited pages on 2026-12-10. Human sign-off by the second team member is still pending, so
the set is `verified_by: assistant, chunk text evidence, human sign-off pending`.
