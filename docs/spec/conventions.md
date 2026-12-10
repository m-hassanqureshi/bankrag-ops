# Conventions

Enforced by review and, where cheap, by lint. Anything here that a tool can check is checked in CI
(SUB-11, EVAL-06).

## Writing and content

| Rule | Detail |
|---|---|
| No em dashes or en dashes | Use a comma, a colon, parentheses, or a hyphen. Applies to docs, code comments, UI copy, and commit messages |
| No emoji | Anywhere in the repo, including README, report, dashboards, and UI |
| Icons are inline SVG | No icon fonts, no icon CDN, no emoji substitutes. Store SVGs in `frontend/public/icons/` |
| ASCII punctuation in code | Strings in code stay ASCII unless a document language requires otherwise |
| No marketing language | Specs and report state facts, measurements, and decisions |
| No invented numbers | Measurements only. Unknown values are `TBD by measurement` or `UNVERIFIED` |
| Tables before prose | Specs, plans, and the report use tables for anything enumerable |

## Requirement traceability

- Every artifact cites requirement IDs, for example `Covers: QRY-07, GRD-02`.
- Every PR body lists the requirement IDs it advances and the evidence path it produces.
- A test name carries the requirement ID when it is not obvious from the path:
  `test_abstain_when_no_context_qry07`.
- A requirement with no evidence path is incomplete, not "done".

## Git

| Rule | Detail |
|---|---|
| Branches | `feat/<slug>`, `fix/<slug>`, `chore/<slug>`, `docs/<slug>`, `exp/<slug>`; see CONTRIBUTING.md |
| Commit format | `type(scope): summary`, imperative, no trailing period |
| Commit size | One logical change per commit. Commit after each verified step, never one giant commit |
| Merge path | Feature branch to `develop`, PR reviewed by the other person, then `develop` to `staging` to `main` |
| Releases | Tag `vX.Y.Z` on `main` after the staging check passes |
| Force push | Allowed only on your own unmerged feature branch |

## Python

| Rule | Detail |
|---|---|
| Version | 3.11 or newer, pinned in Dockerfiles |
| Layout | `services/<name>/app/`, tests in `tests/unit` and `tests/integration` |
| Style | Ruff and Black defaults, type hints on public functions |
| Config | Pydantic settings, environment only, `UPPER_SNAKE` names, prefixes per service |
| Logging | structlog or stdlib JSON formatter, one record per request unit of work, schema from `log-record.schema.json` |
| Errors | Typed exceptions mapped to the shared `ErrorEnvelope`, never bare `raise` in handlers |
| Tests | pytest, one behaviour per test, edge cases named in the test name |
| Coverage | Not a target. Requirement evidence is the target |

## Service naming and ports

| Service | Port | Profile notes |
|---|---|---|
| nginx | 443, 80 | public entry, TLS termination |
| gateway | 8080 | internal, reached through nginx |
| ingestion | 8081 | internal |
| embedding | 8082 | internal |
| retrieval | 8083 | internal |
| generation | 8084 | internal |
| evaluation | 8085 | internal |
| mock LLM | 8090 | `dev` and `loadtest` profiles only |
| Qdrant | 6333, 6334 | internal only |
| RabbitMQ | 5672, 15672 | management UI internal only |
| Prometheus | 9090 | internal |
| Grafana | 3000 | public, authenticated |
| Loki | 3100 | internal |
| Promtail | none | agent |

## Configuration contract

- Every service reads a `.env` file that is never committed; `.env.example` lists keys with empty values.
- Keys are prefixed by owner: `GATEWAY_`, `INGESTION_`, `EMBEDDING_`, `RETRIEVAL_`, `GENERATION_`, `EVAL_`, `QDRANT_`, `RABBITMQ_`, `LLM_`, `GUARDRAIL_`.
- Secrets (`GROQ_API_KEY`, `GEMINI_API_KEY`, `GRAFANA_ADMIN_PASSWORD`, `GATEWAY_API_KEY`) are absent from images and logs.
- Any value that changes measured behaviour (chunk size, top-k, timeouts, retries, thresholds) is config, and its effective value is echoed in `/v1/config` and stored in results files.

## Frontend

- Next.js, static where possible, one gateway client module, no direct service calls.
- Accessible names on all controls, focus visible, contrast checked against WCAG 2.1 AA, keyboard path for every action.
- Abstention and error states are designed, not default text.
- No content is invented client-side; the UI renders only what the gateway returned.
