'use client';

import { useState } from 'react';
import type { FormEvent } from 'react';
import { askGateway } from '../lib/gateway';
import type { QueryResponse, Timings } from '../lib/types';
import AnswerCard from './AnswerCard';
import CitationList from './CitationList';

type Phase = 'idle' | 'loading' | 'answered' | 'abstained' | 'error';

interface ErrorState {
  status: number;
  message: string;
  requestId: string | null;
}

const STAGES: Array<{ key: keyof Timings; label: string }> = [
  { key: 'embed_ms', label: 'Embed' },
  { key: 'retrieval_ms', label: 'Retrieval' },
  { key: 'guardrail_ms', label: 'Guardrail' },
  { key: 'prompt_ms', label: 'Prompt' },
  { key: 'llm_ms', label: 'LLM' },
  { key: 'total_ms', label: 'Total' },
];

function formatMs(value: number | null | undefined): string {
  if (typeof value !== 'number') {
    return 'not reported';
  }
  return `${value} ms`;
}

function SendIcon() {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d="M4 12l16-8-6 16-2.5-6.5L4 12z" />
      <path d="M11.5 13.5L20 4" />
    </svg>
  );
}

function SpinnerIcon() {
  return (
    <svg
      className="icon spinner"
      viewBox="0 0 24 24"
      aria-hidden="true"
      focusable="false"
      role="presentation"
    >
      <path d="M12 3a9 9 0 1 0 9 9" />
    </svg>
  );
}

function AlertIcon() {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d="M12 3l9 17H3L12 3z" />
      <path d="M12 10v4" />
      <path d="M12 17h.01" />
    </svg>
  );
}

export default function QueryForm() {
  const [question, setQuestion] = useState('');
  const [phase, setPhase] = useState<Phase>('idle');
  const [result, setResult] = useState<QueryResponse | null>(null);
  const [error, setError] = useState<ErrorState | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = question.trim();
    if (trimmed.length === 0) {
      setResult(null);
      setPhase('error');
      setError({ status: 0, message: 'Enter a question before submitting.', requestId: null });
      return;
    }

    setPhase('loading');
    setError(null);
    setResult(null);

    const outcome = await askGateway(trimmed);
    if (!outcome.ok) {
      setPhase('error');
      setError({
        status: outcome.status,
        message: outcome.message,
        requestId: outcome.requestId,
      });
      return;
    }

    setResult(outcome.data);
    setPhase(outcome.data.abstained ? 'abstained' : 'answered');
  }

  const loading = phase === 'loading';

  return (
    <section aria-labelledby="ask-heading">
      <h2 id="ask-heading" className="section-heading">
        Ask a question
      </h2>
      <form className="query-form" onSubmit={onSubmit} aria-busy={loading}>
        <label className="query-label" htmlFor="question">
          Question
        </label>
        <textarea
          id="question"
          name="question"
          className="query-input"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          rows={3}
          maxLength={2000}
          required
          disabled={loading}
          aria-describedby="question-hint"
        />
        <p id="question-hint" className="hint">
          Ask about the indexed banking policy documents. Up to 2000 characters.
        </p>
        <div className="form-row">
          <button
            type="submit"
            className="submit-button"
            disabled={loading || question.trim().length === 0}
          >
            {loading ? <SpinnerIcon /> : <SendIcon />}
            <span>{loading ? 'Querying' : 'Ask'}</span>
          </button>
          {loading ? (
            <p className="status-line" role="status">
              Waiting for the gateway.
            </p>
          ) : null}
        </div>
      </form>

      <div className="result-region" aria-live="polite">
        {phase === 'answered' && result ? (
          <AnswerCard
            answer={result.answer}
            abstained={false}
            abstainReason={result.abstain_reason}
          />
        ) : null}

        {phase === 'abstained' && result ? (
          <AnswerCard answer={result.answer} abstained abstainReason={result.abstain_reason} />
        ) : null}

        {phase === 'error' && error ? (
          <div className="error-card" role="alert">
            <div className="error-header">
              <AlertIcon />
              <h2>Request failed</h2>
            </div>
            <p className="error-detail">{error.message}</p>
            {error.status > 0 ? (
              <p className="meta-line">HTTP status {error.status}</p>
            ) : null}
            {error.requestId ? <p className="meta-line">Request ID {error.requestId}</p> : null}
          </div>
        ) : null}

        {(phase === 'answered' || phase === 'abstained') && result ? (
          <>
            <div className="timings">
              <h2 className="section-heading">Stage timings</h2>
              <ul className="timings-list">
                {STAGES.map((stage) => (
                  <li key={stage.key}>
                    <span className="timing-label">{stage.label}</span>
                    <span className="timing-value">{formatMs(result.timings[stage.key])}</span>
                  </li>
                ))}
              </ul>
            </div>
            {result.citations.length > 0 ? (
              <CitationList citations={result.citations} />
            ) : phase === 'abstained' ? null : (
              <p className="meta-line">The gateway returned no citations for this answer.</p>
            )}
            <p className="meta-line">
              Request ID {result.request_id}. Config {result.config_id}.
            </p>
          </>
        ) : null}
      </div>
    </section>
  );
}
