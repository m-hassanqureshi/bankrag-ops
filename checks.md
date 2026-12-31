# Checks

Every row was run on this host on 2026-12-10 unless stated otherwise. "pass" means the command was
executed and its result observed, not assumed. Full narrative: `docs/report/technical-report.md`.

| Requirement | Check | Verdict | Evidence |
|---|---|---|---|
| ARCH-07 | `docker compose up --build -d` all services healthy | pass | 16 containers healthy on the live host, `docker compose ps` at 17:30 |
| ARCH-08 | `/health` and `/metrics` on every service | pass | curl each published port, 200 |
| ARCH-06 | `.env` untracked, no secret in git | pass | working tree clean of secrets, env guard active |
| ARCH-02 | embedding parity, same model for index and query | pass | `tests/integration/test_embedding_parity.py` |
| ING-01 | unreadable text layer rejected | pass | SBP PDF ratio 0.086, job failed with UNPARSEABLE_DOCUMENT |
| ING-04 | real corpus upsert | pass | 398 points in `chunks` from 5 legible documents, 225 glyph chunks removed |
| ING-06 | duplicate upload skipped | pass | second submit `deduplicated=true`, count unchanged (FT-05) |
| ING-11 | manifest hash guard | pass | `tests/unit/test_manifest_guard.py`, tampered hash rejected |
| QRY-01 | answer with citations | pass | 5 citations with doc_id, page, section |
| QRY-06 | citations map to retrieved chunks | pass | `tests/integration/test_citations.py` |
| QRY-07 | abstention on missing evidence | pass | unknown bank filter returns `NO_CONTEXT`, no citations (FT-07) |
| Intent routing | casual chat stays in scope, policy uses the corpus | pass | "hello", "who are you" and "thanks" returned casual replies with no citations; PIN returned 5 citations; unsupported policy returned `NO_CONTEXT` |
| REL-03 | provider unavailable handled | pass | mock provider stopped, typed `PROVIDER_UNAVAILABLE`, HTTP 502 (FT-03) |
| Multi-model fallback | quota or bad model switches to next model | pass | invalid first Groq model skipped, qwen answered with 5 citations in 242 ms; six providers listed in `/v1/providers` |
| REL-05 | duplicate prevention under fault test | pass | FT-05 |
| REL-06 | rate limiting and load behaviour | pass | token bucket returns 429 with Retry-After after burst, 10 to 100 user runs recorded (FT-06) |
| GRD-06 | egress redaction | pass | `tests/unit/test_egress_redaction.py` |
| EVAL-01 | automated evaluation run | pass | `services/evaluation/results/eval_run-2ac50b9990a4.json` |
| EVAL-04 | abstention scored per category | pass | smoke run summary, 2 items, 1 correct |
| EVAL-02 | Ragas metrics | partial | 7 of 32 answerable judged before the free judge quota ran out; means in `docs/evidence/eval-ragas-partial.md` |
| MON-05 | alert rules load and thresholds calibrated | pass | Prometheus rules health ok, latency 1.5 s and error 2 percent set from measured runs |
| MON-01 | metrics scraped | pass | 9 Prometheus targets, all up including rabbitmq-exporter |
| MON-03 | six provisioned dashboards load | pass | Grafana API reports 6 dashboards, all queries checked against the Prometheus catalogue |
| MON-09 | container metrics from cAdvisor | pass | cAdvisor v0.55.1, 9 targets up, container_cpu and memory series carry container names |
| MON-08 | ingestion queue depth exposed and alerted | pass | `rabbitmq_queue_messages_ready` scraped, two panels added, `RagQueueBacklog` above 10 for 5m; 6-document replay drained in 83.8 s |
| SCALE-14 | only gateway HTTPS and Grafana public | pass | `https://65.0.193.134.nip.io` 200, Grafana at `/grafana/` returns 302 to login, internal ports bound to 127.0.0.1 |
| LOG-01 | structured JSON logs with request id | pass | `docker compose logs ingestion` |
| SCALE-07 | monitoring stack independent | pass | Grafana 200 at localhost:3000 |
| SUB-01 | end to end smoke | pass | python scripts/smoke_check.py 10 of 10 checks pass |
| LOG-05 | Loki receives only this project | pass | promtail keep rule on compose project, gateway stream verified |
| SUB-09 | Grafana login with configured password | pass | basic auth 200 with the configured admin password |
| FE-01 | deployed frontend over HTTPS | pass | `https://bankrag-frontend.vercel.app` 200, full-site rewrite to the EC2 app |
| FE-02 | no secret in the browser | pass | gateway key read server-side in Next, no NEXT_PUBLIC key in the new chat bundle |
| FE-03 | responsive and keyboard accessible | pass | labelled inputs, focus rings, Enter send, Shift+Enter newline, mobile sidebar with scrim |
| FE-04 | citations, abstention and stage timings | pass | chat messages carry 5 citations and a timings block; abstention text replaces the answer |
| FE-05 | reproducible deployment | pass | frontend Dockerfile, compose `frontend` and `postgres`, `vercel.json`, frontend README |
| Chat sessions | accounts, cookie, saved chats | pass | signup, create, send, list, rename, reload, password change and logout through the Vercel proxy |
| Guest mode | no account required | pass | guest query 200 with 5 citations, chat kept in localStorage under `/c/<uuid>` |
| Disposable email | signup rejects temp domains | pass | `temp@mailinator.com` returns 400, "Temporary email domains are not allowed" |
| SUB-06 | CI runs unit, eval and style jobs | pass | run 48533513258 success at 11:15 UTC |
| SUB-11 | no emoji, no em dash in docs | pass | scan across `docs/`, zero matches |
| Integration suite | per service, live Qdrant and embedding | pass | ingestion 16, embedding and retrieval 20, generation 22, all passed on 2026-12-10 |
| Unit suite | `pytest tests/unit` | pass | 132 passed, no failures |
| Load | k6 10 users 60s | pass | 34.58 rps, P95 438 ms, `loadtests/results/lt-light-r1.json` |

