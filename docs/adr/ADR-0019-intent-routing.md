# ADR-0019: Intent routing for casual chat

- Status: Accepted
- Date: 2026-12-11

## Context

The assistant was corpus-only by design. Every message went through retrieval and a prompt that
required the answer to come from the retrieved chunks. That is correct for policy questions and
made greetings, thanks and questions about the assistant abstain with `NO_CONTEXT`. The owner wants
a policy assistant that can also make brief casual conversation, while never inventing policy
facts.

## Decision

1. The gateway asks the generation service to classify each message before retrieval through
   `POST /v1/intent`. The classifier is the same provider chain, a strict system prompt and eight
   output tokens. It answers `POLICY` or `CASUAL`; anything else, an error or an unavailable
   provider is treated as `POLICY`.
2. `CASUAL` messages go to `POST /v1/chat`, which uses a separate system prompt with a fixed scope:
   brief friendly chat, no policy facts from memory, no financial, legal or investment advice, and
   a redirect to the indexed documents for any policy detail.
3. `POLICY` messages keep the existing path: retrieval, grounded prompt, citations, abstention.
4. The response gains `mode: "policy" | "casual"`. Casual responses have no citations and are not
   persisted any differently; the message text is stored like any other assistant message.
5. The frontend hides the retrieval timing when a reply is casual.

## Alternatives

| Option | Why not |
|---|---|
| Always call the model without retrieval | Invents policy facts and removes citations |
| Heuristic keyword routing only | Misses paraphrases and unusual small talk |
| Let retrieval scores decide | Unanswerable policy questions also score low, so they would become casual answers |
| Answer casually inside the grounded prompt | The prompt has to stay strict; mixing modes weakens abstention |

## Consequences

- Every query adds one short model call. Measured classification is a fraction of a second on the
  current model, and it is included in `timings.intent_ms`.
- Misclassification fails safe to policy, which may abstain on a casual message rather than invent
  an answer.
- Casual replies are not grounded and carry no citations by design.
- The classifier depends on model instruction following. A model that ignores the format still
  routes to policy because only an explicit `CASUAL` verdict changes the path.

## Evidence

- `services/generation/app/main.py` routes `/v1/intent` and `/v1/chat`
- `services/gateway/app/main.py` routes before retrieval
- Live checks: "hello", "Who are you and what can you do?" and "thanks" returned casual replies
  with no citations; the PIN question returned five citations; an unsupported policy question
  returned `NO_CONTEXT` rather than a casual answer.
