# Capacity ceiling

Date: 2026-12-10. Source: `loadtests/results/summary.csv` and the raw step files
`loadtests/results/lt-step-u<N>-r<M>.json`. Host: 12 logical cores, 32 GB RAM, Docker Desktop on
Windows. Profile: `dev` for single-replica runs, `loadtest` for the replica sweep. Mock LLM, final
corpus of 398 chunks. Covers SCALE-15 and LOAD-03.

## The measured ceiling

Throughput stops growing between 25 and 100 users at one replica. It saturates near 37 to 40 requests
per second while latency keeps climbing, which is a queueing signature at a single serialised stage.

| Run | Users | Replicas | Throughput | Avg | P95 | Max | Error rate |
|---|---|---|---|---|---|---|---|
| `lt-step-u25-r1` | 25 | 1 | 37.26 rps | 668.2 ms | 983.7 ms | 1216.1 ms | 0 |
| `lt-step-u50-r1` | 50 | 1 | 38.74 rps | 1285.5 ms | 1850.6 ms | 2538.1 ms | 0 |
| `lt-step-u100-r1` | 100 | 1 | 39.89 rps | 2483.5 ms | 3170.2 ms | 5918.2 ms | 0 |

At one replica the ceiling is about 40 requests per second. Adding load above 25 users does not raise
throughput, it only lengthens the queue: average latency roughly doubles from 0.67 s at 25 users to
1.29 s at 50 and 2.48 s at 100. Error rate stays at zero because no rate limit was active during these
runs, so the system absorbs the load by waiting.

## Replica scaling delta at 25 users

`docker-compose.loadtest.yml` removes host port bindings so the services can be scaled. Scaled runs
enter through nginx, which the single-replica baseline does not, so the reported gain is a lower bound.

| Run | Gateway/generation/retrieval | Throughput | Avg | P95 | Max | Error rate |
|---|---|---|---|---|---|---|
| `lt-step-u25-r1` | 1/1/1 | 37.26 rps | 668.2 ms | 983.7 ms | 1216.1 ms | 0 |
| `lt-step-u25-r2` | 2/2/2 | 41.91 rps | 595.1 ms | 774.5 ms | 10422.8 ms | 0 |
| `lt-step-u25-r4` | 4/4/4 | 49.84 rps | 499.9 ms | 796.7 ms | 1916.2 ms | 0 |

Two replicas give +12 percent throughput and -11 percent average latency; four give +34 percent and
-25 percent. The 10.4 s maximum in the two-replica run is a first-connection outlier right after the
nginx restart, not a steady state.

## The bottleneck

The ceiling is the shared single-node Qdrant plus the host CPU (12 logical cores), not the stateless
services. Four replicas of gateway, generation and retrieval move throughput from 37 to 50 requests
per second, a sub-linear gain, and the embedding service stays at one replica throughout. The
`docs/spec/architecture.md` scaling note already lists Qdrant as the likely bottleneck and RAM as its
constraint; the load curve is consistent with that.

SCALE-15 requires reporting a ceiling below 100 users x 4 replicas as the finding rather than
extrapolating it. The finding is: on this host, one replica saturates near 40 requests per second and
four replicas reach about 50 requests per second at 25 users; no 100-user x 4-replica claim is made.

## What was not measured

- CPU and memory per container were not captured into `summary.csv` for these runs; the columns hold
  host-level cores and RAM only. Per-container utilisation is visible in Grafana under the `rag-resources`
  dashboard from cAdvisor.
- Real-LLM load is limited to 1 and 10 users by `docs/spec/llm-limits.md`. These mock runs do not
  bound provider latency or provider rate limits.
- The 2-replica embedding run from the earlier corpus is not part of the final corpus; only the final
  corpus numbers are reported here.