| REL-01 | embedding replica failure | pass with caveat | one of two replicas stopped, 20 of 20 requests succeeded, DNS-based routing not health-based (FT-01) |
| SCALE-02 | retrieval and generation replica scaling | pass | 2 replicas 41.91 rps, 4 replicas 49.84 rps at 25 users, vs 37.26 baseline |
| SCALE-06 | gateway replication and load balancing | pass | nginx re-resolved 2 then 4 gateway replicas, zero 5xx |
| SUB-07 | nginx edge and gateway both reachable | pass | `http://localhost/health` 200 through nginx, `http://localhost:8080/health` 200 direct |

## 2026-12-31 refinement checks

| Requirement | Check | Verdict | Evidence |
|---|---|---|---|
| Chunking | table rows, heading merge, dedupe, oversized table split | pass | `tests/unit/test_chunking.py`, 148 unit tests pass |
| Parsing | layout extraction, pipes, empty page metadata, FFFD cleanup | pass | `tests/unit/test_parser.py`; UBL POS chunk contains charge label and value |
| Corpus | 7 manifest rows ingested with 0 errors | pass | `scripts/ingest_manifest.py` output; 724 points in Qdrant |
| Retrieval | top-k 10 and per-bank comparison fan-out | pass | `tests/unit/test_gateway_routing.py` |
| Prompt | comparison, missing bank and no-best-bank rules | pass | `tests/unit/test_prompt_builder.py` |
| Eval | frozen 50 questions, mock LLM | pass | latest citation hit 0.750, latency 110.5 ms, `docs/evidence/eval-v2-run.json` |
| Real provider probes | fee comparison and POS comparison | pass | Groq returned answers with citations; see `docs/evidence/eval-v2-refinement.md` |
| Real provider abstention | full 50 question set | unresolved | not run |
| OCR fallback | empty, cid-glyph and Urdu gibberish pages | pass | `tests/unit/test_parser.py`; UBL Deposit Terms metadata `ocr_pages=1,2,4,5`, `empty_pages=8,9,10,11,12,13,14` |

