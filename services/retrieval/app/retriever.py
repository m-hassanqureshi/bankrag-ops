"""Qdrant access layer for the retrieval service.

All Qdrant and embedding imports are deferred so importing the app never requires a live backend.
"""

import json
import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx

try:
    from . import strategies
except ImportError:  # pragma: no cover - standalone import in tests
    import strategies

DEFAULT_DIM = 384
DEFAULT_TOP_K = 5
DEFAULT_STRATEGY = "hybrid"
DEFAULT_HYBRID_CANDIDATES = 30
_MODEL_CACHE_TTL_S = 60.0

_CLIENT = None
_CLIENT_URL = None
_LOCK = threading.Lock()
_MODEL_CACHE: dict | None = None
_MODEL_CACHE_AT = 0.0
_SCROLL_CACHE: dict[tuple[str, str], tuple[float, list[dict]]] = {}
_SCROLL_CACHE_LOCK = threading.Lock()


@dataclass(frozen=True)
class Config:
    qdrant_url: str
    qdrant_api_key: str
    default_collection: str
    default_top_k: int
    default_score_threshold: float | None
    embedding_url: str
    embedding_timeout_s: float
    timeout_s: float
    dim: int
    default_strategy: str
    rerank_enabled: bool
    reranker_backend: str
    reranker_model: str
    hybrid_candidates: int
    lexical_cache_ttl_s: float
    expand_context: bool
    expand_context_max_extra: int


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    return float(raw)


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    return int(raw)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    return raw.lower() in {"1", "true", "yes", "on"}


def get_config() -> Config:
    threshold_raw = os.environ.get("RETRIEVAL_SCORE_THRESHOLD", "").strip()
    threshold = float(threshold_raw) if threshold_raw else None
    return Config(
        qdrant_url=os.environ.get("QDRANT_URL", "http://localhost:6333").strip(),
        qdrant_api_key=os.environ.get("QDRANT_API_KEY", "").strip(),
        default_collection=os.environ.get("QDRANT_COLLECTION", "chunks").strip() or "chunks",
        default_top_k=_env_int("RETRIEVAL_TOP_K", DEFAULT_TOP_K),
        default_score_threshold=threshold,
        embedding_url=os.environ.get("EMBEDDING_URL", "http://localhost:8082").strip(),
        embedding_timeout_s=_env_float("EMBEDDING_TIMEOUT_S", 10.0),
        timeout_s=_env_float("QDRANT_TIMEOUT_S", 10.0),
        dim=_env_int("EMBEDDING_DIM", DEFAULT_DIM),
        default_strategy=os.environ.get("RETRIEVAL_STRATEGY", DEFAULT_STRATEGY).strip().lower()
        or DEFAULT_STRATEGY,
        rerank_enabled=_env_bool("RETRIEVAL_RERANK_ENABLED", True),
        reranker_backend=os.environ.get("RETRIEVAL_RERANKER_BACKEND", "lexical").strip().lower()
        or "lexical",
        reranker_model=os.environ.get("RETRIEVAL_RERANKER_MODEL", "BAAI/bge-reranker-base").strip()
        or "BAAI/bge-reranker-base",
        hybrid_candidates=_env_int("RETRIEVAL_HYBRID_CANDIDATES", DEFAULT_HYBRID_CANDIDATES),
        lexical_cache_ttl_s=_env_float("RETRIEVAL_LEXICAL_CACHE_TTL_S", 30.0),
        expand_context=_env_bool("RETRIEVAL_EXPAND_CONTEXT", False),
        expand_context_max_extra=_env_int("RETRIEVAL_EXPAND_CONTEXT_MAX_EXTRA", 2),
    )


class RetrievalError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class CollectionMissing(RetrievalError):
    pass


class QdrantUnreachable(RetrievalError):
    pass


class EmbeddingUnavailable(RetrievalError):
    pass


@dataclass
class SearchResult:
    points: list
    latency_ms: float
    collection: str


