# ADR-0012: Guardrails

- Status: Accepted
- Date: 2026-12-10

## Context

GRD-01 requires input rails screening each query for prompt injection, unsafe content and off-domain
requests before retrieval. GRD-02 requires output rails that verify the answer is grounded in
retrieved context and replace ungrounded output with an abstention. GRD-03 requires decisions to be
logged and counted per rail with latency contribution measured. GRD-04 requires an explicit failure
policy. GRD-05 requires the rail configuration to be version controlled and its version exposed.

This interacts with QRY-07 (abstention), QRY-05 (never fabricate an answer) and MON-04 (stage
latency). A grounding check is effectively a second model call per query, so it competes for the same
provider quota as generation (ADR-0005) and for the same CPU if it is local.

Retrieval quality and grounding are different problems. Confidence scores from retrieval do not
detect a fluent answer that invents a fee threshold, so a separate check is needed if GRD-02 is to
mean anything measurable.

## Decision

NeMo Guardrails inside the generation service, with versioned Colang flows and a versioned config
file. No separate guardrail service.

Order of operations: input rail, then retrieval, then generation, then output rail.

| Rail | Checks | On trigger |
|---|---|---|
| Input | prompt injection patterns, unsafe content, off-domain request | refuse with reason code, no retrieval, no LLM call |
| Output | every answer claim supported by retrieved context | replace answer with abstention and reason code |

The input rail runs before retrieval so a blocked query costs no embedding, no vector search and no
generation call. Off-domain covers questions outside banking and fintech policy.

Failure policy, from GRD-04, is explicit and asserted by tests:

- Unsafe content: fail closed. If the rail cannot decide, the request is refused.
- Rail unavailable: fail open with abstention. The answer is not returned unguarded; the service
  returns `abstained=true` with a rail-unavailable reason code.

Rail version is exposed in the response metadata and in the structured log `guardrail` field
(GRD-05, LOG-01). Decisions are counted per rail as Prometheus counters and their latency is a
separate histogram, so guardrail cost is visible and not folded into generation latency (GRD-03,
MON-04).

The rail model is configurable through `.env` and must stay small; if it is local, it runs CPU
inference on a host that is already loaded (ADR-0011). Rail model calls consume the same provider
quota as other model calls and are counted in token and cost metrics (MON-07, MON-10).

## Alternatives

- No guardrails. Fewest moving parts and lowest latency, but fails GRD-01 to GRD-05 and leaves
  grounding to prompt instructions alone, which cannot be asserted by a test.
- Regex and keyword rules only. Cheap and deterministic, catches obvious injection strings and
  banned terms, but cannot judge grounding or paraphrase, and false positives on policy language are
  hard to tune. Retained as a first cheap layer inside the input rail, not as the whole design.
- Cloud moderation API. Strong unsafe-content coverage, but adds a provider, a quota, a network path
  and sends user text to a third party, which sits badly with the log redaction rule (LOG-03).
- Separate guardrail service. Clean isolation and independent scaling, but adds a hop, a contract and
  another failure domain for a two-person team. Revisit only if rail latency comes to dominate.
- LLM judge only, no Colang. Simpler runtime, but no declarative policy, no per-rail counters, and
  every rule change becomes a code change.

## Consequences

Benefits: refusals and abstentions become measurable events with reason codes rather than prompt
hopes; the failure policy is testable, so a rail outage has defined behaviour; rail versioning makes
a behaviour change traceable to a config diff.

Trade-offs: one or two extra model calls per query, which raises latency and consumes quota from the
same free tiers used by generation and evaluation. Colang flows are another language to maintain, and
a poorly tuned rail can refuse legitimate questions, which shows up as unnecessary abstention in
EVAL-04 rather than as a crash.

Risks:
- False positives on legitimate banking questions. Mitigation: run the evaluation set through the
  rails and report the abstention rate per category before freezing thresholds.
- The grounding rail itself hallucinates a verdict. Mitigation: keep the check narrow (claim support
  against the retrieved chunk text), log both the claim and the supporting chunk, and sample failures
  during evaluation.
- Rail outage during the demo. Mitigation: fail-open-with-abstention is the documented behaviour and
  is covered by `tests/fault_tolerance/test_guardrail_down.md`.
- Latency regression attributed to the wrong stage. Mitigation: separate guardrail histogram and
  explicit per-stage durations (MON-04, QRY-08).

## Evidence

Requirements: GRD-01, GRD-02, GRD-03, GRD-04, GRD-05, QRY-07, MON-04, LOG-01.
Spec: `docs/spec/requirements.md` (GRD block, QRY-05, QRY-07, MON-04, LOG-01, EVAL-04),
`docs/spec/assumptions.md` (A-03, A-09, A-12).
