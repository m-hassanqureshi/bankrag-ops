# ADR-0015: Retrieval Sophistication and Non-Adoption of Web Fallback

- Status: Accepted (amended by ADR-0021 and ADR-0023)
- Date: 2026-12-10

## Context

`docs/spec/rag-best-practices.md` records a review of production RAG guidance covering advanced,
modular, graph, agentic, corrective and self-reflective retrieval. The project must answer questions
about banking policy documents, where a wrong answer is a compliance problem and every answer must
be traceable to an approved source (DATA-01, QRY-06). The free-tier LLM quota is shared per
organisation and per project (ADR-0005, LOAD-06), and the host is one small EC2 instance
(ADR-0011).

The assignment requires dense retrieval from Qdrant with citations and abstention (QRY-02, QRY-03,
QRY-06, QRY-07), and allows reranking only as bonus work (BON-02). It does not require multi-hop,
graph, agentic or corrective retrieval.

## Decision

1. Core retrieval is dense vector search with metadata filters, configurable top-k and a score
   threshold (QRY-03).
2. Hybrid dense plus sparse retrieval, reranking, MMR and neighbour chunk expansion are bonus arms
   (BON-02). Each must beat the dense baseline on the same frozen evaluation set before it is kept,
   and the comparison is reported with latency and cost.
3. Query rewriting and multi-query expansion are implemented behind a config flag, default off, and
   measured as an experiment arm (QRY-11). They are not on the request path by default because each
   extra LLM call consumes shared quota and adds latency under load.
4. Corrective RAG with external web search fallback is rejected. If the approved corpus lacks an
   answer, the system abstains (QRY-07). A web page is not an authority for a banking policy
   question, and citing it would be worse than refusing.
5. Self-RAG style generation-reflection loops are rejected. The output rail already performs a
   grounding check (GRD-02) with one extra call instead of an unbounded loop, and a loop would make
   the latency SLO and load test results unstable.
6. Graph RAG and agentic tool routing are rejected for this corpus and scope.
7. Contextual compression is rejected. A shorter passage can preserve the main statement while
   dropping an exception or a date, and no measurement in this scope can prove otherwise per case.

## Alternatives

| Alternative | Why not now |
|---|---|
| Full CRAG with web fallback | Authority and citation integrity; also unbounded external dependency in the demo |
| Self-RAG with reflection and query rewrite loops | Latency variance breaks load comparability; one rail call covers the grounding need |
| Hybrid plus reranker in core | Host CPU budget and scope; the measurement must exist first, which is BON-02 |
| Graph RAG | No entity graph available; extraction cost not defensible in a two-person scope |
| Contextual compression | Risk of dropping qualifiers that change the answer; no per-case verification in scope |

## Consequences

Benefits: deterministic request path, stable latency for load comparison, citations that always map
to an approved document, and a documented rationale for every advanced technique that was not built.

Trade-offs: context precision may be lower than a hybrid plus reranked system; multi-hop questions
may abstain more often; the report must state this as a measured limitation, not a surprise.

Risks: a reviewer may expect hybrid search. The mitigation is that BON-02 exists with a defined
acceptance test and the decision is recorded here.

## Evidence

- `docs/spec/rag-best-practices.md` section 1 and section 3.
- Requirements: QRY-03, QRY-07, QRY-10, QRY-11, BON-02.
- ADR-0009 (reranking off in core), ADR-0005 (quota and failover).