@dataclass
class StrategyResult:
    chunks: list[dict]
    latency_ms: float
    collection: str
    strategy: str
    candidates_scanned: int
    dense_candidates: int = 0
    lexical_candidates: int = 0
    reranked: bool = False
    expanded_chunks: int = 0


def get_client():
    global _CLIENT, _CLIENT_URL
    config = get_config()
    if _CLIENT is None or _CLIENT_URL != config.qdrant_url:
        with _LOCK:
            if _CLIENT is None or _CLIENT_URL != config.qdrant_url:
                from qdrant_client import QdrantClient

                _CLIENT = QdrantClient(
                    url=config.qdrant_url,
                    api_key=config.qdrant_api_key or None,
                    timeout=config.timeout_s,
                )
                _CLIENT_URL = config.qdrant_url
    return _CLIENT


def reset_client() -> None:
    global _CLIENT, _CLIENT_URL, _MODEL_CACHE, _MODEL_CACHE_AT
    with _LOCK:
        _CLIENT = None
        _CLIENT_URL = None
        _MODEL_CACHE = None
        _MODEL_CACHE_AT = 0.0
    with _SCROLL_CACHE_LOCK:
        _SCROLL_CACHE.clear()


def _is_not_found(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None)
    if status == 404:
        return True
    return "not found" in str(exc).lower() or "doesn't exist" in str(exc).lower()


def _parse_date(value: str) -> datetime:
    parsed = datetime.strptime(value, "%Y-%m-%d")
    return parsed.replace(tzinfo=timezone.utc)


def build_filter(filters: dict | None):
    """Map the API filter object onto a Qdrant Filter. None means no filter."""
    if not filters:
        return None
    from qdrant_client import models

    must = []
    if filters.get("bank"):
        must.append(models.FieldCondition(key="bank", match=models.MatchValue(value=filters["bank"])))
    if filters.get("doc_type"):
        must.append(
            models.FieldCondition(key="doc_type", match=models.MatchValue(value=filters["doc_type"]))
        )
    if filters.get("doc_id"):
        must.append(models.FieldCondition(key="doc_id", match=models.MatchValue(value=filters["doc_id"])))

    date_range = {}
    if filters.get("effective_date_from"):
        date_range["gte"] = _parse_date(filters["effective_date_from"])
    if filters.get("effective_date_to"):
        date_range["lte"] = _parse_date(filters["effective_date_to"])
    if date_range:
        must.append(models.FieldCondition(key="effective_date", range=models.DatetimeRange(**date_range)))

    return models.Filter(must=must) if must else None


def search(
    collection: str,
    vector: list,
    top_k: int,
    filters: dict | None = None,
    score_threshold: float | None = None,
) -> SearchResult:
    client = get_client()
    query_filter = build_filter(filters)
    started = time.perf_counter()
    try:
        if hasattr(client, "query_points"):
            response = client.query_points(
                collection_name=collection,
                query=vector,
                query_filter=query_filter,
                limit=top_k,
                with_payload=True,
                with_vectors=False,
                score_threshold=score_threshold,
            )
            points = list(response.points)
        else:
            points = list(
                client.search(
                    collection_name=collection,
                    query_vector=vector,
                    query_filter=query_filter,
                    limit=top_k,
                    with_payload=True,
                    with_vectors=False,
                    score_threshold=score_threshold,
                )
            )
    except Exception as exc:  # noqa: BLE001 - translated into typed errors at the API edge
        if _is_not_found(exc):
            raise CollectionMissing("COLLECTION_NOT_FOUND", f"Collection {collection!r} does not exist.") from exc
        raise QdrantUnreachable("QDRANT_UNAVAILABLE", "Qdrant did not answer the search request.") from exc
    latency_ms = (time.perf_counter() - started) * 1000.0
    return SearchResult(points=points, latency_ms=latency_ms, collection=collection)


def _extract_dim(vectors) -> int:
    size = getattr(vectors, "size", None)
    if size:
        return int(size)
    if isinstance(vectors, dict) and vectors:
        first = next(iter(vectors.values()))
        return int(getattr(first, "size", DEFAULT_DIM))
    return DEFAULT_DIM


