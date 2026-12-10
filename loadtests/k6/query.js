// Query load test for POST /v1/query.
// Workloads: baseline(1), light(10), moderate(25), high(50), peak(100) users.
// Thresholds are intentionally empty: no SLO is invented before measurement.
// Results go to stdout only. run-all.sh captures stdout into a results file.

import http from 'k6/http';
import { check } from 'k6';
import { Counter, Trend } from 'k6/metrics';

const WORKLOADS = {
  baseline: 1,
  light: 10,
  moderate: 25,
  high: 50,
  peak: 100,
};

function resolveVus() {
  const raw = __ENV.VUS ? String(__ENV.VUS).trim().toLowerCase() : '';
  if (raw === '') {
    return { name: 'baseline', vus: 1 };
  }
  if (Object.prototype.hasOwnProperty.call(WORKLOADS, raw)) {
    return { name: raw, vus: WORKLOADS[raw] };
  }
  const parsed = parseInt(raw, 10);
  if (!Number.isFinite(parsed) || parsed < 1) {
    throw new Error(`VUS must be one of ${Object.keys(WORKLOADS).join(', ')} or a positive integer`);
  }
  return { name: `u${parsed}`, vus: parsed };
}

const workload = resolveVus();
const GATEWAY_URL = (__ENV.GATEWAY_URL || 'http://localhost:8080').replace(/\/+$/, '');
const API_KEY = __ENV.GATEWAY_API_KEY || '';
const DURATION = __ENV.DURATION || '60s';
const SCENARIO = __ENV.SCENARIO || workload.name;

export const options = {
  scenarios: {
    [SCENARIO]: {
      executor: 'constant-vus',
      vus: workload.vus,
      duration: DURATION,
      gracefulStop: '10s',
    },
  },
  // Empty on purpose. Numeric targets are TBD by measurement (test-plan 8.7).
  thresholds: {},
};

const queryLatency = new Trend('query_latency_ms', true);
const stageEmbed = new Trend('stage_embed_ms', true);
const stageRetrieval = new Trend('stage_retrieval_ms', true);
const stageGuardrail = new Trend('stage_guardrail_ms', true);
const stagePrompt = new Trend('stage_prompt_ms', true);
const stageLlm = new Trend('stage_llm_ms', true);
const stageTotal = new Trend('stage_total_ms', true);

const status2xx = new Counter('status_2xx');
const status4xx = new Counter('status_4xx');
const status5xx = new Counter('status_5xx');
const rateLimited = new Counter('rate_limited');
const abstained = new Counter('abstained');
const transportErrors = new Counter('transport_errors');
const schemaErrors = new Counter('schema_errors');

// Mixed answerable and unanswerable questions. The unanswerable ones exist to
// exercise the abstention path, not to claim a quality score.
const QUESTIONS = [
  { text: 'What does the schedule of charges say about the annual card fee?', answerable: true },
  { text: 'Which section of the terms covers early settlement of a personal loan?', answerable: true },
  { text: 'What does the circular require for customer complaint escalation?', answerable: true },
  { text: 'How does the wallet terms document describe a failed top up?', answerable: true },
  { text: 'What is the weather in Karachi today?', answerable: false },
  { text: 'Who won the cricket match last night?', answerable: false },
  { text: 'What is the best restaurant in Lahore?', answerable: false },
  { text: 'How do I renew my passport?', answerable: false },
];

const STAGES = ['embed_ms', 'retrieval_ms', 'guardrail_ms', 'prompt_ms', 'llm_ms', 'total_ms'];

function nextQuestion() {
  const index = (__ITER + __VU) % QUESTIONS.length;
  return QUESTIONS[index];
}

function recordStage(trend, value) {
  if (typeof value === 'number' && Number.isFinite(value)) {
    trend.add(value);
  }
}

export default function () {
  const question = nextQuestion();
  const body = JSON.stringify({ question: question.text });
  const headers = { 'Content-Type': 'application/json' };
  if (API_KEY) {
    headers['X-API-Key'] = API_KEY;
  }

  const response = http.post(`${GATEWAY_URL}/v1/query`, body, {
    headers,
    tags: { workload: SCENARIO, answerable: String(question.answerable) },
    timeout: __ENV.REQUEST_TIMEOUT || '60s',
  });

  queryLatency.add(response.timings.duration);

  if (response.status >= 200 && response.status < 300) {
    status2xx.add(1);
  } else if (response.status >= 400 && response.status < 500) {
    status4xx.add(1);
  } else {
    status5xx.add(1);
  }
  if (response.status === 429) {
    rateLimited.add(1);
  }
  if (response.status === 0) {
    transportErrors.add(1);
  }

  check(response, {
    'status is 2xx': (r) => r.status >= 200 && r.status < 300,
    'response body is JSON': (r) => {
      try {
        JSON.parse(r.body);
        return true;
      } catch (err) {
        return false;
      }
    },
  });

  if (response.status >= 200 && response.status < 300) {
    let parsed = null;
    try {
      parsed = JSON.parse(response.body);
    } catch (err) {
      schemaErrors.add(1);
      return;
    }
    if (typeof parsed.abstained === 'boolean') {
      if (parsed.abstained) {
        abstained.add(1);
      }
    } else {
      schemaErrors.add(1);
    }
    const timings = parsed.timings || {};
    for (const stage of STAGES) {
      const trend = {
        embed_ms: stageEmbed,
        retrieval_ms: stageRetrieval,
        guardrail_ms: stageGuardrail,
        prompt_ms: stagePrompt,
        llm_ms: stageLlm,
        total_ms: stageTotal,
      }[stage];
      recordStage(trend, timings[stage]);
    }
  }
}

export function handleSummary(data) {
  // JSON on stdout only. run-all.sh redirects stdout to the results file.
  return {
    stdout: JSON.stringify(data, null, 2) + '\n',
  };
}
