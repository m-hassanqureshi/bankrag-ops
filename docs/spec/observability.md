# Observability

Covers MON-01 to MON-12 and LOG-01 to LOG-06. Metric names are the contract: dashboards, alerts and
tests refer to these exact names. Every threshold here is `TBD by measurement` and is set only from
a recorded run.

## 1. Naming and label rules

| Rule | Detail |
|---|---|
| Prefix | `rag_` for application metrics, `rabbitmq_` and `qdrant_` for exporter metrics, `container_` for cAdvisor |
| Units | Seconds for all durations (`_seconds`), bytes for sizes (`_bytes`), dimensionless counters otherwise |
| Types | `_total` is a counter, `_seconds` and `_bytes` histograms state their buckets in config, gauges have no suffix word |
| Forbidden labels | `request_id`, `question`, `job_id`, `doc_id`, `session_id`, `url`. These belong in logs, not metric labels |
| Allowed label cardinality | Enumerated values only, for example `status`, `error_class`, `provider`, `collection`, `stage` |
| Naming of stage | `stage` label values: `parse`, `chunk`, `embed`, `upsert`, `prompt`, `llm`, `rail_input`, `rail_output`, `qdrant` |

## 2. Metric catalogue

| Metric | Type | Labels | Unit | Owning service | Covers |
|---|---|---|---|---|---|
| `rag_gateway_requests_total` | counter | `method`, `path`, `status_class` | requests | gateway | MON-01 |
| `rag_gateway_request_duration_seconds` | histogram | `path`, `status_class` | seconds | gateway | MON-02, MON-03 |
| `rag_gateway_inflight_requests` | gauge | none | requests | gateway | MON-01 |
| `rag_gateway_rate_limited_total` | counter | `reason` | events | gateway | REL-06 |
| `rag_gateway_abstentions_total` | counter | `reason` | responses | gateway | QRY-07 |
| `rag_gateway_upstream_errors_total` | counter | `upstream`, `error_class` | events | gateway | MON-05 |
| `rag_stage_duration_seconds` | histogram | `stage`, `service` | seconds | all app services | MON-04 |
| `rag_retrieval_chunks_returned` | histogram | `collection` | chunks | retrieval | QRY-03 |
| `rag_retrieval_empty_results_total` | counter | `collection` | requests | retrieval | QRY-07 |
| `rag_retrieval_qdrant_errors_total` | counter | `error_class` | events | retrieval | MON-05 |
| `rag_embedding_texts_total` | counter | `model`, `embedding_version` | texts | embedding | MON-01 |
| `rag_embedding_batch_size` | histogram | `model` | texts | embedding | SCALE-02 |
| `rag_embedding_errors_total` | counter | `error_class` | events | embedding | MON-05 |
| `rag_model_info` | gauge (always 1) | `model`, `revision`, `dim`, `embedding_version` | info | embedding | ARCH-02 |
| `rag_generation_tokens_total` | counter | `provider`, `model`, `direction` (`input`, `output`) | tokens | generation | MON-07 |
| `rag_generation_estimated_cost_usd_total` | counter | `provider`, `model` | USD, `estimated` | generation | MON-10 |
| `rag_generation_llm_errors_total` | counter | `provider`, `error_class`, `status` | events | generation | MON-05, REL-03 |
| `rag_generation_fallback_total` | counter | `from_provider`, `to_provider`, `reason` | events | generation | REL-03 |
| `rag_generation_circuit_state` | gauge | `provider` (0 closed, 1 half open, 2 open) | state | generation | REL-03 |
| `rag_guardrail_decisions_total` | counter | `rail` (`input`, `output`), `decision` (`pass`, `block`, `rewrite`, `abstain`), `reason` | events | generation | GRD-03 |
| `rag_guardrail_duration_seconds` | histogram | `rail` | seconds | generation | GRD-03, MON-04 |
| `rag_ingestion_documents_total` | counter | `status` (`indexed`, `duplicate`, `failed`) | documents | ingestion | MON-08 |
| `rag_ingestion_chunks_indexed_total` | counter | `doc_type` | chunks | ingestion | MON-08 |
| `rag_ingestion_duplicates_total` | counter | `doc_type` | documents | ingestion | ING-06 |
| `rag_ingestion_stage_errors_total` | counter | `stage`, `error_class` | events | ingestion | ING-07 |
| `rag_ingestion_workers_busy` | gauge | `queue` | workers | ingestion | SCALE-01 |
| `rabbitmq_queue_messages` | gauge | `queue`, `state` (`ready`, `unacked`) | messages | rabbitmq exporter | MON-08 |
| `rabbitmq_queue_publish_total` | counter | `queue`, `result` | messages | rabbitmq exporter | ING-09 |
| `rabbitmq_queue_consume_total` | counter | `queue`, `result` | messages | rabbitmq exporter | ING-10 |
| `rabbitmq_dead_lettered_total` | counter | `queue` | messages | rabbitmq exporter | ING-10 |
| `qdrant_collections_vectors_total` | gauge | `collection` | vectors | qdrant exporter | MON-09 |
| `qdrant_requests_duration_seconds` | histogram | `method`, `endpoint`, `status` | seconds | qdrant exporter | MON-09 |
| `qdrant_storage_bytes` | gauge | `collection` | bytes | qdrant exporter | MON-09 |
| `rag_eval_questions_total` | counter | `status` (`scored`, `failed`, `skipped`) | questions | evaluation | EVAL-05 |
| `rag_eval_run_duration_seconds` | histogram | `config_id` | seconds | evaluation | EVAL-08 |
| `rag_eval_score` | gauge | `metric`, `config_id`, `eval_set_version` | score 0 to 1 | evaluation | EVAL-02 |
| `rag_eval_judge_tokens_total` | counter | `provider`, `model` | tokens | evaluation | EVAL-07 |
| `container_cpu_usage_seconds_total` | counter | `container` | CPU seconds | cAdvisor | MON-06 |
| `container_memory_working_set_bytes` | gauge | `container` | bytes | cAdvisor | MON-06 |
| `up` | gauge | `job`, `instance` | 1 or 0 | Prometheus | LOG-05 |