def collection_info(name: str) -> dict:
    client = get_client()
    try:
        info = client.get_collection(name)
    except Exception as exc:  # noqa: BLE001
        if _is_not_found(exc):
            raise CollectionMissing("COLLECTION_NOT_FOUND", f"Collection {name!r} does not exist.") from exc
        raise QdrantUnreachable("QDRANT_UNAVAILABLE", "Qdrant did not answer the collection request.") from exc
    params = info.config.params
    status = getattr(info.status, "value", str(info.status)).lower()
    return {
        "name": name,
        "vector_count": int(info.points_count or 0),
        "dim": _extract_dim(params.vectors),
        "shard_number": int(getattr(params, "shard_number", 1) or 1),
        "replication_factor": int(getattr(params, "replication_factor", 1) or 1),
        "status": status,
    }


def probe() -> dict:
    config = get_config()
    headers = {"api-key": config.qdrant_api_key} if config.qdrant_api_key else None
    started = time.perf_counter()
    try:
        response = httpx.get(f"{config.qdrant_url.rstrip('/')}/collections", headers=headers, timeout=1.5)
        if response.status_code >= 500:
            raise RuntimeError("qdrant unhealthy")
    except Exception:  # noqa: BLE001 - health must never raise
        return {
            "status": "down",
            "latency_ms": None,
            "nodes_reachable": 0,
            "nodes_configured": 1,
        }
    return {
        "status": "ok",
        "latency_ms": round((time.perf_counter() - started) * 1000.0, 3),
        "nodes_reachable": 1,
        "nodes_configured": 1,
    }


def _current_model() -> dict:
    global _MODEL_CACHE, _MODEL_CACHE_AT
    now = time.time()
    if _MODEL_CACHE is not None and now - _MODEL_CACHE_AT < _MODEL_CACHE_TTL_S:
        return _MODEL_CACHE
    config = get_config()
    try:
        response = httpx.get(f"{config.embedding_url}/v1/models/current", timeout=config.embedding_timeout_s)
        response.raise_for_status()
        descriptor = response.json()
    except Exception as exc:  # noqa: BLE001
        raise EmbeddingUnavailable(
            "EMBEDDING_UNAVAILABLE", "Embedding service model metadata is unavailable."
        ) from exc
    if not isinstance(descriptor, dict) or not descriptor.get("model"):
        raise EmbeddingUnavailable("EMBEDDING_UNAVAILABLE", "Embedding service returned invalid model metadata.")
    _MODEL_CACHE = descriptor
    _MODEL_CACHE_AT = now
    return descriptor


def embed_text(text: str) -> list:
    config = get_config()
    descriptor = _current_model()
    payload = {
        "texts": [text],
        "model": descriptor["model"],
        "embedding_version": descriptor["embedding_version"],
    }
    try:
        response = httpx.post(
            f"{config.embedding_url}/v1/embeddings",
            json=payload,
            timeout=config.embedding_timeout_s,
        )
    except Exception as exc:  # noqa: BLE001
        raise EmbeddingUnavailable("EMBEDDING_UNAVAILABLE", "Embedding service is unavailable.") from exc
    if response.status_code != 200:
        raise EmbeddingUnavailable("EMBEDDING_UNAVAILABLE", "Embedding service rejected the query text.")
    try:
        vector = response.json()["vectors"][0]
    except Exception as exc:  # noqa: BLE001
        raise EmbeddingUnavailable("EMBEDDING_UNAVAILABLE", "Embedding service returned an invalid response.") from exc
    return [float(value) for value in vector]


def _payload_to_chunk(payload: dict, score: float) -> dict | None:
    chunk_id = payload.get("chunk_id")
    text = payload.get("text")
    if not chunk_id or not text:
        return None
    return {
        "chunk_id": chunk_id,
        "doc_id": payload.get("doc_id", ""),
        "bank": payload.get("bank", ""),
        "doc_type": payload.get("doc_type", "other"),
        "title": payload.get("title", ""),
        "url": payload.get("url", ""),
        "effective_date": payload.get("effective_date"),
        "page": int(payload.get("page", 1) or 1),
        "section": payload.get("section"),
        "chunk_index": int(payload.get("chunk_index", 0) or 0),
        "text": text,
        "score": float(score),
        "parent_chunk_id": payload.get("parent_chunk_id"),
        "prev_chunk_id": payload.get("prev_chunk_id"),
        "next_chunk_id": payload.get("next_chunk_id"),
    }


