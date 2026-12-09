# bankrag-ops

Operational platform for a banking-domain Retrieval-Augmented Generation (RAG) service:
ingestion of regulated document sources, retrieval quality control, and evaluation of answers.

## Status

Early scaffold. No functional code yet.

## Branches

`main` = production, `staging` = release candidate, `develop` = integration (default).
Work happens on short-lived `feat/`, `fix/`, `chore/`, `docs/` branches off `develop`.
See `CONTRIBUTING.md` and `docs/architecture/decisions/ADR-0001-branching-model.md`.

## Layout

```
src/bankrag/        application package
tests/              unit and integration tests
docs/architecture/  system overview and decision records
data/               local corpora and artifacts (not committed)
```

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -e ".[dev]"
```

Copy `.env.example` to `.env` and fill in values. `.env` is never committed.

## Development

```bash
pytest
```

## Roadmap

- [ ] Document ingestion pipeline with PII handling
- [ ] Vector store and retrieval evaluation baseline
- [ ] Answer grounding and citation checks
- [ ] Deployment and observability
