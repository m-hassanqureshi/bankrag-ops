# Traceability Matrix

Every requirement in `docs/spec/requirements.md` appears exactly once. `TBD` means the owning phase
has not produced it yet: task = Phase 4, test = Phase 3. A row reaches `verified` only when its
evidence artifact exists and its command reproduces it.

| REQ | Assignment § | Spec section | Task | Test | Evidence artifact | State |
|---|---|---|---|---|---|---|
| ARCH-01 | 3 | docs/spec/architecture.md | TBD | TBD | docs/spec/architecture.md | spec'd |
| ARCH-02 | 3 | docs/spec/architecture.md | TBD | TBD | docs/spec/contracts/embedding.openapi.yaml | spec'd |
| ARCH-03 | 3 | docs/spec/architecture.md | TBD | TBD | services/*/Dockerfile | spec'd |
| ARCH-04 | 3 | docs/spec/architecture.md | TBD | TBD | docs/spec/contracts/ | spec'd |
| ARCH-05 | 3 | docs/spec/architecture.md | TBD | TBD | tests/fault_tolerance/test_online_during_ingestion.md | spec'd |
| ARCH-06 | 3 | docs/spec/architecture.md | TBD | TBD | .env.example, checks.md | spec'd |
| ARCH-07 | 3 | docs/spec/architecture.md | TBD | TBD | checks.md | spec'd |
| ARCH-08 | 3 | docs/spec/architecture.md | TBD | TBD | tests/integration/test_health_metrics.py | spec'd |
| ARCH-09 | 3 | docs/spec/architecture.md | TBD | TBD | docs/spec/contracts/messages/ | spec'd |
| ING-01 | 3.1 | docs/spec/architecture.md | TBD | TBD | tests/unit/test_parser.py | spec'd |
| ING-02 | 3.1 | docs/spec/architecture.md | TBD | TBD | tests/unit/test_chunking.py | spec'd |
| ING-03 | 3.1 | docs/spec/architecture.md | TBD | TBD | tests/integration/test_ingestion_embedding.py | spec'd |
| ING-04 | 3.1 | docs/spec/architecture.md | TBD | TBD | tests/integration/test_ingestion_qdrant.py | spec'd |
| ING-05 | 3.1 | docs/spec/architecture.md | TBD | TBD | tests/fault_tolerance/test_online_during_ingestion.md | spec'd |
| ING-06 | 3.1 | docs/spec/architecture.md | TBD | TBD | tests/unit/test_dedup.py | spec'd |
| ING-07 | 3.1 | docs/spec/architecture.md | TBD | TBD | tests/fault_tolerance/test_invalid_document.md | spec'd |
| ING-08 | 3.1 | docs/spec/architecture.md | TBD | TBD | docs/spec/contracts/ingestion.openapi.yaml | spec'd |
| ING-09 | 3.1 | docs/spec/architecture.md | TBD | TBD | tests/integration/test_rabbitmq_pipeline.py | spec'd |
| ING-10 | 3.1 | docs/spec/architecture.md | TBD | TBD | tests/fault_tolerance/test_poison_message.md | spec'd |
| ING-11 | 3.1 | docs/spec/architecture.md | TBD | TBD | tests/unit/test_manifest_guard.py | spec'd |
| ING-12 | 3.1 | docs/spec/architecture.md | TBD | TBD | tests/unit/test_pii_redaction.py | spec'd |
| ING-13 | 3.1 | docs/spec/architecture.md | TBD | TBD | tests/integration/test_document_lifecycle.py | spec'd |
| QRY-01 | 3.2 | docs/spec/architecture.md | TBD | TBD | docs/spec/contracts/gateway.openapi.yaml | spec'd |
| QRY-02 | 3.2 | docs/spec/architecture.md | TBD | TBD | tests/integration/test_embedding_parity.py | spec'd |
| QRY-03 | 3.2 | docs/spec/architecture.md | TBD | TBD | tests/integration/test_retrieval.py | spec'd |
| QRY-04 | 3.2 | docs/spec/architecture.md | TBD | TBD | tests/unit/test_prompt_builder.py | spec'd |
| QRY-05 | 3.2 | docs/spec/architecture.md | TBD | TBD | tests/fault_tolerance/test_llm_unavailable.md | spec'd |
| QRY-06 | 3.2 | docs/spec/architecture.md | TBD | TBD | tests/integration/test_citations.py | spec'd |
| QRY-07 | 3.2 | docs/spec/architecture.md | TBD | TBD | tests/integration/test_abstention.py | spec'd |
| QRY-08 | 3.2 | docs/spec/architecture.md | TBD | TBD | docs/spec/observability.md | spec'd |
| QRY-09 | 3.2 | docs/spec/architecture.md | TBD | TBD | loadtests/results/scale_r4_u50.csv | spec'd |
| QRY-10 | 3.2, 7.2 | docs/spec/architecture.md | TBD | TBD | tests/unit/test_context_budget.py | spec'd |
| QRY-11 | 3.2, 7.2 | docs/spec/architecture.md | TBD | TBD | services/evaluation/results/eval_query_expansion.json | spec'd |
| DATA-01 | 4 | docs/spec/contracts/manifest-row.schema.json | TBD | TBD | data/manifest.csv | spec'd |
| DATA-02 | 4 | docs/spec/contracts/manifest-row.schema.json | TBD | TBD | data/manifest.csv | spec'd |
| DATA-03 | 4.1, 7.1 | docs/spec/contracts/manifest-row.schema.json | TBD | TBD | data/eval/questions.jsonl | spec'd |
| DATA-04 | 4.1 | docs/spec/contracts/manifest-row.schema.json | TBD | TBD | services/evaluation/results/*.json | spec'd |
| DATA-05 | 4 | docs/spec/contracts/manifest-row.schema.json | TBD | TBD | data/raw/SOURCES.md | spec'd |
| DATA-06 | 4 | docs/spec/contracts/manifest-row.schema.json | TBD | TBD | data/manifest.csv, README.md | spec'd |
| SCALE-01 | 5 | docs/spec/architecture.md | TBD | TBD | loadtests/results/ingest_workers_{1,2,4}.csv | spec'd |
| SCALE-02 | 5 | docs/spec/architecture.md | TBD | TBD | loadtests/results/scale_r{1,2,4}_u50.csv | spec'd |
| SCALE-03 | 5, 5.1 | docs/spec/architecture.md | TBD | TBD | infra/qdrant/README.md | spec'd |
| SCALE-04 | 5 | docs/spec/architecture.md | TBD | TBD | loadtests/results/scale_r{1,2,4}_u50.csv | spec'd |
| SCALE-05 | 5 | docs/spec/architecture.md | TBD | TBD | loadtests/results/scale_r{1,2,4}_u50.csv | spec'd |
| SCALE-06 | 5 | docs/spec/architecture.md | TBD | TBD | loadtests/results/scale_r{1,2,4}_u50.csv | spec'd |
| SCALE-07 | 5 | docs/spec/architecture.md | TBD | TBD | checks.md | spec'd |
| SCALE-08 | 5 | docs/spec/architecture.md | TBD | TBD | services/evaluation/results/eval_parallel.json | spec'd |
| SCALE-09 | 5.1 | docs/spec/architecture.md | TBD | TBD | README.md, checks.md | spec'd |
| SCALE-10 | 5.1 | docs/spec/architecture.md | TBD | TBD | tests/fault_tolerance/README.md | spec'd |
| SCALE-11 | 5.1 | docs/spec/architecture.md | TBD | TBD | checks.md, docs/evidence/log-samples.json | spec'd |
| SCALE-12 | 5.1 | docs/spec/architecture.md | TBD | TBD | docker-compose.yml | spec'd |
| SCALE-13 | 5.1 | docs/spec/architecture.md | TBD | TBD | docs/spec/contracts/gateway.openapi.yaml | spec'd |
| SCALE-14 | 5.1 | docs/spec/architecture.md | TBD | TBD | docker-compose.yml, infra/nginx/nginx.conf | spec'd |
| SCALE-15 | 5.1 | docs/spec/architecture.md | TBD | TBD | docs/evidence/capacity-ceiling.md | spec'd |
| MON-01 | 6 | docs/spec/observability.md | TBD | TBD | docs/spec/observability.md | spec'd |
| MON-02 | 6 | docs/spec/observability.md | TBD | TBD | docs/evidence/latency-percentiles.csv | spec'd |
| MON-03 | 6 | docs/spec/observability.md | TBD | TBD | infra/grafana/dashboards/rag-overview.json | spec'd |
| MON-04 | 6 | docs/spec/observability.md | TBD | TBD | docs/spec/observability.md | spec'd |
| MON-05 | 6 | docs/spec/observability.md | TBD | TBD | infra/prometheus/rules/rag-alerts.yml | spec'd |
| MON-06 | 6 | docs/spec/observability.md | TBD | TBD | infra/grafana/dashboards/rag-resources.json | spec'd |
| MON-07 | 6 | docs/spec/observability.md | TBD | TBD | infra/grafana/dashboards/rag-llm.json | spec'd |
| MON-08 | 6 | docs/spec/observability.md | TBD | TBD | infra/grafana/dashboards/rag-ingestion.json | spec'd |
| MON-09 | 6 | docs/spec/observability.md | TBD | TBD | infra/grafana/dashboards/rag-qdrant.json | spec'd |
| MON-10 | 6 | docs/spec/observability.md | TBD | TBD | docs/spec/observability.md | spec'd |
| MON-11 | 6 | docs/spec/observability.md | TBD | TBD | infra/prometheus/prometheus.yml | spec'd |
| MON-12 | 6 | docs/spec/observability.md | TBD | TBD | infra/grafana/provisioning/ | spec'd |
| LOG-01 | 6.1 | docs/spec/observability.md | TBD | TBD | docs/spec/contracts/log-record.schema.json | spec'd |
| LOG-02 | 6.1 | docs/spec/observability.md | TBD | TBD | tests/integration/test_request_id.py | spec'd |
| LOG-03 | 6.1 | docs/spec/observability.md | TBD | TBD | tests/unit/test_log_redaction.py | spec'd |
| LOG-04 | 6.1 | docs/spec/observability.md | TBD | TBD | docs/evidence/loki-queries.md | spec'd |
| LOG-05 | 6.1 | docs/spec/observability.md | TBD | TBD | infra/prometheus/rules/rag-alerts.yml | spec'd |
| LOG-06 | 6.1 | docs/spec/observability.md | TBD | TBD | infra/prometheus/rules/ | spec'd |
| EVAL-01 | 7 | docs/spec/contracts/evaluation.openapi.yaml | TBD | TBD | services/evaluation/results/eval_baseline.json | spec'd |
| EVAL-02 | 7 | docs/spec/contracts/evaluation.openapi.yaml | TBD | TBD | services/evaluation/results/eval_baseline.json | spec'd |
| EVAL-03 | 7 | docs/spec/contracts/evaluation.openapi.yaml | TBD | TBD | docs/evidence/latency-percentiles.csv | spec'd |
| EVAL-04 | 7.1 | docs/spec/contracts/evaluation.openapi.yaml | TBD | TBD | services/evaluation/results/abstention.json | spec'd |
| EVAL-05 | 7 | docs/spec/contracts/evaluation.openapi.yaml | TBD | TBD | services/evaluation/results/*.json | spec'd |
| EVAL-06 | 7 | docs/spec/contracts/evaluation.openapi.yaml | TBD | TBD | Makefile, .github/workflows/ | spec'd |
| EVAL-07 | 7.2 | docs/spec/contracts/evaluation.openapi.yaml | TBD | TBD | docs/adr/ADR-0013-evaluation-judge.md | spec'd |
| EVAL-08 | 7.2 | docs/spec/contracts/evaluation.openapi.yaml | TBD | TBD | services/evaluation/results/eval_parallel.json | spec'd |
| EVAL-09 | 7 | docs/spec/contracts/evaluation.openapi.yaml | TBD | TBD | services/evaluation/results/eval_baseline.json | spec'd |
| EXP-01 | 7.2 | docs/plan/experiments.md | TBD | TBD | docs/plan/experiments.md | spec'd |
| EXP-02 | 7.2 | docs/plan/experiments.md | TBD | TBD | services/evaluation/results/eval_<config>.json | spec'd |
| EXP-03 | 7.2 | docs/plan/experiments.md | TBD | TBD | docs/report/technical-report.md | spec'd |
| EXP-04 | 7.2 | docs/plan/experiments.md | TBD | TBD | docs/plan/experiments.md | spec'd |
| LOAD-01 | 8 | docs/plan/milestones.md | TBD | TBD | loadtests/results/ | spec'd |
| LOAD-02 | 8 | docs/plan/milestones.md | TBD | TBD | loadtests/results/ | spec'd |
| LOAD-03 | 8 | docs/plan/milestones.md | TBD | TBD | loadtests/results/summary.csv | spec'd |
| LOAD-04 | 8 | docs/plan/milestones.md | TBD | TBD | docs/report/figures/ | spec'd |
| LOAD-05 | 8 | docs/plan/milestones.md | TBD | TBD | loadtests/mock_llm/README.md | spec'd |
| LOAD-06 | 8 | docs/plan/milestones.md | TBD | TBD | docs/spec/llm-limits.md | spec'd |
| LOAD-07 | 8 | docs/plan/milestones.md | TBD | TBD | loadtests/results/*.csv | spec'd |
| LOAD-08 | 8 | docs/plan/milestones.md | TBD | TBD | docs/spec/llm-limits.md, loadtests/results/ | spec'd |
| REL-01 | 9 | docs/spec/architecture.md | TBD | TBD | tests/fault_tolerance/test_embedding_replica_down.md | spec'd |
| REL-02 | 9 | docs/spec/architecture.md | TBD | TBD | tests/fault_tolerance/test_qdrant_node_down.md | spec'd |
| REL-03 | 9 | docs/spec/architecture.md | TBD | TBD | tests/fault_tolerance/test_llm_unavailable.md | spec'd |
| REL-04 | 9 | docs/spec/architecture.md | TBD | TBD | tests/fault_tolerance/test_invalid_document.md | spec'd |
| REL-05 | 9 | docs/spec/architecture.md | TBD | TBD | tests/fault_tolerance/test_duplicate_document.md | spec'd |
| REL-06 | 9 | docs/spec/architecture.md | TBD | TBD | tests/fault_tolerance/test_high_load.md | spec'd |
| REL-07 | 9 | docs/spec/architecture.md | TBD | TBD | tests/fault_tolerance/test_no_context_abstain.md | spec'd |
| SUB-01 | 10 | docs/spec/deployment.md | TBD | TBD | README.md, docs/spec/architecture.md | spec'd |
| SUB-02 | 10 | docs/spec/deployment.md | TBD | TBD | README.md | spec'd |
| SUB-03 | 10 | docs/spec/deployment.md | TBD | TBD | checks.md | spec'd |
| SUB-04 | 10 | docs/spec/deployment.md | TBD | TBD | loadtests/, services/evaluation/ | spec'd |
| SUB-05 | 10 | docs/spec/deployment.md | TBD | TBD | docs/report/technical-report.md | spec'd |
| SUB-06 | 10 | docs/spec/deployment.md | TBD | TBD | checks.md | spec'd |
| SUB-07 | 10 | docs/spec/deployment.md | TBD | TBD | checks.md | spec'd |
| SUB-08 | 10 | docs/spec/deployment.md | TBD | TBD | docs/spec/deployment.md | spec'd |
| SUB-09 | 10 | docs/spec/deployment.md | TBD | TBD | docs/evidence/aws-budget-alert.md | spec'd |
| SUB-10 | 10 | docs/spec/deployment.md | TBD | TBD | docs/spec/architecture.md, docs/report/figures/architecture.svg | spec'd |
| SUB-11 | 10 | docs/spec/deployment.md | TBD | TBD | docs/spec/conventions.md | spec'd |
| GRD-01 | 3.2 | docs/spec/architecture.md | TBD | TBD | services/generation/rails/ | spec'd |
| GRD-02 | 3.2 | docs/spec/architecture.md | TBD | TBD | tests/integration/test_output_rail.py | spec'd |
| GRD-03 | 3.2 | docs/spec/architecture.md | TBD | TBD | infra/grafana/dashboards/rag-guardrails.json | spec'd |
| GRD-04 | 3.2 | docs/spec/architecture.md | TBD | TBD | tests/fault_tolerance/test_guardrail_down.md | spec'd |
| GRD-05 | 3.2 | docs/spec/architecture.md | TBD | TBD | services/generation/rails/config.yml | spec'd |
| GRD-06 | 3.2 | docs/spec/architecture.md | TBD | TBD | tests/unit/test_egress_redaction.py | spec'd |
| FE-01 | 10 | docs/spec/deployment.md | TBD | TBD | docs/spec/deployment.md | spec'd |
| FE-02 | 10 | docs/spec/deployment.md | TBD | TBD | .env.example | spec'd |
| FE-03 | 10 | docs/spec/deployment.md | TBD | TBD | frontend/README.md | spec'd |
| FE-04 | 10 | docs/spec/deployment.md | TBD | TBD | tests/integration/test_frontend_states.md | spec'd |
| FE-05 | 10 | docs/spec/deployment.md | TBD | TBD | docs/spec/deployment.md | spec'd |
| BON-01 | 11 | docs/plan/milestones.md | TBD | TBD | docs/adr/ADR-0010-caching.md | spec'd |
| BON-02 | 11 | docs/plan/milestones.md | TBD | TBD | services/evaluation/results/eval_rerank.json | spec'd |
| BON-04 | 11 | docs/plan/milestones.md | TBD | TBD | infra/k8s/ | spec'd |
| BON-05 | 11 | docs/plan/milestones.md | TBD | TBD | infra/tempo/ | spec'd |
| BON-06 | 11 | docs/plan/milestones.md | TBD | TBD | .github/workflows/eval.yml | spec'd |
| BON-07 | 11 | docs/plan/milestones.md | TBD | TBD | tests/integration/test_doc_versioning.py | spec'd |
