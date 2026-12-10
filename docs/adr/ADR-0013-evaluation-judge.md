# ADR-0013: Evaluation Judge

- Status: Accepted
- Date: 2026-12-10

## Context

EVAL-01 requires an automated Ragas pipeline over the full evaluation set. EVAL-02 requires Answer
Relevancy, Faithfulness, Context Precision, Context Recall and Answer Correctness, all of which are
LLM-judged in Ragas. EVAL-07 requires the judge to use a different provider or model from generation.
EVAL-08 requires runs to be resumable per question and capped to the verified provider quota, because
a free tier cannot finish a full grid in one session.

The cost model is arithmetic, not guesswork: a run needs one judge call per question per metric, and
EXP-02 requires every configuration to be indexed and evaluated. A grid therefore multiplies
questions by metrics by configurations, and the quota is shared per organisation or project
(LOAD-06).

Judging with the generation provider would be wrong twice: it violates EVAL-07 and it puts evaluation
traffic in direct competition with the user path and with the load tests, on the same allowance.

## Decision

Ragas as the evaluation framework, with a configurable judge provider that is distinct from the
generation provider (EVAL-07). Provider and model come from `.env`; nothing is hardcoded.

| Constraint | Implementation |
|---|---|
| Judge provider | configured, different from the generation provider |
| Resumability | per-question checkpoint keyed by config ID plus question ID (EVAL-08) |
| Quota cap | read from `docs/spec/llm-limits.md` (verified quotas, LOAD-06) |
| Budgeting | questions x metrics x configurations, computed before the run and written into the run config |
| Latency | application instrumentation, not Ragas timings (EVAL-03) |
| Persistence | per-question scores plus config, corpus hash, eval-set version, timestamp (EVAL-05) |
| Missing values | nullable, never filled with a placeholder or an estimate |

If the computed budget exceeds the verified quota, the grid is reduced. Questions are the last thing
cut, because the evaluation set is the measurement instrument; configurations and metrics are reduced
first and the reduction is recorded in the run config.

Every run writes a completeness field: questions attempted, questions scored, failures with reason.
A partial run is a valid artefact and is labelled as partial rather than silently reported as a full
run.

Scores stay null until measured. No illustrative numbers from the assignment table (which section 7.2
itself labels as illustrative) enter a result file, per assumption A-12.

## Alternatives

- Judge on the same provider as generation. One key, one quota, simplest configuration, but violates
  EVAL-07 and couples evaluation cost to user traffic. Rejected.
- Smaller local judge model on CPU. No quota and no network dependency, but judge quality is
  unverified for these metrics, and CPU contention with embedding would slow both evaluation and any
  concurrent ingestion. Kept as a fallback if quota exhaustion blocks a run.
- Human scoring only. Highest quality, but 50 or more questions across a grid of configurations is
  not feasible in the time available, and EVAL-01 requires automation. Retained for spot checks of
  sampled judge decisions.
- DeepEval. Comparable framework with a similar metric set. Rejected for switching cost and because
  Ragas is the named framework in the assignment; noted as fallback if metric instability appears.
- Computed metrics without a judge (lexical overlap, citation presence). Cheap and deterministic, but
  cannot measure faithfulness or answer correctness. Useful as sanity checks alongside, not instead.

## Consequences

Benefits: evaluation traffic cannot starve the user path; a provider outage or quota exhaustion
degrades into a partial run rather than a lost session; results carry the config and corpus hash that
make them reproducible; a nullable score makes "not measured" visible instead of disguised.

Trade-offs: two providers to configure and monitor, and a judge model that may change under a stable
name, which shifts scores between runs. Cross-provider judging adds a second definition of quality to
explain in the report. Resumability means result files are often partial, so readers must check the
completeness field before comparing.

Risks:
- Quota exhaustion mid-grid. Mitigation: pre-run budget, resumable checkpoints, capped grid, and
  separate allowance for evaluation (A-09).
- Judge drift after a provider model update. Mitigation: pin model identifiers where possible and
  record the resolved judge model per run.
- Unstable metrics on small samples. Mitigation: report per-question spread, not only means, and label
  any configuration with fewer scored questions than planned.
- Resumed runs mixing configurations. Mitigation: the checkpoint key includes the config ID, so a
  resume cannot pull scores from a different collection or chunking setting.

## Evidence

Requirements: EVAL-01, EVAL-02, EVAL-03, EVAL-04, EVAL-05, EVAL-06, EVAL-07, EVAL-08, EXP-02,
LOAD-06.
Spec: `docs/spec/requirements.md` (EVAL block, EXP-02, LOAD-06, LOAD-08), `docs/spec/llm-limits.md`
(quota source, to be created under LOAD-06), `docs/spec/assumptions.md` (A-06, A-09, A-12).
