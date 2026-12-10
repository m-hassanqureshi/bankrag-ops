# ADR-0008: Gateway and Load Balancing

- Status: Accepted
- Date: 2026-12-10

## Context

SCALE-06 requires the API gateway to load balance across replicas and to be replicated itself.
SCALE-13 requires TLS termination, a CORS allowlist restricted to the frontend origin, API key
enforcement and per-client rate limiting. SCALE-14 requires that only the gateway and Grafana are
publicly reachable. QRY-09 requires distribution across healthy retrieval and generation replicas
without sticky sessions. REL-06 requires controlled backpressure (429 with `Retry-After`) instead of
unhandled 5xx under load. LOG-02 requires a `request_id` generated at the entry point, propagated
and returned.

Compose gives DNS round-robin across scaled containers, but no health-aware balancing, no TLS, no
rate limiting and no central place for body limits and timeouts. Those concerns have to live
somewhere; if they live in each service, they get implemented four times with four behaviours.

## Decision

nginx is the single entry point for HTTP traffic: reverse proxy, TLS terminator, load balancer and
edge policy point.

| Concern | Placement |
|---|---|
| TLS termination | nginx, certificate paths supplied by the host, never committed |
| Load balancing | nginx upstreams for gateway, retrieval and generation |
| API key check | gateway service, with nginx passing the Authorization header unchanged |
| Per-client rate limit | nginx `limit_req` at the edge, gateway enforces its own per-key limit |
| CORS allowlist | nginx response headers, restricted to the configured frontend origin |
| `request_id` | generated at nginx edge if absent, then gateway, then propagated by header |
| Body size limit | nginx, plus the service contract limit for defence in depth |
| Timeouts and retries | nginx for connection-level, services for call-level |

Only nginx (443) and Grafana (behind TLS and authentication) publish ports. Qdrant, RabbitMQ,
Prometheus, Loki, embedding, retrieval, generation and the workers stay on the private Compose
network (SCALE-14).

Certificate handling: the operator places certificates on the host and mounts them read-only. The
repository documents the expected paths and the renewal step, and contains no certificate material.
A local development mode serves plain HTTP on a distinct server block so `dev` does not need
certificates.

Replica balancing is upstream-based: `docker compose up -d --scale gateway=N` adds upstream peers
through Compose DNS, and nginx distributes requests without sticky sessions, because no service keeps
per-session state (QRY-09, SCALE-06). Retrieval and generation replicas sit behind the same nginx,
and their upstreams apply passive health checks so a dead replica leaves rotation.

## Alternatives

- Traefik. Label-driven configuration and automatic ACME, but it introduces a new config dialect and
  a dynamic-provider model that is more to learn than the nginx surface it replaces, and rate
  limiting is less direct.
- Caddy. Very short TLS configuration, but fewer built-in edge controls and the team has no
  operational experience with it on this stack.
- Cloud load balancer in front of the instance. Adds cost, a second account surface and an
  out-of-band configuration, while the free plan makes the instance itself the limit (ADR-0011).
- Gateway doing its own balancing without nginx. Would require every gateway replica to discover
  peers, retry, and still leaves TLS and rate limiting unsolved. Duplicates work nginx already does.
- Kubernetes ingress. Bonus scope (BON-04), and the deployment target is Compose.

## Consequences

Benefits: TLS, rate limiting, CORS, request IDs, body limits and timeouts are configured in one place
and testable with curl; services stay unaware of the edge; adding a replica needs no gateway change;
a 429 at the edge protects the whole pipeline during a load spike (REL-06).

Trade-offs: one more container and a configuration surface that must be edited whenever an upstream
is added. nginx behaviour differs between the HTTP and HTTPS server blocks, so the development path
does not exercise exactly what the demo path does. CORS must be updated if the frontend origin
changes, which pins a deployment domain (ADR-0014).

Risks:
- nginx is a single instance and therefore a single point of failure for the whole demo. Mitigation:
  restart policy, configuration kept minimal, and an explicit statement in the report that gateway
  replication does not cover the edge.
- Misconfigured rate limits reject legitimate load-test traffic and produce misleading results.
  Mitigation: document the limit and label each load run with its configured value (LOAD-07).
- Certificate expiry during grading. Mitigation: documented renewal step plus a check in the demo
  rehearsal (SUB-06).
- Header trust: a client-supplied `request_id` is honoured at the edge, so spoofing is possible.
  Mitigation: accept it only in the documented format, log it as provided, and always emit a
  gateway-generated ID alongside.

## Evidence

Requirements: SCALE-06, SCALE-13, SCALE-14, QRY-09, REL-06, LOG-02, SUB-08.
Spec: `docs/spec/requirements.md` (SCALE-06, SCALE-09, SCALE-13, SCALE-14, QRY-09, REL-06, LOG-02,
SUB-08), `docs/spec/assumptions.md` (A-01, A-08).
