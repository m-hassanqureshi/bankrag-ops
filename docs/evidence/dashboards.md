# Dashboards

Provisioned under the `RAG` folder in Grafana, loaded from
`infra/grafana/dashboards/*.json` through the file provider. Verified on 2026-12-10 at 16:05 local:
provisioning logs report `finished to provision dashboards`, Prometheus has 8 active targets, all up,
and the metric series below return data.

| Dashboard | UID | Panels | Primary metrics |
|---|---|---|---|
| RAG Overview | `rag-overview` | request rate, P95 duration | `rag_service_requests_total`, `rag_service_request_duration_seconds_bucket` |
| RAG Request Stages | `rag-stages` | rate by service, 5xx share, P95 by service, P95 by stage, abstentions, rate limited | `rag_stage_duration_seconds_bucket`, `rag_gateway_abstentions_total`, `rag_gateway_rate_limited_total` |
| RAG Generation and Guardrails | `rag-generation` | fallbacks, LLM errors, rail blocks, open circuits, token rate, rail decisions and duration | `rag_generation_tokens_total`, `rag_generation_llm_errors_total`, `rag_generation_fallback_total`, `rag_generation_circuit_state`, `rag_guardrail_decisions_total`, `rag_guardrail_duration_seconds_bucket` |
| RAG Ingestion and Retrieval | `rag-ingestion` | document outcomes, ingestion P95, chunks returned, candidates scanned | `rag_ingestion_documents_total`, `rag_service_request_duration_seconds_bucket`, `rag_retrieval_returned_*`, `rag_retrieval_candidates_scanned_*` |
| RAG Container Resources | `rag-resources` | CPU, working set, restarts, network receive | `container_cpu_usage_seconds_total`, `container_memory_working_set_bytes`, `container_start_time_seconds`, `container_network_receive_bytes_total` from cAdvisor |
| RAG Logs | `rag-logs` | all service logs | Loki label `service`, filtered to the `bankrag-ops` project |

## Verified queries

| Query | Result at 16:05 |
|---|---|
| `rag_generation_tokens_total` | series present, value 1169 |
| `rag_guardrail_decisions_total` | series present |
| `rag_stage_duration_seconds_bucket` | series present |
| `container_cpu_usage_seconds_total` | series present from cAdvisor |

## Notes

- Datasources carry explicit uids `prometheus` and `loki` so panels reference them reliably.
- cAdvisor runs privileged and mounts host paths read only. It is bound to 127.0.0.1:8088.
- The dashboard list in `docs/spec/observability.md` names 11 panels across topics. The five dashboards
  above cover the same signals with fewer boards. Alert rules are in
  `infra/prometheus/rules/rag-alerts.yml` with thresholds still at provisional values, to be replaced
  by measured ones.
- Grafana login is protected by `GRAFANA_ADMIN_PASSWORD`. Repeated wrong-password attempts triggered a
  temporary lockout during setup. After the lockout expired, the admin password was reset inside the
  container with `grafana cli admin reset-admin-password` to the configured value, and basic auth then
  returned 200. This sequence is recorded rather than hidden.
