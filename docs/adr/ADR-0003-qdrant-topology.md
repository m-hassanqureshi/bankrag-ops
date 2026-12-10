# ADR-0003: Qdrant Topology

- Status: Accepted
- Date: 2026-12-10

## Context

SCALE-03 requires sharding and replication to be configured and demonstrated, not described.
REL-02 requires a node-failure test that records which operations still work instead of assuming
the cluster degrades gracefully. Both run on a single Docker host (ADR-0011), with Compose as the
only orchestrator, so every Qdrant node is a container on the same machine and peer discovery has
to be explicit.

Qdrant cluster metadata is managed by Raft, which needs a majority of nodes to agree. That single
fact drives the node count: one node has no redundancy, two nodes lose the majority as soon as one
dies, three nodes keep a majority with one failure. Reads and writes are governed separately by
shard placement and replication factor, so "the cluster is up" and "search still works" are
different questions.

Q-03 in `docs/spec/assumptions.md` left this open because Compose-based replication needs explicit
node IDs, peer addresses and per-node volumes.

## Decision

Three Compose profiles, selected with `--profile`:

| Profile | Qdrant nodes | shard_number | replication_factor | Purpose |
|---|---|---|---|---|
| `dev` | 1 | 2 | 1 | fast iteration, mock LLM, no cluster overhead |
| `cluster` | 3 | 2 | 2 | replication and node-failure demonstration |
| `live` | sized for host | 2 | 2 | demo host, values pinned per ADR-0011 |

`cluster` is the profile used for the REL-02 demonstration and for the Qdrant dashboard panels
(MON-09). Each node has its own volume path, its own node ID and an explicit peer list; no node is
started without the others, and restart order is documented in `infra/qdrant/README.md`.

Three nodes because Raft needs a majority: with three nodes, one failure leaves two, which is still
a majority for collection and cluster management operations. With two nodes, one failure leaves
one, and cluster management stops even though some reads may continue, which makes the failure
demo confusing and the recovery story weak.

Fallback to two nodes is permitted only if host RAM forces it, and only after this ADR is amended
in the same change. A silent topology change would invalidate every result that records a replica
count (LOAD-07), so the amendment is mandatory rather than advisory.

The REL-02 test kills one node and records the observed outcome per operation:

| Operation | Expectation before the test |
|---|---|
| search | continues while a replica of each shard is reachable |
| upsert | continues if the write quorum for the shard is met |
| collection change | continues while a Raft majority exists |
| second node down | collection change expected to fail; reads may continue |

The table states expectations only. The committed test result records what actually happened, with
the operation, the outcome and the error text, and the report quotes that file.

## Alternatives

- Single node with `shard_number=2`, `replication_factor=1`. Shows sharding, cannot show
  replication, and makes REL-02 untestable. Rejected as the primary demonstration; kept as `dev`.
- Two-node cluster with replication factor 2. Halves the memory footprint and survives a data-node
  loss for reads, but loses Raft majority on that same failure, so the more visible operations are
  the ones that break. Rejected except as the recorded RAM fallback above.
- Single node plus a Kubernetes multi-node note. Cheap, but the requirement says demonstrated, and
  a note is not a demonstration. Kubernetes is bonus scope (BON-04).
- External managed Qdrant. Removes the topology work and the failure test entirely, adds a paid
  dependency and a network path, and conflicts with a local-first Compose deployment.

## Consequences

Benefits: a real replication demonstration, a failure test that produces evidence instead of
assertions, and a `dev` profile that stays light enough for day-to-day work. Sharding also gives a
honest answer for SCALE-03 instead of a config field with no behaviour behind it.

Trade-offs: three Qdrant containers triple the memory and CPU reservation of the vector store on a
host that also runs embedding, generation and observability. Compose peer configuration is more
fragile than a single container: a stale volume or a bad node ID prevents the cluster from forming.
Restarts need a documented order, and collection creation must set shard and replication counts
explicitly, because defaults differ from the profile intent.

Risks:
- Host RAM cannot hold three nodes plus services. Mitigation: measure before the demo, use the
  recorded two-node fallback if needed, and report the deviation.
- All nodes share one host, so replication covers container and node failure, not host failure. The
  report must say this plainly rather than implying high availability.
- A cluster that fails to form looks like a retrieval bug. Mitigation: readiness must check cluster
  health, not only the HTTP port (ARCH-08).
- Demonstrating failure on the demo host risks leaving the cluster degraded before grading.
  Mitigation: the test recreates the cluster state and verifies recovery as its last step.

## Evidence

Requirements: SCALE-03, REL-02, MON-09, SCALE-12, SCALE-15.
Spec: `docs/spec/requirements.md` (SCALE-03, SCALE-12, SCALE-15, REL-02, MON-09),
`docs/spec/assumptions.md` (Q-03, A-04).
