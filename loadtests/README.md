# Load tests

Covers: LOAD-01 to LOAD-08. See `docs/spec/test-plan.md` section 8 for the run matrix and the
metadata contract.

## Layout

| Path | Purpose |
|---|---|
| `mock_llm/` | Deterministic OpenAI compatible stub for infrastructure runs (LOAD-05) |
| `k6/query.js` | Query workload, 1 to 100 concurrent users |
| `k6/ingest.js` | Small ingestion fixture loop |
| `k6/run-all.sh` | Five workloads x three replica counts, one output file per run |
| `results/` | Run outputs. Empty until a run is executed |

## Run

```bash
# Mock LLM, mock mode, single host
cd loadtests/mock_llm
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 8090

# In another shell, from the repository root
GATEWAY_URL=http://localhost:8080 \
  PROFILE=loadtest \
  HOST_SPEC="<cpu model>, <cores> cores, <ram> GB, <disk>" \
  CORPUS_HASH="<hash>" \
  CONFIG_ID="<config id>" \
  LLM_MODE=mock \
  DURATION=60s \
  ./loadtests/k6/run-all.sh
```

Single workload by hand:

```bash
VUS=moderate DURATION=60s GATEWAY_URL=http://localhost:8080 k6 run loadtests/k6/query.js
```

`VUS` accepts `baseline` (1), `light` (10), `moderate` (25), `high` (50), `peak` (100) or a positive
integer. Thresholds in the k6 scripts are empty by design. Numeric targets are `TBD by measurement`
(test-plan 8.7) and belong in the report after the baseline run, not in the scripts.

## Required metadata header

Every results file starts with these fields. A file without them is invalid and is not loaded into
the summary (test-plan 8.4, LOAD-07):

| Field | Meaning |
|---|---|
| `run_id` | `LT-<workload>-r<replicas>` from the matrix |
| `date` | UTC start time |
| `host_spec` | CPU model, cores, RAM, disk |
| `compose_profile` | `dev`, `cluster` or `loadtest` |
| `replicas` | Replica count per scaled service |
| `corpus_hash` | Indexed corpus snapshot hash |
| `collection` | Qdrant collection name |
| `config_id` | Configuration identifier |
| `top_k` | Retrieval depth in effect |
| `llm_mode` | `mock` or `real` |
| `scenario_file` | k6 script path |
| `git_commit` | Commit the run was produced from |
| `rate_limited` | `true` when the provider returned 429 during the run (real runs only) |

`run-all.sh` writes the fields it knows and marks unknown values `UNVERIFIED`. Missing metadata
invalidates the run: fix the header instead of reporting the number.

## Reporting rule

Mock runs measure our services, not a language model. Report mock results under their own heading,
never as LLM performance, LLM throughput or provider latency (LOAD-05, LOAD-08). Real provider runs
are limited to 1 and 10 users with bounded request counts. The 25, 50 and 100 user sweeps and the
1, 2 and 4 replica sweeps run against the mock LLM and are labelled as such.

## What the scripts record

| Metric | Source |
|---|---|
| `query_latency_ms` | k6 client-observed duration |
| `stage_*_ms` | Gateway `timings` per stage, not browser timings |
| `status_2xx`, `status_4xx`, `status_5xx` | Response status class counters |
| `rate_limited` | 429 responses |
| `abstained` | Responses with `abstained=true` |
| `transport_errors`, `schema_errors` | Failed calls and bodies that do not match the contract |
