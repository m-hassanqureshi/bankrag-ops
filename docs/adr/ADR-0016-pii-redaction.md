# ADR-0016: PII Redaction at Ingest and Egress

- Status: Accepted
- Date: 2026-12-10

## Context

The corpus is banking policy and terms, which is mostly public text, but uploads and questions can
carry account numbers, card fragments, CNIC or national ID values, phone numbers, emails and names.
Two boundaries matter: the embedding step, which persists a vector representation, and the outbound
call to an external LLM provider, which leaves our trust boundary (architecture section 7). Before
this record, LOG-03 covered redaction in logs only.

## Decision

1. Ingest-time redaction (ING-12): detected PII and account identifiers are replaced with typed
   placeholders before chunking and embedding. The redaction map is stored locally next to the
   document record, never embedded and never logged. Chunk payloads store placeholders, so a
   retrieval hit cannot leak a raw identifier into a prompt.
2. Egress redaction (GRD-06): immediately before any external provider call, the assembled prompt is
   scanned again. If a match is found it is replaced; if the check itself is unavailable, the call is
   refused with a typed error rather than sending raw content.
3. Detection combines deterministic patterns (account, card, IBAN, national ID, phone, email) with a
   named entity pass for person and organisation names. The pattern set and the NER model are
   versioned config, exposed as `redaction_version` in responses and logs.
4. Precision is preferred over recall only where over-redaction would destroy meaning: policy text
   mentioning "account" generically must not be mangled, so patterns are anchored and tested against
   real corpus text.
5. Redaction runs on ingestion and on egress, not on retrieval, because the stored payload already
   contains placeholders.

## Alternatives

| Alternative | Why not |
|---|---|
| Log-level redaction only | Leaves identifiers in embeddings and outbound prompts |
| Rely on the provider's data handling terms | The provider boundary is still a boundary; the requirement is local control |
| Redact at query time only | Ingested raw values would already be embedded and retrievable |
| Mask everything with a blanket regex | Destroys policy meaning and hurts answer quality |
| Third-party DLP service | Extra vendor, extra secret, outside scope and budget |

## Consequences

Benefits: identifiers do not reach embeddings or providers, the redaction version is auditable, and
the log, ingest and egress paths share one policy surface.

Trade-offs: redaction adds ingest latency and a small egress latency; over-redaction can remove
details such as an account type name and reduce answer quality; the NER pass costs CPU on the target
host.

Risks: a missed pattern is a privacy failure, so tests must include realistic negative cases
(generic words) and positive cases (formatted identifiers). Measured latency is reported, no target
is assumed here.

## Evidence

- Requirements: ING-12, GRD-06, LOG-03, ARCH-06, SCALE-11.
- `docs/spec/rag-best-practices.md` section 4, privacy row.
- Tests: `tests/unit/test_pii_redaction.py`, `tests/unit/test_egress_redaction.py`.