def to_chunk(point) -> dict | None:
    return _payload_to_chunk(point.payload or {}, float(point.score))


def fetch_chunks_by_ids(collection: str, chunk_ids: list[str]) -> dict[str, dict]:
    """Fetch chunk payloads by public chunk_id for context expansion."""
    ids = [chunk_id for chunk_id in dict.fromkeys(chunk_ids) if chunk_id]
    if not ids:
        return {}
    from qdrant_client import models as qmodels

    client = get_client()
    query_filter = qmodels.Filter(
        must=[
            qmodels.FieldCondition(
                key="chunk_id",
                match=qmodels.MatchAny(any=ids),
            )
        ]
    )
    found: dict[str, dict] = {}
    offset = None
    try:
        while True:
            points, offset = client.scroll(
                collection_name=collection,
                scroll_filter=query_filter,
                limit=256,
                offset=offset,
                with_payload=True,
                with_vectors=False,
            )
            for point in points:
                chunk = _payload_to_chunk(point.payload or {}, 0.0)
                if chunk is not None:
                    found[str(chunk["chunk_id"])] = chunk
            if offset is None:
                break
    except Exception as exc:  # noqa: BLE001
        if _is_not_found(exc):
            raise CollectionMissing("COLLECTION_NOT_FOUND", f"Collection {collection!r} does not exist.") from exc
        raise QdrantUnreachable("QDRANT_UNAVAILABLE", "Qdrant did not answer the context request.") from exc
    return found


def _expand_parents(
    collection: str,
    chunks: list[dict],
    enabled: bool,
    max_extra: int,
) -> tuple[list[dict], int]:
    if not enabled or max_extra <= 0:
        return chunks, 0
    existing = {str(chunk.get("chunk_id") or "") for chunk in chunks}
    parent_ids = [
        str(chunk.get("parent_chunk_id"))
        for chunk in chunks
        if chunk.get("parent_chunk_id")
        and str(chunk.get("parent_chunk_id")) not in existing
    ]
    if not parent_ids:
        return chunks, 0
    parents = fetch_chunks_by_ids(collection, parent_ids)
    expanded = strategies.merge_parent_chunks(chunks, parents, max_extra=max_extra)
    return expanded, len(expanded) - len(chunks)


def list_chunks(
    collection: str,
    filters: dict | None = None,
) -> tuple[list[dict], float]:
    """Read all payload chunks that match the filters for lexical scoring."""
    config = get_config()
    cache_key = (
        collection,
        json.dumps(filters or {}, sort_keys=True, default=str),
    )
    started = time.perf_counter()
    if config.lexical_cache_ttl_s > 0:
        now = time.monotonic()
        with _SCROLL_CACHE_LOCK:
            cached = _SCROLL_CACHE.get(cache_key)
            if cached is not None and now - cached[0] < config.lexical_cache_ttl_s:
                return [dict(chunk) for chunk in cached[1]], 0.0
    client = get_client()
    query_filter = build_filter(filters)
    chunks: list[dict] = []
    offset = None
    try:
        while True:
            points, offset = client.scroll(
                collection_name=collection,
                scroll_filter=query_filter,
                limit=256,
                offset=offset,
                with_payload=True,
                with_vectors=False,
            )
            for point in points:
                chunk = _payload_to_chunk(point.payload or {}, 0.0)
                if chunk is not None:
                    chunks.append(chunk)
            if offset is None:
                break
    except Exception as exc:  # noqa: BLE001 - translated into typed errors at the API edge
        if _is_not_found(exc):
            raise CollectionMissing("COLLECTION_NOT_FOUND", f"Collection {collection!r} does not exist.") from exc
        raise QdrantUnreachable("QDRANT_UNAVAILABLE", "Qdrant did not answer the scroll request.") from exc
    latency_ms = (time.perf_counter() - started) * 1000.0
    if config.lexical_cache_ttl_s > 0:
        with _SCROLL_CACHE_LOCK:
            _SCROLL_CACHE[cache_key] = (time.monotonic(), [dict(chunk) for chunk in chunks])
    return chunks, latency_ms


