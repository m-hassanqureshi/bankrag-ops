# ADR-0004: Embedding Model

- Status: Accepted
- Date: 2026-12-10

## Context

ARCH-02 requires indexing and querying to use the identical embedding artefact, pinned by a shared
`embedding_version` recorded on every chunk and every query. ING-03 requires embeddings to come
from the embedding service over HTTP, so ingestion cannot load a model locally. QRY-02 requires the
query path to use the same version as the index.

The host is CPU only and shared with Qdrant, generation and observability (ADR-0011, assumption
A-02). No fine-tuning budget exists (A-07). A hosted embedding API would remove CPU load but adds a
per-call cost, another quota to record (LOAD-06) and a network dependency in the ingestion path.

The failure mode that matters most is silent: if the index was built with one model and a query is
embedded with another, retrieval still returns results and the answers simply get worse. That is
undetectable from error rates, so it has to be prevented structurally.

## Decision

Model: `BAAI/bge-small-en-v1.5`, 384 dimensions, CPU inference, open source, executed inside the
embedding service process. No hosted embedding API anywhere in the pipeline.

The model is pinned by git revision, not by a floating name. `embedding_version` is derived from
that pin, for example `bge-small-en-v1.5@<revision>`, and is the same string in the index payload,
the query path, the logs and the experiment configs (ARCH-02, EXP-04).

Embeddings are L2-normalised, and Qdrant collections use cosine distance. Normalisation happens in
the service, not in callers, so there is exactly one place that can get it wrong.

Configuration lives in `.env` and is never baked into the image:

| Setting | Nature |
|---|---|
| batch size | config value, set in .env |
| max sequence length | config value, set in .env, must not exceed model limit |
| thread count | config value, set in .env |
| request timeout | config value, set in .env |

Every chunk payload stores `embedding_version`. On boot the retrieval service compares its
configured version with the version reported by the embedding service and with the collection
metadata it is about to serve. A mismatch is a startup failure, not a warning (ARCH-02, QRY-02).

Token counting for chunking uses this model's tokenizer so the chunk budget matches what the model
actually sees (see ADR-0007).

## Alternatives

- `BAAI/bge-base-en-v1.5`, 768 dimensions. Higher reported retrieval quality than the small model,
  but doubles vector size and index memory, and raises per-chunk CPU cost on a host that also runs
  the vector store. Rejected for core; a candidate arm if EXP-01 needs an embedding-model variable.
- `intfloat/e5-small-v2`, 384 dimensions. Comparable size, but requires `query:` and `passage:`
  prefixes, which adds a preprocessing rule that must be identical on both paths, and the prefix
  contract is easy to break silently.
- `sentence-transformers/all-MiniLM-L6-v2`, 384 dimensions. Smaller and widely used, but its
  retrieval quality on this corpus is unmeasured and there is no evidence it beats BGE-small here.
  Would need the same evaluation set to justify, which is the cost of any swap.
- Hosted embedding API. No CPU cost, but per-call money, a provider quota in the hot path, a
  network hop inside ingestion, and the same version-parity risk with less control over the pin.
- Larger local model with GPU. No GPU budget exists (A-07), and the demo host has none.

## Consequences

Benefits: 384 dimensions keep the index small and the per-chunk cost low; CPU-only keeps the demo
portable and avoids a second provider; a git-pinned artefact gives reproducible vectors across
machines; normalisation and version checks remove the most damaging silent failure.

Trade-offs: retrieval quality is below what a larger or hosted model would give, and that gap cannot
be closed by configuration. CPU inference competes with generation and Qdrant for the same cores,
so embedding replicas help throughput only until the host is saturated (SCALE-02). Batching adds
latency to single-document ingestion but is required for throughput.

Risks:
- Version drift between index and query. Mitigation: payload field, boot validation, and a parity
  integration test (QRY-02, ARCH-02).
- CPU saturation under load. Mitigation: measure embedding stage latency separately (MON-04) and
  report the replication scaling curve from SCALE-02 runs instead of assuming linear scaling.
- Model revision disappears or is re-tagged upstream. Mitigation: pin by revision and keep the
  resolved artefact in the local model cache used by the image build.
- Truncation beyond max sequence length silently drops text. Mitigation: chunk sizes stay below the
  configured limit, and the tokenizer is the same one used for chunking.

## Evidence

Requirements: ARCH-02, ING-03, QRY-02, QRY-03, SCALE-02, MON-04.
Spec: `docs/spec/requirements.md` (ARCH-02, ING-03, QRY-02, QRY-03, SCALE-02, MON-04),
`docs/spec/assumptions.md` (A-02, A-07, Q-05).
