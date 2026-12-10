import type { AbstainReason } from '../lib/types';

const REASON_TEXT: Record<Exclude<AbstainReason, null>, string> = {
  NO_CONTEXT: 'No indexed context matched this question.',
  LOW_SCORE: 'The retrieved context scored below the configured threshold.',
  OUT_OF_SCOPE: 'The question is outside the scope of the indexed documents.',
  RAIL_BLOCK: 'A guardrail blocked this request.',
  PROVIDER_UNAVAILABLE: 'No answer provider was available.',
};

function reasonText(reason: AbstainReason): string {
  if (reason === null) {
    return 'The service did not provide a reason code.';
  }
  return REASON_TEXT[reason] ?? 'The service did not provide a reason code.';
}

export interface AnswerCardProps {
  answer: string | null;
  abstained: boolean;
  abstainReason: AbstainReason;
}

export default function AnswerCard({ answer, abstained, abstainReason }: AnswerCardProps) {
  if (abstained) {
    return (
      <div className="abstention-card">
        <h2>No answer was produced</h2>
        <p className="abstention-reason">Reason code: {abstainReason ?? 'not reported'}</p>
        <p>{reasonText(abstainReason)}</p>
        {answer ? <p className="abstention-reason">{answer}</p> : null}
      </div>
    );
  }

  if (!answer) {
    return (
      <div className="abstention-card">
        <h2>No answer was produced</h2>
        <p>The gateway did not return answer text for this request.</p>
      </div>
    );
  }

  return (
    <div className="answer-card">
      <h2>Answer</h2>
      <p className="answer-text">{answer}</p>
    </div>
  );
}