def _rerank_chunks(query: str, chunks: list[dict], top_k: int, config: Config) -> list[dict]:
    if config.reranker_backend == "cross_encoder":
        return strategies.CrossEncoderReranker(config.reranker_model).rerank(
            query, chunks, top_k
        )
    return strategies.rerank(query, chunks, top_k)


def run_search(
    *,
    collection: str,
    strategy: str,
    vector: list | None,
    query_text: str | None,
    top_k: int,
    filters: dict | None,
    score_threshold: float | None,
    rerank_enabled: bool,
    expand_context: bool = False,
) -> StrategyResult:
    """Execute the selected retrieval strategy behind one entry point."""
    config = get_config()
    if strategy == "lexical":
        corpus, latency_ms = list_chunks(collection, filters)
        lexical_pool = top_k * 2 if rerank_enabled else top_k
        lexical = strategies.search_bm25(corpus, query_text or "", lexical_pool)
        lexical_count = len(lexical)
        chunks = (
            _rerank_chunks(query_text or "", lexical, top_k, config)
            if rerank_enabled
            else lexical[:top_k]
        )
        chunks, expanded = _expand_parents(
            collection, chunks, expand_context, config.expand_context_max_extra
        )
        return StrategyResult(
            chunks=chunks,
            latency_ms=latency_ms,
            collection=collection,
            strategy="lexical",
            candidates_scanned=len(corpus),
            lexical_candidates=lexical_count,
            reranked=rerank_enabled,
            expanded_chunks=expanded,
        )
    if strategy == "hybrid":
        if vector is None or not query_text:
            raise ValueError("hybrid retrieval requires query_text and a query vector")
        candidate_k = max(top_k * 2, config.hybrid_candidates)
        dense_result = search(
            collection=collection,
            vector=vector,
            top_k=candidate_k,
            filters=filters,
            score_threshold=score_threshold,
        )
        dense_chunks = [
            chunk
            for point in dense_result.points
            if (chunk := to_chunk(point)) is not None
        ]
        corpus, lexical_latency_ms = list_chunks(collection, filters)
        lexical = strategies.search_bm25(corpus, query_text, candidate_k)
        fused = strategies.reciprocal_rank_fusion([dense_chunks, lexical], candidate_k)
        chunks = (
            _rerank_chunks(query_text, fused, top_k, config)
            if rerank_enabled
            else fused[:top_k]
        )
        chunks, expanded = _expand_parents(
            collection, chunks, expand_context, config.expand_context_max_extra
        )
        return StrategyResult(
            chunks=chunks,
            latency_ms=dense_result.latency_ms + lexical_latency_ms,
            collection=collection,
            strategy="hybrid",
            candidates_scanned=len(corpus) + len(dense_chunks),
            dense_candidates=len(dense_chunks),
            lexical_candidates=len(lexical),
            reranked=rerank_enabled,
            expanded_chunks=expanded,
        )
    if vector is None:
        raise ValueError("dense retrieval requires a query vector")
    dense_result = search(
        collection=collection,
        vector=vector,
        top_k=top_k,
        filters=filters,
        score_threshold=score_threshold,
    )
    chunks = [
        chunk
        for point in dense_result.points
        if (chunk := to_chunk(point)) is not None
    ]
    chunks, expanded = _expand_parents(
        collection, chunks, expand_context, config.expand_context_max_extra
    )
    return StrategyResult(
        chunks=chunks,
        latency_ms=dense_result.latency_ms,
        collection=collection,
        strategy="dense",
        candidates_scanned=len(dense_result.points),
        dense_candidates=len(dense_result.points),
        expanded_chunks=expanded,
    )