## 3. Histogram buckets

Buckets are config. Starting sets below are placeholders to be replaced after the first measurement
run, and the replacement is recorded here with the run file that justified it.

| Family | Placeholder buckets (seconds) |
|---|---|
| Gateway end-to-end | `[0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10]`, extend the top bucket after measuring |
| LLM stage | `[0.1, 0.25, 0.5, 1, 2, 5, 10, 20]` |
| Embedding and retrieval | `[0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1]` |
| Ingestion stages | `[0.1, 0.5, 1, 2, 5, 10, 30, 60]` |

## 4. Required log fields

Schema: `docs/spec/contracts/log-record.schema.json`. One record per unit of work, JSON only, no
multi-line stack traces as separate records.

| Field | Type | Required | Notes |
|---|---|---|---|
| `timestamp` | RFC 3339 string | yes | UTC, millisecond precision |
| `level` | enum `debug,info,warn,error` | yes | 4xx client errors are `warn` |
| `service` | string | yes | Matches compose service name |
| `request_id` | string | yes | See propagation below |
| `job_id` | string | ingestion only | |
| `message` | string | yes | Short, stable, greppable |
| `duration_ms` | number | when a stage completes | |
| `stage` | string | optional | Same vocabulary as the metric `stage` label |
| `http.method`, `http.path`, `http.status` | strings and int | gateway, retrieval, generation | Path is the route template, not the raw URL |
| `error.code`, `error.type`, `error.message`, `error.retryable` | mixed | on error | `message` is sanitized |
| `retrieved_doc_ids` | string array | retrieval and generation | Chunk or doc ids, never full text |
| `llm_error.provider`, `.status`, `.code` | mixed | on provider failure | Includes which provider in the chain failed |
| `guardrail.rail`, `.decision`, `.reason` | mixed | on rail decision | |
| `tokens.input`, `.output` | int | generation | |
| Forbidden | never logged | n/a | API keys, `Authorization`, full prompts, raw document text, customer identifiers |

Promtail extracts `service`, `level`, `request_id` as labels from the JSON body. Loki queries in the
report use `{service="generation"} | json | request_id="..."`.

## 5. Request ID propagation

