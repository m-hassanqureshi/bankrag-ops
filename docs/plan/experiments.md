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


## 7. Results recorded 2026-12-10 (mock LLM)

Full evaluation set, 50 questions, 40 answerable, version eval-v1. Citation hit means the returned
citations include the reference document and page. Quality metrics are null because no judge was
configured. Every run below uses the same set, so differences of one or two questions are noise.

| Config id | Chunk | Overlap | Top-k | Collection | Chunks | Citation hit | Latency avg | Note |
|---|---|---|---|---|---|---|---|---|
| cfg-512-10-5 | 512 | 10 percent | 5 | chunks | 398 | 0.800 | 72.8 ms | baseline |
| cfg-256-10-5 | 256 | 10 percent | 5 | chunks_256 | 584 | 0.825 | 86.5 ms | one more hit than baseline, 47 percent more vectors |
| cfg-512-0-5 | 512 | 0 percent | 5 | chunks_512_o0 | 391 | 0.775 | 81.4 ms | one fewer hit than baseline |
| cfg-512-20-5 | 512 | 20 percent | 5 | chunks_512_o20 | 410 | 0.825 | 85.6 ms | one more hit than baseline |
| cfg-512-10-3 | 512 | 10 percent | 3 | chunks | 398 | 0.725 | 69.0 ms | three fewer hits |
| cfg-512-10-10 | 512 | 10 percent | 10 | chunks | 398 | 0.900 | 71.7 ms | four more hits, latency unchanged under mock |
| cfg-1024-10-5 | 1024 | 10 percent | 5 | none | 0 | n/a | n/a | failed: exceeds the 512 token input window of bge-small-en-v1.5 |

Findings:

1. Top-k is the factor that moves citation coverage: 0.725 at 3, 0.800 at 5, 0.900 at 10. Under the
   mock provider the latency difference is negligible, so 10 is the better default for citation
   coverage; a real provider would pay for the extra context tokens and that trade must be measured
   with a key.
2. Chunk size and overlap move results by one or two questions out of forty. 256 and 20 percent
   overlap each hit 0.825 against 0.800 baseline, but the 256 index carries 47 percent more vectors
   for that one question. No recommendation is made from this sample size.
3. Chunk size 1024 tokens cannot be embedded by the chosen model. The embedding service rejects the
   request and ingestion fails per document. Raising the size needs a truncation policy or a model
   with a longer window, which is an ADR-level change, not a config flag.
4. The SBP guidelines document was removed from every collection after the text quality gate found a
   broken font mapping. Chunk counts above are post removal.

## 8. What remains unmeasured

| Gap | Why | Next step |
|---|---|---|
| Ragas quality metrics | no judge provider configured | supply a key different from the generation provider, rerun the same runner |
| Answer correctness against reference text | reference answers exist, judge absent | Ragas or a deterministic exact-match layer |
| Real provider latency and cost | mock only | repeat top-k 3, 5, 10 with a real model |
| Full grid of 9 configurations | only five configurations measured | run the remaining overlap and size combinations |


## 9. Entity grounding check, 2026-12-10

A deterministic pre-generation check requires proper nouns, quoted phrases and numbers from the
question to appear in the retrieved chunks. It abstains with OUT_OF_SCOPE when one is missing. Code:
services/generation/app/grounding.py, unit tests in 	ests/unit/test_grounding.py, flag
GROUNDING_CHECK_ENABLED, default off.

| Setting | Citation hit | Abstention accuracy | False abstentions | Run |
|---|---|---|---|---|
| off (default) | 0.800 | 0.500 | 1 | eval_run-6558f59ea35f.json |
| on | 0.750 | 0.600 | 3 | eval_run-abf6779e2ca7.json |

Verdict: net negative at this scale. It recovered one unanswerable question (5 of 10 to 6 of 10
abstentions correct) but suppressed two answerable ones and introduced three false abstentions,
because valid cross-document questions name banks whose names are absent from the retrieved chunk
text. Left disabled. A narrower variant, checking only place names and numbers, is the next
candidate.
