"""Deterministic identifier helpers.

Qdrant point ids must be UUIDs or unsigned integers, so a chunk_id is mapped
through a fixed UUIDv5 namespace. The mapping has no dependencies, which keeps
it testable without a vector store client.

Covers: ING-04, ING-06.
"""

from __future__ import annotations

import uuid

_POINT_NAMESPACE = uuid.UUID("6f1d4c2a-3b6e-4b7f-9a1c-2d8e5f0a7c41")


def point_id_for(chunk_id: str) -> str:
    """Stable UUID point id for a chunk id."""
    return str(uuid.uuid5(_POINT_NAMESPACE, chunk_id))
