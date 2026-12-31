# ADR-0025: EC2 Hardware Scope for Retrieval Advances

- Status: Accepted
- Date: 2026-12-31

## Context

The live deployment target recorded in `infra/live/README.md` is one EC2 instance sized at or below
`m7i-flex.large`, with 2 vCPU and 8 GiB of RAM. The host has no GPU and already runs the full
compose stack, including Qdrant, embedding, RabbitMQ, observability and Grafana. The instance type
is still marked provisional in the live runbook, so this decision applies to that documented
ceiling until the owner confirms the exact type.

Four retrieval advances were assessed:

- Hybrid dense plus BM25 retrieval with RRF fusion.
- Lexical reranking.
- Parent context expansion.
- Optional cross-encoder reranking, multilingual embedding switch and ColPali visual embeddings.

Frozen 50-question mock evaluation showed dense citation hit 0.775, hybrid without rerank 0.875,
hybrid plus lexical rerank 0.925, and hybrid plus rerank plus parent expansion 0.925 at higher
latency. Cross-encoder, multilingual reindex and ColPali were not measured on the EC2 host.

## Decision

1. Keep hybrid dense plus BM25 retrieval with RRF and lexical reranking as the deployment default.
   Both run on CPU and produced the measured citation-hit gain.
2. Keep parent context expansion disabled by default. The flag remains available for experiments,
   but it showed no citation gain and about 14 ms extra latency.
3. Do not deploy the cross-encoder reranker on this EC2 host. The backend remains optional code
   behind `RETRIEVAL_RERANKER_BACKEND=cross_encoder`, but `fastembed` stays out of the retrieval
   image and the default stays `lexical`.
4. Do not adopt ColPali visual embeddings for this deployment. It requires a GPU, a multimodal
   embedding service, a multi-vector Qdrant schema and a full visual reindex, which does not fit the
   2 vCPU and 8 GiB host.
5. Keep the existing embedding model `BAAI/bge-small-en-v1.5` and the existing collection. Do not
   switch to a multilingual embedding model without an EC2 benchmark, a new collection or full
   reindex, and a product requirement for Urdu retrieval.
6. Keep CPU OCR with `eng+urd`. Urdu OCR may recover readable text, but those pages stay a known
   coverage gap unless a multilingual retrieval path is later approved and measured.

## Alternatives

- Deploy the cross-encoder reranker on CPU: no measured gain over lexical reranking, and it adds
  model load time, RAM use and query latency on a 2 vCPU host.
- Switch to a multilingual embedding model now: affects every query and requires a full reindex
  and evaluation. Deferred until Urdu coverage is a confirmed requirement and EC2 latency and
  memory are measured.
- Adopt ColPali: stronger layout and script handling, but requires GPU infrastructure and a new
  collection schema. Rejected for the current deployment envelope.
- Enable parent expansion by default: no measured citation gain and extra latency. Kept behind the
  existing disabled flag.

## Consequences

Benefits: the deployed pipeline keeps the measured quality gain with CPU-only cost, avoids GPU
infrastructure and avoids latency-only features. Trade-offs: Urdu pages remain a documented
coverage gap, and cross-encoder precision is not available on this host. Risks: if the EC2
instance is changed or a GPU endpoint is added, this decision must be revisited with fresh
measurements.

## Evidence

- `infra/live/README.md`: EC2 instance type upper bound `m7i-flex.large`, 2 vCPU, 8 GiB.
- `docs/spec/assumptions.md`: hardware assumption Q-05 and A-04.
- `docs/evidence/eval-retrieval-strategies.md`: dense, hybrid and rerank measurements.
- `docs/evidence/eval-expand-context-run.json`: parent expansion result.
- `docker-compose.yml`: retrieval defaults and embedding model.
- `services/retrieval/requirements.txt`: no `fastembed` dependency.
