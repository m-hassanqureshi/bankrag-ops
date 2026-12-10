# Experiment Plan

Covers EXP-01 to EXP-04 and feeds the report tables. No result in this file is real until a run
file exists; the tables below are empty templates.

## 1. Factors

| Factor | Levels | Cost per level | Requirement |
|---|---|---|---|
| Chunk size (tokens) | 256, 512, 1024 | one full re-index per level | EXP-01 |
| Chunk overlap | 0%, 10%, 20% | one full re-index per level | EXP-01 |
| Top-k | 3, 5, 10 | no re-index, query time only | EXP-01 |
| Retrieval mode | dense only, reranked (bonus) | reranker only if BON-02 approved | EXP-01, ADR-0009 |
| Judge provider | one, fixed | must differ from generation | EVAL-07 |

Embedding model and LLM swaps are excluded from the core grid because every swap multiplies index
or judge cost beyond the free-tier quota. They are listed as bonus arms.

## 2. Config identifiers

Format: `cfg-<chunk>-<overlap>-<topk>-<retrieval>`, for example `cfg-512-10-5-dense`.
Every run file records: config id, collection name, chunk size, overlap, top-k, embedding version,
prompt version, rail version, corpus hash, eval set version, judge provider, host spec.

## 3. Grid

Core grid, 9 runs, derived from the trailing digit grouping to stay inside the judge quota:

| Config id | Chunk | Overlap | Top-k | Retrieval | Collection |
|---|---|---|---|---|---|
| cfg-256-0-3-dense | 256 | 0 | 3 | dense | coll-256-0 |
| cfg-256-10-5-dense | 256 | 10 | 5 | dense | coll-256-10 |
| cfg-256-20-10-dense | 256 | 20 | 10 | dense | coll-256-20 |
| cfg-512-0-3-dense | 512 | 0 | 3 | dense | coll-512-0 |
| cfg-512-10-5-dense | 512 | 10 | 5 | dense | coll-512-10 |
| cfg-512-20-10-dense | 512 | 20 | 10 | dense | coll-512-20 |
| cfg-1024-0-3-dense | 1024 | 0 | 3 | dense | coll-1024-0 |
| cfg-1024-10-5-dense | 1024 | 10 | 5 | dense | coll-1024-10 |
| cfg-1024-20-10-dense | 1024 | 20 | 10 | dense | coll-1024-20 |

The pairing of overlap and top-k per row keeps run count low while still spanning three levels of
each factor. A full cross product is a bonus arm and only runs if the verified quota allows it.

## 4. Run order

| Step | Action | Why |
|---|---|---|
| 1 | Build all three collections at 0 overlap, chunk 256, 512, 1024 | index cost paid once, in the order most likely to fail early |
| 2 | Index overlap variants | reuses the parser and chunker, isolates overlap effect |
| 3 | Run eval on chunk 512, overlap 10, top-k 5 | baseline, seeds the report |
| 4 | Sweep top-k on the baseline collection | cheapest factor, no re-index |
| 5 | Run remaining configs | resumable, may span days |
| 6 | Optional bonus arms | only after core grid completes |

Each step ends with a committed results file. Runs are resumable per question (EVAL-08), so a quota
exhaustion pause does not lose work.

## 5. Result storage

| Artifact | Path | Content |
|---|---|---|
| Per-question scores | `services/evaluation/results/eval_<config>.json` | question id, category, answer, citations, scores, latency, abstained |
| Abstention report | `services/evaluation/results/abstention.json` | unanswerable and irrelevant categories scored separately |
| Summaries | `services/evaluation/results/summary.csv` | one row per config, metrics plus metadata |
| Run log | `docs/evidence/eval-runs.md` | command, host, provider, quota state, failures |
| Figures | `docs/report/figures/` | generated from the CSVs only |

## 6. Empty result tables

### 6.1 Quality and latency

| Config | Faithfulness | Answer relevancy | Context precision | Context recall | Answer correctness | Avg latency s | P95 latency s |
|---|---|---|---|---|---|---|---|
| cfg-256-0-3-dense | | | | | | | |
| cfg-256-10-5-dense | | | | | | | |
| cfg-256-20-10-dense | | | | | | | |
| cfg-512-0-3-dense | | | | | | | |
| cfg-512-10-5-dense | | | | | | | |
| cfg-512-20-10-dense | | | | | | | |
| cfg-1024-0-3-dense | | | | | | | |
| cfg-1024-10-5-dense | | | | | | | |
| cfg-1024-20-10-dense | | | | | | | |

### 6.2 Resource and cost

| Config | Index time s | Index CPU peak % | Query CPU peak % | Qdrant storage MB | Input tokens | Output tokens | Estimated cost USD |
|---|---|---|---|---|---|---|---|
| cfg-512-10-5-dense | | | | | | | |

### 6.3 Abstention

| Config | Unanswerable correct / total | Irrelevant correct / total | False abstentions on answerable | Notes |
|---|---|---|---|---|
| cfg-512-10-5-dense | | | | |

## 7. Analysis rules

- Compare only configs measured on the same host spec and the same corpus hash.
- Report the trade-off, not the winner only: quality change against latency, tokens, and cost.
- Differences smaller than run-to-run variance are reported as no difference, and variance is
  measured by repeating the baseline twice.
- Illustrative numbers from assignment §7.2 are never used.

## 8. Quota guard

Before starting, read `docs/spec/llm-limits.md`. Compute
`budget = questions x metrics x configs` and compare against the verified judge quota. If the budget
exceeds the quota, reduce the grid and record the reduction in `docs/evidence/eval-runs.md`.
