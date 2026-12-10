"""Qdrant index writes: collection bootstrap, idempotent upsert, deletion.

Point ids are UUIDv5 values derived from the deterministic chunk_id because
Qdrant accepts only unsigned integers or UUID strings as point ids; chunk_id is
stored in the payload and remains the public identifier (ING-04, ING-06).

Covers: ING-04, ING-06, ING-13, QRY-03.
"""

from __future__ import annotations

import uuid
from typing import Any, Iterable

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from app.chunker import Chunk
from app.errors import IndexingError

_POINT_NAMESPACE = uuid.UUID("6f1d4c2a-3b6e-4b7f-9a1c-2d8e5f0a7c41")


def point_id_for(chunk_id: str) -> str:
    """Stable UUID point id for a chunk id."""
    return str(uuid.uuid5(_POINT_NAMESPACE, chunk_id))


class QdrantIndexer:
    """Thin synchronous wrapper around qdrant-client over HTTP."""

    def __init__(
        self,
        url: str,
        collection: str,
        dim: int = 384,
        shard_number: int = 2,
        api_key: str = "",
    ) -> None:
        self.url = url
        self.collection = collection
        self.dim = dim
        self.shard_number = max(1, shard_number)
        self.client = QdrantClient(
            url=url,
            api_key=api_key or None,
            prefer_grpc=False,
            timeout=60,
            check_compatibility=False,
        )
        self._ensured = False

    def _exists(self) -> bool:
        try:
            return bool(self.client.collection_exists(self.collection))
        except Exception:
            collections = self.client.get_collections().collections
            return any(item.name == self.collection for item in collections)

    def ensure_collection(self, dim: int | None = None) -> None:
        """Create the collection and payload indexes when missing."""
        if self._ensured and (dim is None or int(dim) == self.dim):
            return
        if dim:
            self.dim = int(dim)
        if not self._exists():
            self.client.create_collection(
                collection_name=self.collection,
                vectors_config=qmodels.VectorParams(
                    size=self.dim,
                    distance=qmodels.Distance.COSINE,
                ),
                shard_number=self.shard_number,
            )
        indexes = {
            "doc_id": qmodels.PayloadSchemaType.KEYWORD,
            "bank": qmodels.PayloadSchemaType.KEYWORD,
            "doc_type": qmodels.PayloadSchemaType.KEYWORD,
            "classification": qmodels.PayloadSchemaType.KEYWORD,
            "content_hash": qmodels.PayloadSchemaType.KEYWORD,
            "effective_date": qmodels.PayloadSchemaType.DATETIME,
            "page": qmodels.PayloadSchemaType.INTEGER,
        }
        for field_name, schema in indexes.items():
            try:
                self.client.create_payload_index(
                    collection_name=self.collection,
                    field_name=field_name,
                    field_schema=schema,
                    wait=False,
                )
            except Exception:
                continue
        self._ensured = True

    def existing_content_hashes(self, doc_id: str) -> dict[str, str]:
        """Map point id to stored content_hash for a document."""
        existing: dict[str, str] = {}
        offset = None
        while True:
            try:
                points, offset = self.client.scroll(
                    collection_name=self.collection,
                    scroll_filter=qmodels.Filter(
                        must=[
                            qmodels.FieldCondition(
                                key="doc_id",
                                match=qmodels.MatchValue(value=doc_id),
                            )
                        ]
                    ),
                    limit=256,
                    offset=offset,
                    with_payload=["chunk_id", "content_hash"],
                    with_vectors=False,
                )
            except Exception as exc:
                raise IndexingError(f"scroll failed: {type(exc).__name__}") from exc
            for point in points:
                payload = point.payload or {}
                chunk_id = str(payload.get("chunk_id") or point.id)
                existing[chunk_id] = str(payload.get("content_hash") or "")
            if offset is None:
                break
        return existing

    def upsert(
        self,
        chunks: list[Chunk],
        vectors: list[list[float]],
        *,
        embedding_version: str,
        parser_version: str,
        config_id: str,
        ingested_at: str,
    ) -> int:
        """Upsert points keyed on chunk_id. Returns the number written."""
        if len(chunks) != len(vectors):
            raise IndexingError("chunk and vector counts differ")
        if not chunks:
            return 0
        self.ensure_collection(dim=len(vectors[0]))
        points = [
            qmodels.PointStruct(
                id=point_id_for(chunk.chunk_id),
                vector=vector,
                payload=chunk.as_payload(
                    embedding_version=embedding_version,
                    parser_version=parser_version,
                    config_id=config_id,
                    ingested_at=ingested_at,
                ),
            )
            for chunk, vector in zip(chunks, vectors)
        ]
        try:
            self.client.upsert(
                collection_name=self.collection,
                points=points,
                wait=True,
            )
        except Exception as exc:
            raise IndexingError(f"upsert failed: {type(exc).__name__}") from exc
        return len(points)

    def delete_document(self, doc_id: str) -> None:
        """Delete every point whose payload doc_id matches."""
        try:
            self.client.delete(
                collection_name=self.collection,
                points_selector=qmodels.FilterSelector(
                    filter=qmodels.Filter(
                        must=[
                            qmodels.FieldCondition(
                                key="doc_id",
                                match=qmodels.MatchValue(value=doc_id),
                            )
                        ]
                    )
                ),
                wait=True,
            )
        except Exception as exc:
            raise IndexingError(f"delete failed: {type(exc).__name__}") from exc

    def delete_stale_chunks(self, doc_id: str, keep_chunk_ids: Iterable[str]) -> None:
        """Remove points of a document that are not in the new chunk set."""
        keep = list(keep_chunk_ids)
        must_not: list[Any] = []
        if keep:
            must_not.append(
                qmodels.FieldCondition(
                    key="chunk_id",
                    match=qmodels.MatchAny(any=keep),
                )
            )
        try:
            self.client.delete(
                collection_name=self.collection,
                points_selector=qmodels.FilterSelector(
                    filter=qmodels.Filter(
                        must=[
                            qmodels.FieldCondition(
                                key="doc_id",
                                match=qmodels.MatchValue(value=doc_id),
                            )
                        ],
                        must_not=must_not,
                    )
                ),
                wait=True,
            )
        except Exception as exc:
            raise IndexingError(f"stale delete failed: {type(exc).__name__}") from exc

    def count(self, doc_id: str | None = None) -> int:
        """Count points, optionally restricted to one document."""
        scroll_filter = None
        if doc_id:
            scroll_filter = qmodels.Filter(
                must=[
                    qmodels.FieldCondition(
                        key="doc_id",
                        match=qmodels.MatchValue(value=doc_id),
                    )
                ]
            )
        try:
            result = self.client.count(
                collection_name=self.collection,
                count_filter=scroll_filter,
                exact=True,
            )
            return int(result.count)
        except Exception as exc:
            raise IndexingError(f"count failed: {type(exc).__name__}") from exc

    def close(self) -> None:
        try:
            self.client.close()
        except Exception:
            pass
