# Assumptions and Open Questions

Rule: an assumption is written here and work continues; an open question is a blocker and work
stops. Nothing else in the spec set may depend on an unwritten assumption.

## Open questions (blockers)

### Q-01 — Domain: insurance (assignment) or banking (brief)

`docs/spec/assignment.pdf` §4 specifies an **Insurance** Policy Question-Answering System over
UBL Insurers policy wordings ("All groups should use the same instructor-approved dataset
snapshot"). The project brief says banking/fintech (SBP circulars, bank T&Cs, schedules of
charges, wallet terms). These are different corpora and different evaluation questions.

Until answered, `requirements.md` is written domain-neutral ("approved policy documents"), and the
`bank` / `doc_type` payload fields stay generic. Blocks: DATA-01..05, DATA-03 quotas, EXP-01,
and every evaluation number.

Options: (a) insurance corpus per the assignment — safest for grading; (b) banking corpus with an
explicit note that the instructor approved a substitute snapshot; (c) insurance corpus with a
banking corpus as a second experiment arm.

### Q-02 — Instructor-approved dataset snapshot

Does a pinned snapshot already exist (shared link, hash, exact file list), or do we download the
candidate PDFs ourselves and freeze them as our own snapshot? Blocks DATA-01 and DATA-05, and
partly EXP-02 (collection rebuild).

### Q-03 — Qdrant sharding and replication inside Docker Compose

Assignment §5/§5.1 requires sharding and replication to be *demonstrated*. Qdrant replication
requires multiple nodes with cluster peer discovery; `docker compose` can do this on one host but
needs explicit node IDs, peer addresses and a shared volume layout. Options:
(a) single node, `shard_number=2`, `replication_factor=1` — sharding shown, replication not;
(b) 2–3 node Qdrant cluster in Compose on one host — replication shown, more moving parts;
(c) single-node default plus a documented Kubernetes or multi-host note.

Recommendation: (b) as the primary demonstration, with a single-node profile kept for dev.
Blocks SCALE-03, REL-02 and the Qdrant dashboard panels.

### Q-04 — LLM provider, keys, and budget

Which provider (Groq / Gemini / OpenAI), which model tier, what monthly budget, and who holds the
key? This decides rate limits (LOAD-06), cost table (MON-10), retry policy (QRY-05), and whether
real-LLM load runs are affordable at all. Blocks LOAD-05 split, LOAD-06, MON-10, EXP-01 (LLM arm).

### Q-05 — Hardware ceiling

Available RAM/CPU/GPU on the machine that runs the demo. Affects the embedding model choice
(bge-small 384d vs e5-large 1024d, CPU vs GPU), whether 100 concurrent users x 4 replicas is
physically runnable, and Qdrant memory sizing. Blocks ADR-embedding-model, LOAD-02 feasibility,
and the capacity section of the report.

## Assumptions

| ID | Assumption | Impact if wrong |
|---|---|---|
| A-01 | Docker Engine with Compose v2 is available on the demo host, and the host has internet access for LLM API calls during the demo | Deployment command in ARCH-07 fails |
| A-02 | Embeddings run CPU-only via a small open-source model (≈384–768 dims) unless Q-05 says otherwise | Re-indexing cost and load-test results change |
| A-03 | Groq or Gemini free/low tier is acceptable for the LLM, with a mock endpoint used for load testing | LOAD-05 reporting split changes |
| A-04 | Qdrant, Prometheus, Grafana, Loki and Promtail run as single containers on one host, with replicas only for stateless app services | Scaling story weakens |
| A-05 | The corpus is PDFs primarily; DOCX/HTML support is out of scope for core milestones | ING-01 parser scope grows |
| A-06 | Evaluation reference answers are written by the two team members, not taken from the corpus verbatim | EVAL-04 verification procedure changes |
| A-07 | Two-person team, ~half a day per task, no GPU budget for a fine-tuned embedding model | Milestone dates in `docs/plan/milestones.md` |
| A-08 | Live URLs for Grafana/Loki during grading are provided by either a public demo host or a tunnel, since local Compose is not publicly reachable | SUB-03 evidence depends on the tunnel |
| A-09 | Ragas is used as the evaluation framework; LLM-as-judge calls are budgeted separately from user-traffic calls | EVAL cost and rate-limit accounting change |
| A-10 | "Bonus" work (BON-xx) is not scheduled into M0–M6 and is only attempted after M6 | Scope creep |
| A-11 | Secrets are supplied through `.env` on the demo host; no secret manager is in scope | ARCH-06 evidence stays a file-level check |
| A-12 | Money/latency/"TBD by measurement" markers stay unresolved until the load and eval runs exist; no illustrative numbers from the assignment (§7.2 explicitly labels its table illustrative) are reused as results | Report credibility |

## Layout deviations from the brief's "Starting layout"

| Deviation | Reason | ADR |
|---|---|---|
| `docs/adr/` holds ADR-0001 (branching), moved from `docs/architecture/decisions/` | The brief's layout puts decisions in `docs/adr/` | none needed, relocation only |
| `docs/spec/architecture.md` replaces the earlier `docs/architecture/overview.md` placeholder | Single spec home, no duplicate sources of truth | none needed, placeholder removed |
| `docs/evidence/` added for captured run output (Loki samples, latency CSVs) | Evidence paths in `requirements.md` need a stable home | to be covered in the architecture ADR set |
