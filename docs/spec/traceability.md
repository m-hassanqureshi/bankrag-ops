# Traceability Matrix

Every requirement in `docs/spec/requirements.md` appears exactly once. `TBD` means the owning phase
has not produced it yet: task = Phase 4. Test IDs are defined in `docs/spec/test-plan.md`.
A row reaches `verified` only when its evidence artifact exists and its command reproduces it.
State values on 2026-12-10: `verified` means the evidence exists and the check ran (see `checks.md`); `implemented` means code and tests exist but the requirement-level measurement has not been recorded; `spec'd` means only the specification exists.
| REQ | Assignment § | Spec section | Task | Test | Evidence artifact | State |
|---|---|---|---|---|---|---|
| ARCH-01 | 3 | docs/spec/architecture.md | T-001 | CT-01..06, IT-gateway-01 | docs/spec/architecture.md | | implemented |
| ARCH-02 | 3 | docs/spec/architecture.md | T-009 | CT-01..06, IT-gateway-01 | docs/spec/contracts/embedding.openapi.yaml | | verified |
| ARCH-03 | 3 | docs/spec/architecture.md | T-001 | CT-01..06, IT-gateway-01 | services/*/Dockerfile | | implemented |
| ARCH-04 | 3 | docs/spec/architecture.md | T-002 | CT-01..06, IT-gateway-01 | docs/spec/contracts/ | | implemented |
| ARCH-05 | 3 | docs/spec/architecture.md | T-011 | CT-01..06, IT-gateway-01 | tests/fault_tolerance/test_online_during_ingestion.md | | implemented |
| ARCH-06 | 3 | docs/spec/architecture.md | T-002, T-003 | CT-01..06, IT-gateway-01 | .env.example, checks.md | | verified |
| ARCH-07 | 3 | docs/spec/architecture.md | T-001, T-045 | CT-01..06, IT-gateway-01 | checks.md | | verified |
| ARCH-08 | 3 | docs/spec/architecture.md | T-001 | CT-01..06, IT-gateway-01 | tests/integration/test_health_metrics.py | | verified |
| ARCH-09 | 3 | docs/spec/architecture.md | T-006, T-028 | CT-01..06, IT-gateway-01 | docs/spec/contracts/messages/ | | implemented |
| ING-01 | 3.1 | docs/spec/architecture.md | T-007 | UT-ingestion, IT-ingestion-01..06, FT-04, FT-05 | tests/unit/test_parser.py | | implemented |
| ING-02 | 3.1 | docs/spec/architecture.md | T-008 | UT-ingestion, IT-ingestion-01..06, FT-04, FT-05 | tests/unit/test_chunking.py | | implemented |
| ING-03 | 3.1 | docs/spec/architecture.md | T-009 | UT-ingestion, IT-ingestion-01..06, FT-04, FT-05 | tests/integration/test_ingestion_embedding.py | | implemented |
| ING-04 | 3.1 | docs/spec/architecture.md | T-012 | UT-ingestion, IT-ingestion-01..06, FT-04, FT-05 | tests/integration/test_ingestion_qdrant.py | | verified |
| ING-05 | 3.1 | docs/spec/architecture.md | T-011 | UT-ingestion, IT-ingestion-01..06, FT-04, FT-05 | tests/fault_tolerance/test_online_during_ingestion.md | | implemented |
| ING-06 | 3.1 | docs/spec/architecture.md | T-011 | UT-ingestion, IT-ingestion-01..06, FT-04, FT-05 | tests/unit/test_dedup.py | | verified |
| ING-07 | 3.1 | docs/spec/architecture.md | T-013 | UT-ingestion, IT-ingestion-01..06, FT-04, FT-05 | tests/fault_tolerance/test_invalid_document.md | | implemented |
| ING-08 | 3.1 | docs/spec/architecture.md | T-010 | UT-ingestion, IT-ingestion-01..06, FT-04, FT-05 | docs/spec/contracts/ingestion.openapi.yaml | | implemented |
| ING-09 | 3.1 | docs/spec/architecture.md | T-006, T-011 | UT-ingestion, IT-ingestion-01..06, FT-04, FT-05 | tests/integration/test_rabbitmq_pipeline.py | | implemented |
| ING-10 | 3.1 | docs/spec/architecture.md | T-013 | UT-ingestion, IT-ingestion-01..06, FT-04, FT-05 | tests/fault_tolerance/test_poison_message.md | | implemented |
| ING-11 | 3.1 | docs/spec/architecture.md | T-013 | UT-ingestion, IT-ingestion-01..06, FT-04, FT-05 | tests/unit/test_manifest_guard.py | | verified |
| ING-12 | 3.1 | docs/spec/architecture.md | T-053 | UT-ingestion, IT-ingestion-01..06, FT-04, FT-05 | tests/unit/test_pii_redaction.py | | implemented |
| ING-13 | 3.1 | docs/spec/architecture.md | T-054 | UT-ingestion, IT-ingestion-01..06, FT-04, FT-05 | tests/integration/test_document_lifecycle.py | | implemented |
| QRY-01 | 3.2 | docs/spec/architecture.md | T-016 | UT-generation, IT-generation-01..03, IT-gateway-01..02 | docs/spec/contracts/gateway.openapi.yaml | | verified |
| QRY-02 | 3.2 | docs/spec/architecture.md | T-009 | UT-generation, IT-generation-01..03, IT-gateway-01..02 | tests/integration/test_embedding_parity.py | | implemented |
| QRY-03 | 3.2 | docs/spec/architecture.md | T-015 | UT-generation, IT-generation-01..03, IT-gateway-01..02 | tests/integration/test_retrieval.py | | implemented |
| QRY-04 | 3.2 | docs/spec/architecture.md | T-017 | UT-generation, IT-generation-01..03, IT-gateway-01..02 | tests/unit/test_prompt_builder.py | | implemented |
| QRY-05 | 3.2 | docs/spec/architecture.md | T-016, T-018 | UT-generation, IT-generation-01..03, IT-gateway-01..02 | tests/fault_tolerance/test_llm_unavailable.md | | implemented |
| QRY-06 | 3.2 | docs/spec/architecture.md | T-019 | UT-generation, IT-generation-01..03, IT-gateway-01..02 | tests/integration/test_citations.py | | verified |
| QRY-07 | 3.2 | docs/spec/architecture.md | T-020 | UT-generation, IT-generation-01..03, IT-gateway-01..02 | tests/integration/test_abstention.py | | verified |
| QRY-08 | 3.2 | docs/spec/architecture.md | T-024 | UT-generation, IT-generation-01..03, IT-gateway-01..02 | docs/spec/observability.md | | spec'd |
| QRY-09 | 3.2 | docs/spec/architecture.md | T-039 | UT-generation, IT-generation-01..03, IT-gateway-01..02 | loadtests/results/scale_r4_u50.csv | | spec'd |
| QRY-10 | 3.2, 7.2 | docs/spec/architecture.md | T-017 | UT-generation, IT-generation-01..03, IT-gateway-01..02 | tests/unit/test_context_budget.py | | implemented |
| QRY-11 | 3.2, 7.2 | docs/spec/architecture.md | T-035 | UT-generation, IT-generation-01..03, IT-gateway-01..02 | services/evaluation/results/eval_query_expansion.json | | spec'd |
| DATA-01 | 4 | docs/spec/contracts/manifest-row.schema.json | T-004 | EV-01, EX-08, quota check | data/manifest.csv | | implemented |
| DATA-02 | 4 | docs/spec/contracts/manifest-row.schema.json | T-004, T-031 | EV-01, EX-08, quota check | data/manifest.csv | | implemented |
| DATA-03 | 4.1, 7.1 | docs/spec/contracts/manifest-row.schema.json | T-031 | EV-01, EX-08, quota check | data/eval/questions.jsonl | | spec'd |
| DATA-04 | 4.1 | docs/spec/contracts/manifest-row.schema.json | T-032 | EV-01, EX-08, quota check | services/evaluation/results/*.json | | spec'd |
| DATA-05 | 4 | docs/spec/contracts/manifest-row.schema.json | T-004 | EV-01, EX-08, quota check | data/raw/SOURCES.md | | implemented |
| DATA-06 | 4 | docs/spec/contracts/manifest-row.schema.json | T-004 | EV-01, EX-08, quota check | data/manifest.csv, README.md | | spec'd |
| SCALE-01 | 5 | docs/spec/architecture.md | T-040 | LT-*, FT-01, FT-02, FT-06 | loadtests/results/ingest_workers_{1,2,4}.csv | | spec'd |
| SCALE-02 | 5 | docs/spec/architecture.md | T-039 | LT-*, FT-01, FT-02, FT-06 | loadtests/results/scale_r{1,2,4}_u50.csv | | verified |
| SCALE-03 | 5, 5.1 | docs/spec/architecture.md | T-005 | LT-*, FT-01, FT-02, FT-06 | infra/qdrant/README.md | | verified |
| SCALE-04 | 5 | docs/spec/architecture.md | T-039 | LT-*, FT-01, FT-02, FT-06 | loadtests/results/scale_r{1,2,4}_u50.csv | | spec'd |
| SCALE-05 | 5 | docs/spec/architecture.md | T-039 | LT-*, FT-01, FT-02, FT-06 | loadtests/results/scale_r{1,2,4}_u50.csv | | spec'd |
| SCALE-06 | 5 | docs/spec/architecture.md | T-039 | LT-*, FT-01, FT-02, FT-06 | loadtests/results/scale_r{1,2,4}_u50.csv | | verified |
| SCALE-07 | 5 | docs/spec/architecture.md | T-001 | LT-*, FT-01, FT-02, FT-06 | checks.md | | verified |
| SCALE-08 | 5 | docs/spec/architecture.md | T-032 | LT-*, FT-01, FT-02, FT-06 | services/evaluation/results/eval_parallel.json | | spec'd |
| SCALE-09 | 5.1 | docs/spec/architecture.md | T-039 | LT-*, FT-01, FT-02, FT-06 | README.md, checks.md | | spec'd |
| SCALE-10 | 5.1 | docs/spec/architecture.md | T-018 | LT-*, FT-01, FT-02, FT-06 | tests/fault_tolerance/README.md | | spec'd |
| SCALE-11 | 5.1 | docs/spec/architecture.md | T-003 | LT-*, FT-01, FT-02, FT-06 | checks.md, docs/evidence/log-samples.json | | spec'd |
| SCALE-12 | 5.1 | docs/spec/architecture.md | T-005, T-045 | LT-*, FT-01, FT-02, FT-06 | docker-compose.yml | | verified |
| SCALE-13 | 5.1 | docs/spec/architecture.md | T-022 | LT-*, FT-01, FT-02, FT-06 | docs/spec/contracts/gateway.openapi.yaml | | spec'd |
| SCALE-14 | 5.1 | docs/spec/architecture.md | T-022, T-045 | LT-*, FT-01, FT-02, FT-06 | docker-compose.yml, infra/nginx/nginx.conf | | spec'd |
| SCALE-15 | 5.1 | docs/spec/architecture.md | T-044, T-046 | LT-*, FT-01, FT-02, FT-06 | docs/evidence/capacity-ceiling.md | | spec'd |
| MON-01 | 6 | docs/spec/observability.md | T-024 | promtool check, alert fire test | docs/spec/observability.md | | verified |
| MON-02 | 6 | docs/spec/observability.md | T-024 | promtool check, alert fire test | docs/evidence/latency-percentiles.csv | | implemented |
| MON-03 | 6 | docs/spec/observability.md | T-026 | promtool check, alert fire test | infra/grafana/dashboards/rag-overview.json | | verified |
| MON-04 | 6 | docs/spec/observability.md | T-024 | promtool check, alert fire test | docs/spec/observability.md | | implemented |
| MON-05 | 6 | docs/spec/observability.md | T-024 | promtool check, alert fire test | infra/prometheus/rules/rag-alerts.yml | | implemented |
| MON-06 | 6 | docs/spec/observability.md | T-026 | promtool check, alert fire test | infra/grafana/dashboards/rag-resources.json | | spec'd |
| MON-07 | 6 | docs/spec/observability.md | T-024 | promtool check, alert fire test | infra/grafana/dashboards/rag-llm.json | | spec'd |
| MON-08 | 6 | docs/spec/observability.md | T-014, T-030 | promtool check, alert fire test | infra/grafana/dashboards/rag-ingestion.json | | spec'd |
| MON-09 | 6 | docs/spec/observability.md | T-030 | promtool check, alert fire test | infra/grafana/dashboards/rag-qdrant.json | | verified |
| MON-10 | 6 | docs/spec/observability.md | T-030 | promtool check, alert fire test | docs/spec/observability.md | | spec'd |
| MON-11 | 6 | docs/spec/observability.md | T-025 | promtool check, alert fire test | infra/prometheus/prometheus.yml | | spec'd |
| MON-12 | 6 | docs/spec/observability.md | T-026 | promtool check, alert fire test | infra/grafana/provisioning/ | | spec'd |
| LOG-01 | 6.1 | docs/spec/observability.md | T-014, T-029 | CT-04, IT-gateway-01 | docs/spec/contracts/log-record.schema.json | | verified |
| LOG-02 | 6.1 | docs/spec/observability.md | T-028 | CT-04, IT-gateway-01 | tests/integration/test_request_id.py | | implemented |
| LOG-03 | 6.1 | docs/spec/observability.md | T-029 | CT-04, IT-gateway-01 | tests/unit/test_log_redaction.py | | implemented |
| LOG-04 | 6.1 | docs/spec/observability.md | T-027 | CT-04, IT-gateway-01 | docs/evidence/loki-queries.md | | implemented |
| LOG-05 | 6.1 | docs/spec/observability.md | T-025 | CT-04, IT-gateway-01 | infra/prometheus/rules/rag-alerts.yml | | verified |
| LOG-06 | 6.1 | docs/spec/observability.md | T-025 | CT-04, IT-gateway-01 | infra/prometheus/rules/ | | spec'd |
| EVAL-01 | 7 | docs/spec/contracts/evaluation.openapi.yaml | T-032 | EV-01..05 | services/evaluation/results/eval_baseline.json | | verified |
| EVAL-02 | 7 | docs/spec/contracts/evaluation.openapi.yaml | T-036 | EV-01..05 | services/evaluation/results/eval_baseline.json | | spec'd |
| EVAL-03 | 7 | docs/spec/contracts/evaluation.openapi.yaml | T-036 | EV-01..05 | docs/evidence/latency-percentiles.csv | | implemented |
| EVAL-04 | 7.1 | docs/spec/contracts/evaluation.openapi.yaml | T-034 | EV-01..05 | services/evaluation/results/abstention.json | | verified |
| EVAL-05 | 7 | docs/spec/contracts/evaluation.openapi.yaml | T-032 | EV-01..05 | services/evaluation/results/*.json | | spec'd |
| EVAL-06 | 7 | docs/spec/contracts/evaluation.openapi.yaml | T-032 | EV-01..05 | Makefile, .github/workflows/ | | spec'd |
| EVAL-07 | 7.2 | docs/spec/contracts/evaluation.openapi.yaml | T-033 | EV-01..05 | docs/adr/ADR-0013-evaluation-judge.md | | spec'd |
| EVAL-08 | 7.2 | docs/spec/contracts/evaluation.openapi.yaml | T-032 | EV-01..05 | services/evaluation/results/eval_parallel.json | | spec'd |
| EVAL-09 | 7 | docs/spec/contracts/evaluation.openapi.yaml | T-036 | EV-01..05 | services/evaluation/results/eval_baseline.json | | spec'd |
| EXP-01 | 7.2 | docs/plan/experiments.md | T-035 | XT-<config> | docs/plan/experiments.md | | verified |
| EXP-02 | 7.2 | docs/plan/experiments.md | T-035 | XT-<config> | services/evaluation/results/eval_<config>.json | | spec'd |
| EXP-03 | 7.2 | docs/plan/experiments.md | T-036, T-050 | XT-<config> | docs/report/technical-report.md | | spec'd |
| EXP-04 | 7.2 | docs/plan/experiments.md | T-008 | XT-<config> | docs/plan/experiments.md | | spec'd |
| LOAD-01 | 8 | docs/spec/test-plan.md | T-037 | LT-*, LT-ingest-* | loadtests/results/ | | spec'd |
| LOAD-02 | 8 | docs/spec/test-plan.md | T-037 | LT-*, LT-ingest-* | loadtests/results/ | | spec'd |
| LOAD-03 | 8 | docs/spec/test-plan.md | T-037 | LT-*, LT-ingest-* | loadtests/results/summary.csv | | spec'd |
| LOAD-04 | 8 | docs/spec/test-plan.md | T-039 | LT-*, LT-ingest-* | docs/report/figures/ | | spec'd |
| LOAD-05 | 8 | docs/spec/test-plan.md | T-038 | LT-*, LT-ingest-* | loadtests/mock_llm/README.md | | spec'd |
| LOAD-06 | 8 | docs/spec/test-plan.md | T-033 | LT-*, LT-ingest-* | docs/spec/llm-limits.md | | spec'd |
| LOAD-07 | 8 | docs/spec/test-plan.md | T-037 | LT-*, LT-ingest-* | loadtests/results/*.csv | | spec'd |
| LOAD-08 | 8 | docs/spec/test-plan.md | T-039 | LT-*, LT-ingest-* | docs/spec/llm-limits.md, loadtests/results/ | | spec'd |
| REL-01 | 9 | docs/spec/architecture.md | T-041 | FT-01 | tests/fault_tolerance/test_embedding_replica_down.md | | verified |
| REL-02 | 9 | docs/spec/architecture.md | T-041 | FT-02 | tests/fault_tolerance/test_qdrant_node_down.md | | spec'd |
| REL-03 | 9 | docs/spec/architecture.md | T-018, T-042 | FT-03 | tests/fault_tolerance/test_llm_unavailable.md | | verified |
| REL-04 | 9 | docs/spec/architecture.md | T-013, T-043 | FT-04 | tests/fault_tolerance/test_invalid_document.md | | spec'd |
| REL-05 | 9 | docs/spec/architecture.md | T-013, T-043 | FT-05 | tests/fault_tolerance/test_duplicate_document.md | | verified |
| REL-06 | 9 | docs/spec/architecture.md | T-043 | FT-06 | tests/fault_tolerance/test_high_load.md | | verified |
| REL-07 | 9 | docs/spec/architecture.md | T-043 | FT-07 | tests/fault_tolerance/test_no_context_abstain.md | | spec'd |
| SUB-01 | 10 | docs/spec/deployment.md | T-048 | clean checkout rehearsal, compose up check | README.md, docs/spec/architecture.md | | verified |
| SUB-02 | 10 | docs/spec/deployment.md | T-048 | clean checkout rehearsal, compose up check | README.md | | spec'd |
| SUB-03 | 10 | docs/spec/deployment.md | T-051 | clean checkout rehearsal, compose up check | checks.md | | spec'd |
| SUB-04 | 10 | docs/spec/deployment.md | T-052 | clean checkout rehearsal, compose up check | loadtests/, services/evaluation/ | | spec'd |
| SUB-05 | 10 | docs/spec/deployment.md | T-049, T-050 | clean checkout rehearsal, compose up check | docs/report/technical-report.md | | spec'd |
| SUB-06 | 10 | docs/spec/deployment.md | T-051 | clean checkout rehearsal, compose up check | checks.md | | verified |
| SUB-07 | 10 | docs/spec/deployment.md | T-051 | clean checkout rehearsal, compose up check | checks.md | | spec'd |
| SUB-08 | 10 | docs/spec/deployment.md | T-047 | clean checkout rehearsal, compose up check | docs/spec/deployment.md | | spec'd |
| SUB-09 | 10 | docs/spec/deployment.md | T-046 | clean checkout rehearsal, compose up check | docs/evidence/aws-budget-alert.md | | verified |
| SUB-10 | 10 | docs/spec/deployment.md | T-049 | clean checkout rehearsal, compose up check | docs/spec/architecture.md, docs/report/figures/architecture.svg | | spec'd |
| SUB-11 | 10 | docs/spec/deployment.md | T-002, T-052 | clean checkout rehearsal, compose up check | docs/spec/conventions.md | | verified |
| GRD-01 | 3.2 | docs/spec/architecture.md | T-021 | UT-generation, FT-09, EX-05, EX-06 | services/generation/rails/ | | implemented |
| GRD-02 | 3.2 | docs/spec/architecture.md | T-021 | UT-generation, FT-09, EX-05, EX-06 | tests/integration/test_output_rail.py | | implemented |
| GRD-03 | 3.2 | docs/spec/architecture.md | T-030 | UT-generation, FT-09, EX-05, EX-06 | infra/grafana/dashboards/rag-guardrails.json | | implemented |
| GRD-04 | 3.2 | docs/spec/architecture.md | T-021, T-042 | UT-generation, FT-09, EX-05, EX-06 | tests/fault_tolerance/test_guardrail_down.md | | implemented |
| GRD-05 | 3.2 | docs/spec/architecture.md | T-021 | UT-generation, FT-09, EX-05, EX-06 | services/generation/rails/config.yml | | implemented |
| GRD-06 | 3.2 | docs/spec/architecture.md | T-021 | UT-generation, FT-09, EX-05, EX-06 | tests/unit/test_egress_redaction.py | | verified |
| FE-01 | 10 | docs/spec/deployment.md | T-023 | browser checks, IT-gateway-02 | docs/spec/deployment.md | | implemented |
| FE-02 | 10 | docs/spec/deployment.md | T-023 | browser checks, IT-gateway-02 | .env.example | | implemented |
| FE-03 | 10 | docs/spec/deployment.md | T-023 | browser checks, IT-gateway-02 | frontend/README.md | | implemented |
| FE-04 | 10 | docs/spec/deployment.md | T-023 | browser checks, IT-gateway-02 | tests/integration/test_frontend_states.md | | implemented |
| FE-05 | 10 | docs/spec/deployment.md | T-047 | browser checks, IT-gateway-02 | docs/spec/deployment.md | | implemented |
| BON-01 | 11 | docs/plan/milestones.md | not scheduled | per bonus ADR | docs/adr/ADR-0010-caching.md | | spec'd |
| BON-02 | 11 | docs/plan/milestones.md | not scheduled | per bonus ADR | services/evaluation/results/eval_rerank.json | | spec'd |
| BON-04 | 11 | docs/plan/milestones.md | not scheduled | per bonus ADR | infra/k8s/ | | spec'd |
| BON-05 | 11 | docs/plan/milestones.md | not scheduled | per bonus ADR | infra/tempo/ | | spec'd |
| BON-06 | 11 | docs/plan/milestones.md | not scheduled | per bonus ADR | .github/workflows/eval.yml | | spec'd |
| BON-07 | 11 | docs/plan/milestones.md | not scheduled | per bonus ADR | tests/integration/test_doc_versioning.py | | spec'd |
