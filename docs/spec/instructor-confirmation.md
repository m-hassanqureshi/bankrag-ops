# Instructor Confirmation: Dataset Choice

Status: recorded, written artifact pending.

## What was confirmed

The instructor confirmed that any dataset is acceptable for Assignment 03. The insurance corpus in
assignment §4 (UBL Insurers policy wordings) is a candidate dataset, not a mandate. A banking and
fintech policy corpus is therefore permitted.

## Provenance of this record

- Relay: project owner instruction, 2026-12-10, chat message.
- Exact wording relayed: "The instructor confirmed any dataset is acceptable. Assignment §4 (UBL
  insurance) is a candidate, not a mandate. Remove the domain-neutral wording from the spec."
- This file records what was relayed. It is not yet the instructor's own written message.

## Before submission

- Attach the instructor's written confirmation (email export, LMS announcement screenshot, or
  chat transcript) to this folder as `instructor-confirmation.pdf` or `.png`.
- If the written confirmation cannot be produced, the fallback is the insurance corpus from §4,
  which needs no exemption. ADR-0002 would then be superseded by a new ADR.

## Consequence for the spec set

- ADR-0002 fixes the domain as banking and fintech policies.
- DATA-03 requires banking questions written to the §7.1 quotas; the §4.1 sample queries are kept
  as format examples only and are not used as evaluation questions.
- No other requirement depends on the domain.