| Hop | Mechanism | Requirement |
|---|---|---|
| Client to nginx | `X-Request-ID` optional | LOG-02 |
| nginx to gateway | passes or generates, sets `X-Request-ID` | LOG-02 |
| gateway to services | forwards `X-Request-ID` on every HTTP call | LOG-02 |
| gateway to ingestion | forwards, ingestion copies into the job record | ING-08 |
| ingestion to RabbitMQ | `request_id` in message properties headers and body | ARCH-09 |
| worker and generator | echo into every log record and outbound provider call metadata | LOG-01 |
| response to client | `X-Request-ID` header always returned | LOG-02 |
| error envelope | `error.request_id` equals the header value | QRY-05 |

## 6. Alert rules

File: `infra/prometheus/rules/rag-alerts.yml`. Thresholds are set only from a recorded run. The
latency and error alerts were calibrated on 2026-12-10 from `loadtests/results/summary.csv`; the queue
alert remains unset because no backlog run exists.

| Alert | Severity | Expression (skeleton) | For | Threshold state | Runbook |
|---|---|---|---|---|---|
| `RagHighLatencyP95` | warning | `histogram_quantile(0.95, sum by (le) (rate(rag_service_request_duration_seconds_bucket[5m]))) > $LATENCY_SLO` | 10m | 1.5 s, about twice the 983.7 ms P95 measured at 25 users, run `lt-step-u25-r1` | `docs/runbooks/high-latency.md` |
| `RagHighErrorRate` | critical | `sum(rate(rag_service_requests_total{status="5xx"}[5m])) / clamp_min(sum(rate(rag_service_requests_total[5m])), 0.001) > $ERROR_RATE` | 5m | 0.02, measured error rate was 0 in every final run | `docs/runbooks/high-error-rate.md` |
| `RagServiceDown` | critical | `up{job=~".+"} == 0` | 2m | `$MISSING_UP` = 0 | `docs/runbooks/service-down.md` |
| `RagQueueBacklog` | warning | `rabbitmq_queue_messages{state="ready"} > $QUEUE_DEPTH` | 10m | TBD, no backlog measurement yet | `docs/runbooks/queue-backlog.md` |
| `RagLlmCircuitOpen` | warning | `rag_generation_circuit_state{state="open"} > 0` | 5m | state open | `docs/runbooks/llm-failover.md` |

Note: the shipped rules use `rag_service_requests_total{status="5xx"}` because every service exports
that shared series; the table's older gateway-specific name was a spec draft. Prometheus loaded all
three shipped rules with health `ok` on 2026-12-10 at 16:57 local.

At least three alerts are required by LOG-05; five are defined. Alert thresholds appear in config
only after a run exists, and the report states which run set them.

## 7. Grafana dashboards

Provisioned from `infra/grafana/dashboards/*.json` with datasources from
`infra/grafana/provisioning/` (MON-12).

| Dashboard | Row | Panels |
|---|---|---|
| `rag-overview` | traffic | request rate by path, error rate by status class, inflight requests |
| `rag-overview` | latency | P50, P95, P99 end-to-end, latency heatmap, slowest path table |
| `rag-overview` | quality signals | abstention rate by reason, citation count distribution, empty-retrieval rate |
| `rag-stages` | pipeline | embedding, retrieval, guardrail input, guardrail output, LLM stage P95 as stacked series |
| `rag-resources` | containers | CPU per container, memory working set per container, restarts (MON-06) |
| `rag-ingestion` | queue | ready and unacked messages, publish and consume rate, dead-letter count |
| `rag-ingestion` | throughput | documents per second, chunks per second, failures by stage |
| `rag-qdrant` | store | vector count per collection, query latency, storage bytes, collection status |
| `rag-llm` | tokens | input and output tokens per model, estimated cost per model, fallback count, circuit state |
| `rag-guardrails` | rails | decisions by rail and reason, rail latency P95, block rate |
| `rag-eval` | quality | score per metric per config, abstention accuracy, judge tokens, run duration |

Dashboards must show real series only. Panels with no data stay empty rather than being filled with
sample values.

## 8. Retention and scrape

| Item | Value | Rationale |
|---|---|---|
| Scrape interval | config, default 15s | TBD after load runs |
| Prometheus retention | config, covers the full experiment window | MON-11 |
| Loki retention | config, covers the full experiment window | LOG-04 |
| Dashboard provisioning | on container start | MON-12 |

## 9. TODO before the report

- Replace every `$THRESHOLD` with the value justified by a named run file.
- Record which metrics fired during each fault-injection test.
- Add screenshot or panel JSON references for each dashboard to `docs/evidence/`.
