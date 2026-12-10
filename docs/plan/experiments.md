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


## 7. Results recorded 2026-12-10 (smoke scale, mock LLM)

These runs used the six-question smoke set (data/eval/smoke.jsonl), four answerable questions, so
citation hit rate has a denominator of four. They validate the harness and expose constraints. They
do not rank configurations. Quality metrics are null because no judge was configured.

| Config id | Chunk | Overlap | Top-k | Collection | Chunks | Citation hit | Abstention | Latency avg | Note |
|---|---|---|---|---|---|---|---|---|---|
| cfg-256-10-5 | 256 | 10 percent | 5 | chunks_256 | 1030 | 1.00 | 0.50 | 177.3 ms | indexed and evaluated |
| cfg-512-10-5 | 512 | 10 percent | 5 | chunks | 623 | 1.00 | 0.50 | 80.2 ms | baseline |
| cfg-512-0-5 | 512 | 0 percent | 5 | chunks_512_o0 | 616 | 1.00 | 0.50 | 178.7 ms | no overlap |
| cfg-512-20-5 | 512 | 20 percent | 5 | chunks_512_o20 | 635 | 1.00 | 0.50 | 235.8 ms | double overlap |
| cfg-512-10-3 | 512 | 10 percent | 3 | chunks | 623 | 1.00 | 0.50 | 162.2 ms | single run, cold start not excluded |
| cfg-512-10-10 | 512 | 10 percent | 10 | chunks | 623 | 1.00 | 0.50 | 72.1 ms | single run |
| cfg-1024-10-5 | 1024 | 10 percent | 5 | none | 0 | n/a | n/a | n/a | failed: text exceeds the 512 token input window of bge-small-en-v1.5 |

Findings:

1. Chunk size 1024 tokens cannot be embedded by the chosen model. The embedding service rejects the
   request and ingestion fails per document. Raising the size would require a truncation policy or a
   model with a longer window, which is an ADR-level change, not a config flag.
2. Top-k 3 versus 5 versus 10 does not change citation hit on four questions. The smoke set is too
   small to show a difference, and all three return the expected document and page.
3. Latency differences between runs are dominated by cold start and single-run noise. No latency
   ranking is claimed.
4. The harness is resumable and stores one JSON per run with per-question rows, so the full grid can
   run later without rebuilding anything.
