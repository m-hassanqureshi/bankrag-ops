# Architecture Overview

Status: placeholder — no components implemented yet.

## Intended shape

```
document sources -> ingestion -> chunking/embedding -> vector store -> retrieval -> answer synthesis
                                                                          |
                                                              evaluation & guardrails
```

## Open questions

- Which corpora and source formats are in scope?
- Self-hosted vs. managed vector store and LLM provider?
- PII redaction at ingest time vs. retrieval time?
- Evaluation dataset and acceptance thresholds?

Decisions get recorded as ADRs in `docs/architecture/decisions/`.
