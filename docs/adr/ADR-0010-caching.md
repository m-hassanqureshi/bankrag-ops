# ADR-0010: Caching

- Status: Accepted (deferred)
- Date: 2026-12-10

## Context

BON-01 offers Redis caching of embeddings, retrieval results or answers, with measured hit rate and
latency delta. LOAD-03 requires every run to record throughput, latency, error rate and resource use.
QRY-08 requires per-stage durations per query. Evaluation requires the same pipeline the load tests
exercise.

A cache changes the system that is being measured. Once answers or retrieval results are served from
a cache, throughput and latency describe the cache plus the pipeline, and the two cannot be separated
after the fact. Hit rate also depends on the query distribution, which is unknown until the load
tests exist.

There is a second reason to be careful: a cached answer is only safe if the key covers every input
that can change the answer. `embedding_version`, collection, top-k and prompt version all have to be
in the key, or a configuration change silently serves answers from a different system.

## Decision

No cache in the core milestones. No Redis container in the default or `live` profiles. Every path
that produces a reported number is uncached.

Caching is deferred to BON-01 and is gated on the baseline existing. If it is attempted, it follows
these rules:

| Layer | Cacheable | Key must include |
|---|---|---|
| Query embedding | yes | `embedding_version`, normalised query text |
| Retrieval result set | yes | `embedding_version`, collection, filters, top-k |
| Answer | yes | prompt template version, top-k, collection, model name, guardrail rail version |

Additional conditions: one layer at a time, TTL config value set in .env, hit rate and latency delta
reported, memory reported, and results written to a separate file so baseline figures stay
comparable. Any measured improvement is stated with the load profile that produced it.

Deferral is not a rejection. It is a decision that the measurement has to come first, because a
cache without a measured hit rate is a guess with a container attached.

## Alternatives

- Cache now, Redis for embeddings and retrieval. Shortens repeat latency on the demo, but every
  LOAD-03 and EVAL number becomes conditional on hit rate, and the report would have to explain a
  system that changes behaviour between runs.
- In-memory LRU per replica only. No extra container, but hit rate divides across replicas, memory is
  invisible to container metrics (MON-06), and the cache disappears with the pod, so numbers are not
  reproducible.
- No cache ever. Simple and honest, but leaves a cheap bonus unclaimed and gives the report nothing
  to say about caching trade-offs.
- CDN or edge caching of answers. Cannot key on a POST body safely, risks serving one client's answer
  to another, and bypasses API key accounting and rate limiting.
- Embedding-only cache now. The layer with the least correctness risk, but it still changes measured
  embedding-stage latency (MON-04) and would need a labelled run to stay honest.

## Consequences

Benefits: reported numbers describe the real pipeline; fewer stateful services to run and monitor on
a constrained host; no stale-answer class of bugs; no key-completeness bug to debug during the demo.

Trade-offs: identical repeated questions are slower than they could be, and a demo that repeats the
same question gets no speed-up. The report has to argue the omission rather than show a win, which is
weaker material than a measured improvement but is honest.

Risks:
- A cache added late under time pressure, without measurement, invalidating earlier results.
  Mitigation: this ADR is the gate, and BON-01 must cite it.
- If BON-01 is attempted, a key that misses a configuration input serves wrong answers. Mitigation:
  the table above is normative and the key is built by one function, not inline at call sites.
- A Redis container in `live` competes for memory with Qdrant and the embedding service. Mitigation:
  bonus work runs after M6 and is measured under the recorded host spec (LOAD-07).

## Evidence

Requirements: BON-01, LOAD-03, QRY-08.
Spec: `docs/spec/requirements.md` (BON-01, LOAD-03, QRY-08, MON-06),
`docs/spec/assumptions.md` (A-10, A-12).
