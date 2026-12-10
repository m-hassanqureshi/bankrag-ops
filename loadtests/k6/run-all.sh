#!/usr/bin/env bash
# Run the query load matrix: 5 workloads x 3 replica counts.
# Usage:
#   ./loadtests/k6/run-all.sh
#   PROFILE=loadtest CORPUS_HASH=<hash> CONFIG_ID=<id> LLM_MODE=mock ./loadtests/k6/run-all.sh
# Each run writes one CSV-like file named load_<workload>_r<replicas>.csv under
# loadtests/results/. The file starts with a metadata comment block, then the k6
# stdout summary from query.js. Nothing is sent anywhere except GATEWAY_URL.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RESULTS_DIR="${RESULTS_DIR:-${SCRIPT_DIR}/../results}"

GATEWAY_URL="${GATEWAY_URL:-http://localhost:8080}"
DURATION="${DURATION:-60s}"
HOST_SPEC="${HOST_SPEC:-UNVERIFIED}"
PROFILE="${PROFILE:-UNVERIFIED}"
CORPUS_HASH="${CORPUS_HASH:-UNVERIFIED}"
CONFIG_ID="${CONFIG_ID:-UNVERIFIED}"
LLM_MODE="${LLM_MODE:-mock}"
COLLECTION="${COLLECTION:-UNVERIFIED}"
TOP_K="${TOP_K:-UNVERIFIED}"
GIT_COMMIT="${GIT_COMMIT:-$(git rev-parse --short HEAD 2>/dev/null || echo UNVERIFIED)}"

WORKLOADS="baseline light moderate high peak"

mkdir -p "${RESULTS_DIR}"

if ! command -v k6 >/dev/null 2>&1; then
  echo "k6 not found on PATH. Install k6 before running the matrix." >&2
  exit 1
fi

for workload in ${WORKLOADS}; do
  for replicas in 1 2 4; do
    out="${RESULTS_DIR}/load_${workload}_r${replicas}.csv"
    echo "run: ${workload} replicas=${replicas} -> ${out}"
    {
      echo "# run_id: LT-${workload}-r${replicas}"
      echo "# date: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
      echo "# host_spec: ${HOST_SPEC}"
      echo "# compose_profile: ${PROFILE}"
      echo "# replicas: gateway=${replicas} generation=${replicas}"
      echo "# corpus_hash: ${CORPUS_HASH}"
      echo "# collection: ${COLLECTION}"
      echo "# config_id: ${CONFIG_ID}"
      echo "# top_k: ${TOP_K}"
      echo "# llm_mode: ${LLM_MODE}"
      echo "# rate_limited: ${RATE_LIMITED:-false}"
      echo "# scenario_file: loadtests/k6/query.js"
      echo "# git_commit: ${GIT_COMMIT}"
    } > "${out}"
    VUS="${workload}" \
      SCENARIO="${workload}" \
      DURATION="${DURATION}" \
      GATEWAY_URL="${GATEWAY_URL}" \
      k6 run "${SCRIPT_DIR}/query.js" >> "${out}"
    echo "" >> "${out}"
  done
done

echo "done. results in ${RESULTS_DIR}"
