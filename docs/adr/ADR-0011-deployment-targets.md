# ADR-0011: Deployment Targets

- Status: Accepted
- Date: 2026-12-10

## Context

ARCH-07 requires the whole system to start with `docker compose up --build -d` for the default and
`live` profiles. SUB-07 and SUB-08 require a deployment that succeeds and serves the gateway over
HTTPS at a documented URL. SUB-03 requires Grafana reachable at a live authenticated URL. SUB-09
requires an AWS budget alert. SCALE-15 requires the live deployment to fit the confirmed instance
ceiling and any measured ceiling below 100 users at 4 replicas to be reported as the finding.

LOAD-07 requires every results file to record host spec, profile, replica count, LLM mode, corpus hash
and evaluation-set version. That means the host is part of every number, so the host has to be known
before results are final.

Two facts shape the target. First, the project runs on a free plan, which has a credit and a time
limit rather than an elastic capacity. Second, the host is small: the cluster profile alone puts
three Qdrant nodes on it (ADR-0003), next to embedding, generation and observability.

## Decision

One AWS EC2 instance running Docker Compose. Free-plan eligible. Upper bound m7i-flex.large, about
2 vCPU and 8 GiB of RAM.

| Item | Value |
|---|---|
| Instance type | PROVISIONAL, to be pinned here once the owner confirms it |
| Ceiling | at most m7i-flex.large (about 2 vCPU, 8 GiB) |
| Local development host | PROVISIONAL until the owner supplies the spec |
| Profiles | `dev`, `cluster`, `live` (ADR-0003) |
| Orchestration | Docker Compose only |
| Public surface | nginx over HTTPS and Grafana only (ADR-0008) |

An instance type is not a decision until it is written down, so the type is recorded in this table
when confirmed and the PROVISIONAL marker is removed in the same change. Until then, no result may
claim a final host spec.

Local development hardware is also PROVISIONAL. Every result file records the host spec that
produced it, so a measurement on the local machine and a measurement on EC2 are never conflated.

Official load tests run on the stronger of the available hosts, and the run records which host it
was. If 100 concurrent users at 4 replicas is not physically reachable, the actual ceiling and the
bottleneck are reported as the finding (SCALE-15). No extrapolation from smaller runs.

Free-plan limits are a calendar constraint. Mitigation, in order: record the demo, export dashboards
as JSON and images, commit results and the report, and configure the budget alert (SUB-09) before the
window closes. The free-plan window is a hard deadline, not a technical limit; capacity does not
disappear, access does.

## Alternatives

- Local only, no cloud instance. Cheapest and simplest, but fails SUB-03, SUB-08 and FE-01, and
  assumption A-08 would force a tunnel that may not survive grading time.
- Multiple EC2 instances. Would spread Qdrant nodes and services, but Compose does not orchestrate
  across hosts, so it needs Swarm or manual networking, and free-plan credits do not stretch to it.
- Kubernetes on one node. Possible and on the bonus list (BON-04), but reintroduces cluster
  overhead for a workload Compose already handles, on a host that is memory-constrained.
- Managed services (managed Qdrant, managed RabbitMQ, RDS). Removes operational work and adds cost,
  credentials and network paths that the free plan does not cover.
- A larger paid instance. Would make 100 users at 4 replicas more plausible, but the plan budget is a
  stated constraint, so the honest ceiling is reported instead.

## Consequences

Benefits: one command brings up the system, which matches ARCH-07 and SUB-07; a single host makes
failure behaviour and resource contention observable rather than hidden behind a scheduler; the
small ceiling forces the report to state a real bottleneck instead of a theoretical one.

Trade-offs: one host means one failure domain, so replication covers container failure, not host
failure, and the report must say so. Memory is shared between Qdrant, embedding and observability, so
the cluster profile may need trimming. Load results are specific to this host and do not generalise
without the recorded spec.

Risks:
- Instance type not confirmed before results are written. Mitigation: PROVISIONAL markers plus the
  LOAD-07 host field, and a checks pass before any result is called final.
- Free-plan credit or time expiry mid-experiment. Mitigation: budget alert (SUB-09), early export of
  dashboards and results, and a recorded demo as the fallback evidence.
- Memory pressure causing OOM kills that look like application bugs. Mitigation: per-container memory
  metrics (MON-06) and a documented minimum profile for the demo.
- Sustained CPU saturation skewing latency numbers. Mitigation: record observed CPU per run and label
  CPU-bound runs in the report rather than presenting them as general results.

## Evidence

Requirements: SCALE-15, SUB-03, SUB-07, SUB-08, SUB-09, LOAD-07, ARCH-07.
Spec: `docs/spec/requirements.md` (ARCH-07, SCALE-15, SUB-03, SUB-07, SUB-08, SUB-09, LOAD-07),
`docs/spec/assumptions.md` (Q-05, A-01, A-04, A-08, A-11).
