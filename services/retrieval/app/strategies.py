"""Pure retrieval strategies used by the retrieval service.

Dense retrieval stays in Qdrant. Lexical BM25 runs over payload text from the
collection. Reciprocal rank fusion combines ranked lists without score scaling.
The lexical reranker is a small deterministic feature model used when a
cross-encoder backend is not configured.
"""

from __future__ import annotations

import math
import re
from collections import Counter

TOKEN = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")
STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has",
    "have", "in", "is", "it", "of", "on", "or", "that", "the", "this", "to",
    "was", "were", "what", "when", "where", "which", "who", "with",
}


def tokenize(text: str) -> list[str]:
    """Lowercase tokens, keeping bank codes, product codes and numbers."""
    tokens = []
    for token in TOKEN.findall(str(text).lower()):
        if token in STOP_WORDS:
            continue
        if any(char.isdigit() for char in token):
            tokens.append(token)
        elif len(token) >= 2:
            tokens.append(token)
    return tokens


def _document_text(chunk: dict) -> str:
    return " ".join(
        str(chunk.get(field) or "")
        for field in ("title", "section", "text")
    )


def search_bm25(
    chunks: list[dict],
    query: str,
    top_k: int,
    *,
    k1: float = 1.5,
    b: float = 0.75,
) -> list[dict]:
    """Rank chunks with Okapi BM25 over title, section and text."""
    query_terms = tokenize(query)
    if not query_terms or top_k <= 0 or not chunks:
        return []
    docs = [tokenize(_document_text(chunk)) for chunk in chunks]
    count = len(docs)
    average_length = sum(len(doc) for doc in docs) / count or 1.0
    document_frequency: Counter[str] = Counter()
    for doc in docs:
        document_frequency.update(set(doc))
    idf = {
        term: math.log(1.0 + (count - document_frequency.get(term, 0) + 0.5) / (document_frequency.get(term, 0) + 0.5))
        for term in set(query_terms)
    }
    ranked: list[dict] = []
    for chunk, doc in zip(chunks, docs, strict=True):
        if not doc:
            continue
        frequencies = Counter(doc)
        doc_length = len(doc)
        score = 0.0
        for term in query_terms:
            frequency = frequencies.get(term, 0)
            if not frequency:
                continue
            denominator = frequency + k1 * (1.0 - b + b * doc_length / average_length)
            score += idf[term] * frequency * (k1 + 1.0) / denominator
        if score <= 0.0:
            continue
        copy = dict(chunk)
        copy["score"] = round(score, 8)
        ranked.append(copy)
    ranked.sort(key=lambda item: (-float(item.get("score") or 0.0), str(item.get("chunk_id") or "")))
    return ranked[:top_k]


def reciprocal_rank_fusion(
    ranked_lists: list[list[dict]],
    top_k: int,
    *,
    k: int = 60,
) -> list[dict]:
    """Fuse ranked lists by reciprocal rank. Copies chunks and sets fused score."""
    if top_k <= 0:
        return []
    scores: dict[str, float] = {}
    originals: dict[str, dict] = {}
    for ranked in ranked_lists:
        for rank, chunk in enumerate(ranked, start=1):
            chunk_id = str(chunk.get("chunk_id") or "")
            if not chunk_id:
                continue
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
            originals.setdefault(chunk_id, chunk)
    merged: list[dict] = []
    for chunk_id, score in scores.items():
        copy = dict(originals[chunk_id])
        copy["score"] = round(score, 8)
        merged.append(copy)
    merged.sort(key=lambda item: (-float(item.get("score") or 0.0), str(item.get("chunk_id") or "")))
    return merged[:top_k]


def rerank(query: str, chunks: list[dict], top_k: int) -> list[dict]:
    """Lexical feature reranker: term coverage, number overlap and base score."""
    if top_k <= 0 or not chunks:
        return []
    query_terms = set(tokenize(query))
    query_numbers = {term for term in query_terms if any(char.isdigit() for char in term)}
    max_base = max((abs(float(chunk.get("score") or 0.0)) for chunk in chunks), default=0.0)
    rescored: list[dict] = []
    for chunk in chunks:
        terms = set(tokenize(_document_text(chunk)))
        coverage = len(query_terms & terms) / len(query_terms) if query_terms else 0.0
        numeric = (
            len(query_numbers & terms) / len(query_numbers)
            if query_numbers
            else 0.0
        )
        base = abs(float(chunk.get("score") or 0.0))
        base_normalized = base / max_base if max_base > 0.0 else 0.0
        copy = dict(chunk)
        copy["score"] = round(
            0.55 * coverage + 0.30 * numeric + 0.15 * base_normalized,
            8,
        )
        rescored.append(copy)
    rescored.sort(key=lambda item: (-float(item.get("score") or 0.0), str(item.get("chunk_id") or "")))
    return rescored[:top_k]


def merge_parent_chunks(
    chunks: list[dict],
    parents_by_id: dict[str, dict],
    *,
    max_extra: int = 2,
) -> list[dict]:
    """Append missing parent chunks after the selected children, bounded."""
    if max_extra <= 0 or not chunks:
        return list(chunks)
    merged = list(chunks)
    seen = {str(chunk.get("chunk_id") or "") for chunk in chunks}
    extras: list[dict] = []
    for chunk in chunks:
        if len(extras) >= max_extra:
            break
        parent_id = str(chunk.get("parent_chunk_id") or "")
        if not parent_id or parent_id in seen or parent_id not in parents_by_id:
            continue
        parent = dict(parents_by_id[parent_id])
        score = float(chunk.get("score") or 0.0)
        parent["score"] = round(score * 0.9 if score >= 0.0 else score, 8)
        extras.append(parent)
        seen.add(parent_id)
    return merged + extras


class CrossEncoderReranker:
    """Optional cross-encoder backend with a lexical fallback.

    The model is imported lazily so deployments that keep the default lexical
    reranker never load the extra package or weights.
    """

    def __init__(self, model_name: str, scorer=None) -> None:
        self.model_name = model_name
        self._external_scorer = scorer
        self._model = None

    def _scorer(self):
        if self._external_scorer is not None:
            return self._external_scorer
        if self._model is None:
            try:
                from fastembed.rerank.cross_encoder import TextCrossEncoder
            except Exception:
                return None
            try:
                self._model = TextCrossEncoder(model_name=self.model_name)
            except Exception:
                return None
        return self._model

    def rerank(self, query: str, chunks: list[dict], top_k: int) -> list[dict]:
        if top_k <= 0 or not chunks:
            return []
        scorer = self._scorer()
        if scorer is None:
            return rerank(query, chunks, top_k)
        documents = [_document_text(chunk) for chunk in chunks]
        try:
            try:
                scores = list(scorer.rerank(query, documents))
            except TypeError:
                scores = list(scorer.rerank(documents, query))
        except Exception:
            return rerank(query, chunks, top_k)
        if len(scores) != len(chunks):
            return rerank(query, chunks, top_k)
        rescored: list[dict] = []
        for chunk, score in zip(chunks, scores, strict=True):
            copy = dict(chunk)
            copy["score"] = round(float(score), 8)
            rescored.append(copy)
        rescored.sort(
            key=lambda item: (
                -float(item.get("score") or 0.0),
                str(item.get("chunk_id") or ""),
            )
        )
        return rescored[:top_k]