## 2026-12-31 retrieval infrastructure checks

| Requirement | Check | Verdict | Evidence |
|---|---|---|---|
| Modular retrieval | dense, lexical BM25, hybrid RRF and lexical rerank pure helpers | pass | `tests/unit/test_retrieval_strategies.py` |
| Query planner | per-bank fan-out, explicit filter single task, strategy defaults | pass | `tests/unit/test_gateway_planner.py` |
| Retrieval config | strategy and rerank environment defaults | pass | `tests/unit/test_retrieval_filters.py` |
| Full unit suite | `.venv\\Scripts\\python.exe -m pytest -q tests/unit` | pass | 157 passed, 1 dependency warning |
| Retrieval integration | live Qdrant, vector path unchanged | pass | 13 passed, `tests/integration/test_retrieval.py` |
| Live strategy probe | dense, lexical, hybrid POST `/v1/retrieve` | pass | all HTTP 200; hybrid 30 dense + 30 lexical candidates on current corpus |
| Gateway config | strategy and rerank visible in `/v1/config` | pass | `retrieval_strategy=hybrid`, `retrieval_rerank=true` |
| Frozen evaluation | dense, hybrid without rerank, hybrid with lexical rerank; 50 questions, mock LLM | pass | dense 0.775, hybrid 0.875, hybrid plus rerank 0.925; `docs/evidence/eval-retrieval-strategies.md` |
| Lexical cache | repeated filtered scroll avoids backend call | pass | `test_lexical_cache_avoids_repeated_scroll` |
| Cross-encoder fallback | fake scorer ordering and broken scorer fallback | pass | `tests/unit/test_retrieval_strategies.py` |
| Parent context expansion | bounded parent merge and live retrieval with `expand_context=true` | pass | unit tests; live probe `returned=4`, `expanded_chunks=1`; eval citation 0.925 at 183.7 ms |
| Urdu OCR gate | Urdu script accepted when `eng+urd` is configured | pass | `test_ocr_accepts_urdu_script_with_multilingual_lang` |
| Multilingual reindex | switch embedding model and reindex Urdu pages | deferred | out of scope for the CPU-only EC2 host per ADR-0025; not run |
| Deployment retrieval scope | hybrid plus lexical rerank kept, expansion off, no cross-encoder, no ColPali, bge-small kept | pass | ADR-0025; compose defaults and retrieval requirements match |
| RAGOps change detection | added, updated, removed, unchanged manifest rows and fingerprint | pass | `tests/unit/test_ragops_pipeline.py` |
| RAGOps orchestration | ordered stages, evaluation gate, resume after failure, skipped deploy, shell hook | pass | `tests/unit/test_ragops_pipeline.py` |
| RAGOps plan probe | `python scripts/ragops_pipeline.py --plan` with empty state | pass | 7 added documents; pending ingest, evaluate, deploy |
| Document delete | ingestion route plus job-store hash cleanup | pass | `tests/unit/test_ingestion_delete.py` |
| Full unit suite | `.venv\\Scripts\\python.exe -m pytest -q tests/unit` | pass | 175 passed, 1 warning |
| RAGOps live workflows | `.github/workflows/ragops.yml`, `.github/workflows/deploy.yml` | unresolved | not executed; production secrets not available |

## Known failures and gaps

| Item | Detail |
|---|---|
| `test_dedup.py` import binding | resolved with qdrant-client 1.13.3; full suite is green |
| Ingestion `chunks_indexed` counter | reports 0 for the first successful document, data itself is correct |
| Qdrant collection bootstrap | fixed: ingestion creates the collection before the dedupe scroll, verified by deleting the collection and re-ingesting |
| Input rail false positive | "What did the addendum waive?" blocked as OFF_DOMAIN |
| Ragas | not executed, no judge key |
| Replica sweeps 1/2/4 | not executed, host port bindings block `--scale` |
| FT-01, FT-02 | not executed, single node and single replica tonight |
