# Qdrant

Default profile uses one node from the image with a named volume. This file also documents the
three-node cluster used for SCALE-03, SCALE-12 and the REL-02 fault test (ADR-0003).

## Cluster file

`infra/qdrant/docker-compose.cluster.yml` is standalone. It has its own project name
(`bankrag-qdrant-cluster`) and its own bridge network (`bankrag-qdrant-cluster-net`), so it can
run beside the demo stack. It does not modify or stop any service in `docker-compose.yml`.

| Node | Container | P2P (internal) | HTTP (internal) | Host port |
|---|---|---|---|---|
| qdrant-1 | qdrant-cluster-1 | 6335 | 6333 | 6363 |
| qdrant-2 | qdrant-cluster-2 | 6335 | 6333 | 6343 |
| qdrant-3 | qdrant-cluster-3 | 6335 | 6333 | 6353 |

Node 1 maps to 6363 instead of 6333 because the demo stack already publishes 6333 on this host.
Each node has its own `-data` and `-snapshots` named volume.

Cluster flags per node:

    QDRANT__CLUSTER__ENABLED=true
    QDRANT__CLUSTER__P2P__PORT=6335

Node 1 is the seed: `./qdrant --uri http://qdrant-1:6335`.
Nodes 2 and 3 join with `./qdrant --bootstrap http://qdrant-1:6335 --uri http://qdrant-N:6335`.

## Start

Start node 1 first and wait until it reports itself leader, then start the joiners. Starting all
three at once caused a Raft election loop on this host (see FT-02 setup attempt 1).

    docker compose -f infra/qdrant/docker-compose.cluster.yml up -d qdrant-1
    curl -s localhost:6363/cluster
    # wait for "role":"Leader" and "leader":<peer_id of node 1>
    docker compose -f infra/qdrant/docker-compose.cluster.yml up -d

Healthcheck is `bash -c 'cat < /dev/null > /dev/tcp/127.0.0.1/6333'` per node. All three should
report `(healthy)`:

    docker ps --filter "name=qdrant-cluster" --format "{{.Names}} {{.Status}}"

## Verify cluster formation

    curl -s localhost:6363/cluster

Peer count is the number of keys in `result.peers`; it must be 3:

    {"result":{"status":"enabled","peer_id":708251464541679,"peers":{"570156639272674":{"uri":"http://qdrant-3:6335/"},"5161633705226487":{"uri":"http://qdrant-2:6335/"},"708251464541679":{"uri":"http://qdrant-1:6335/"}},"raft_info":{"term":1,"commit":9,"pending_operations":0,"leader":708251464541679,"role":"Leader","is_voter":true},...},"status":"ok"}

A healthy HTTP port is not proof of a formed cluster. Check `result.peers` and
`result.raft_info.leader` (0 means no leader).

## Create a replicated collection

    curl -s -X PUT localhost:6363/collections/cluster_probe \
      -H "Content-Type: application/json" \
      -d '{"vectors":{"size":384,"distance":"Cosine"},"shard_number":2,"replication_factor":2}'

Creation can take longer than a 10 s client timeout while shards initialise; the request still
commits. Poll until `status` is `green`:

    curl -s localhost:6363/collections/cluster_probe
    curl -s localhost:6363/collections/cluster_probe/cluster

`shard_number` and `replication_factor` must be set explicitly; the defaults do not match the
profile.

## Stop and remove

    docker compose -f infra/qdrant/docker-compose.cluster.yml down -v

Use `-v` to drop the six cluster volumes, otherwise a stale raft state can prevent the cluster
from forming on the next run. Never run `docker compose down` without `-f` from the repository
root while the demo stack is up.

## Known limitations

- Three nodes run on one host. This demonstrates container and node failure, not host or
  availability-zone failure. It is not high availability.
- Raft terms advance during collection creation and shard recovery on this host (FT-02 recorded
  term 14 -> 31 -> 57). Use peer list and shard state, not the term number, as a health signal.
- With one node down, reads and writes continue, but creating a new `replication_factor=2`
  collection blocks and the client times out. See `tests/fault_tolerance/results/FT-02.md`.
- The cluster is not wired into `docker-compose.yml` profiles (`dev`, `cluster`, `live` in
  SCALE-12) yet. This file is the working cluster demonstration; profile wiring is separate work.
- Falling back to two nodes is only allowed after ADR-0003 is amended in the same change.
  No such fallback was needed here: three nodes formed on the second attempt.

## Evidence

- `tests/fault_tolerance/results/FT-02.md` (node failure run, raw responses, timestamps)
- `docs/adr/ADR-0003-qdrant-topology.md`
