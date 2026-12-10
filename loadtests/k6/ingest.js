// Ingestion load test for POST /v1/ingest.
// One small fixture payload per iteration. Thresholds stay empty on purpose.
// Results go to stdout only.

import http from 'k6/http';
import { check } from 'k6';
import { Counter, Trend } from 'k6/metrics';

const GATEWAY_URL = (__ENV.GATEWAY_URL || 'http://localhost:8080').replace(/\/+$/, '');
const API_KEY = __ENV.GATEWAY_API_KEY || '';
const VUS = parseInt(__ENV.INGEST_VUS || '1', 10);
const ITERATIONS = parseInt(__ENV.INGEST_ITERATIONS || '1', 10);

export const options = {
  scenarios: {
    ingest: {
      executor: 'per-vu-iterations',
      vus: VUS,
      iterations: ITERATIONS,
      maxDuration: __ENV.MAX_DURATION || '5m',
    },
  },
  thresholds: {},
};

const ingestLatency = new Trend('ingest_latency_ms', true);
const accepted = new Counter('ingest_accepted');
const duplicate = new Counter('ingest_duplicate');
const rejected = new Counter('ingest_rejected');
const rateLimited = new Counter('rate_limited');
const serverErrors = new Counter('ingest_5xx');

// Fixture only. The hash belongs to no real document and the row id is stable so
// a repeat run exercises the duplicate path instead of indexing new content.
const FIXTURE = {
  manifest_row_id: 'loadtest-fixture-001',
  url: 'https://example.invalid/loadtest-fixture-001.pdf',
  bank: 'LOADTEST',
  doc_type: 'other',
  title: 'Load test fixture document',
  sha256: '0000000000000000000000000000000000000000000000000000000000000000',
  dry_run: true,
};

export default function () {
  const headers = { 'Content-Type': 'application/json' };
  if (API_KEY) {
    headers['X-API-Key'] = API_KEY;
  }
  const response = http.post(`${GATEWAY_URL}/v1/ingest`, JSON.stringify(FIXTURE), {
    headers,
    tags: { workload: 'ingest' },
    timeout: __ENV.REQUEST_TIMEOUT || '60s',
  });

  ingestLatency.add(response.timings.duration);

  if (response.status === 202) {
    accepted.add(1);
  } else if (response.status === 422) {
    rejected.add(1);
  } else if (response.status === 429) {
    rateLimited.add(1);
  } else if (response.status >= 500) {
    serverErrors.add(1);
  } else {
    rejected.add(1);
  }

  let parsed = null;
  try {
    parsed = JSON.parse(response.body);
  } catch (err) {
    parsed = null;
  }
  if (parsed && parsed.duplicate === true) {
    duplicate.add(1);
  }

  check(response, {
    'status is 202 or 422': (r) => r.status === 202 || r.status === 422,
    'body is JSON': () => parsed !== null,
  });
}

export function handleSummary(data) {
  // JSON on stdout only. run-all.sh redirects stdout to the results file.
  return {
    stdout: JSON.stringify(data, null, 2) + '\n',
  };
}
