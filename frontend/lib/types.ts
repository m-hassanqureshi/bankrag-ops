export type AbstainReason =
  | 'NO_CONTEXT'
  | 'LOW_SCORE'
  | 'OUT_OF_SCOPE'
  | 'RAIL_BLOCK'
  | 'PROVIDER_UNAVAILABLE'
  | null;

export interface Citation {
  chunk_id: string;
  doc_id: string;
  title: string;
  page: number;
  section: string | null;
  score: number;
  url: string;
}

export interface Guardrails {
  input_rail: 'passed' | 'blocked' | 'skipped' | 'failed';
  output_rail: 'passed' | 'blocked' | 'skipped' | 'failed';
  rail_version: string;
  blocked: boolean;
  reason: string | null;
}

export interface Timings {
  embed_ms: number | null;
  intent_ms?: number | null;
  retrieval_ms: number | null;
  guardrail_ms: number | null;
  prompt_ms: number | null;
  llm_ms: number | null;
  total_ms: number;
}

export interface Tokens {
  input: number;
  output: number;
  provider: string | null;
  model: string | null;
  estimated_cost_usd: number | null;
}

export interface ErrorEnvelope {
  error: {
    code: string;
    message: string;
    request_id?: string | null;
  };
}

export interface QueryResponse {
  request_id: string;
  config_id: string;
  mode?: 'policy' | 'casual';
  answer: string | null;
  abstained: boolean;
  abstain_reason: AbstainReason;
  citations: Citation[];
  guardrails: Guardrails;
  timings: Timings;
  tokens: Tokens;
  error: ErrorEnvelope['error'] | null;
}
