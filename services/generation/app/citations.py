"""Citation building (QRY-06).

Citations are derived only from chunks that were actually rendered into the
prompt. A citation id is therefore always a subset of the supplied chunk ids,
and a chunk dropped by the budget can never appear.
"""

from __future__ import annotations


class CitationError(Exception):
    code = "CITATION_BUILD_FAILED"


def build_citations(
    used_chunks: list[dict], supplied_chunks: list[dict] | None = None
) -> list[dict]:
    """Return one citation per used chunk, preserving prompt order.

    When supplied_chunks is given, every used chunk must be one of them. A
    violation is a programming error and raises CitationError rather than
    returning a citation that does not correspond to a retrieved chunk.
    """
    supplied_ids = (
        {str(chunk.get("chunk_id")) for chunk in supplied_chunks}
        if supplied_chunks is not None
        else None
    )
    seen: set[str] = set()
    citations: list[dict] = []
    for chunk in used_chunks:
        chunk_id = str(chunk.get("chunk_id") or "")
        if not chunk_id:
            raise CitationError("used chunk without chunk_id")
        if supplied_ids is not None and chunk_id not in supplied_ids:
            raise CitationError("citation not present in supplied chunks")
        if chunk_id in seen:
            continue
        seen.add(chunk_id)
        citations.append(
            {
                "chunk_id": chunk_id,
                "doc_id": str(chunk.get("doc_id") or ""),
                "title": str(chunk.get("title") or ""),
                "page": int(chunk.get("page") or 1),
                "section": chunk.get("section"),
                "score": float(chunk.get("score") or 0.0),
                "url": str(chunk.get("url") or ""),
            }
        )
    return citations


def citation_ids(citations: list[dict]) -> set[str]:
    return {str(citation.get("chunk_id")) for citation in citations}
