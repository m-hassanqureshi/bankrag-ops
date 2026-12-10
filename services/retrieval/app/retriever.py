"""Qdrant access layer for the retrieval service.

All Qdrant and embedding imports are deferred so importing the app never requires a live backend.
"""

import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx

DEFAULT_DIM = 384
DEFAULT_TOP_K = 5
_MODEL_CACHE_TTL_S = 60.0

_CLIENT = None
_CLIENT_URL = None
_LOCK = threading.Lock()
_MODEL_CACHE: dict | None = None
_MODEL_CACHE_AT = 0.0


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


def to_chunk(point) -> dict | None:
    payload = point.payload or {}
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
        "score": float(point.score),
    }
