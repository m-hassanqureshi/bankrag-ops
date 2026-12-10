"""HTTP client for the embedding service.

Ingestion never loads a local model (ING-03). The client speaks the embedding
contract and tolerates the two response shapes the service may return.

Covers: ING-03, ARCH-02.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.errors import EmbeddingError


class EmbeddingClient:
    """Batch embedding calls with a bounded retry."""

    def __init__(
        self,
        base_url: str,
        model: str,
        embedding_version: str,
        batch_size: int = 16,
        timeout_s: float = 30.0,
        max_attempts: int = 2,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.embedding_version = embedding_version
        self.batch_size = max(1, batch_size)
        self.timeout_s = timeout_s
        self.max_attempts = max(1, max_attempts)

    def _parse(self, payload: dict[str, Any], expected: int) -> list[list[float]]:
        raw = payload.get("vectors")
        if raw is None:
            raw = payload.get("embeddings")
        if not isinstance(raw, list) or len(raw) != expected:
            raise EmbeddingError("embedding response has the wrong vector count")
        vectors: list[list[float]] = []
        for item in raw:
            if isinstance(item, dict):
                item = item.get("embedding")
            if not isinstance(item, list) or not item:
                raise EmbeddingError("embedding response contains a malformed vector")
            vectors.append([float(value) for value in item])
        return vectors

    def embed(self, texts: list[str]) -> tuple[list[list[float]], str]:
        """Return one vector per text plus the effective embedding version."""
        if not texts:
            return [], self.embedding_version
        vectors: list[list[float]] = []
        version = self.embedding_version
        with httpx.Client(timeout=self.timeout_s) as client:
            for start in range(0, len(texts), self.batch_size):
                batch = texts[start : start + self.batch_size]
                payload = {
                    "texts": batch,
                    "model": self.model,
                    "embedding_version": self.embedding_version,
                }
                last_error: Exception | None = None
                for attempt in range(self.max_attempts):
                    try:
                        response = client.post(f"{self.base_url}/v1/embeddings", json=payload)
                        response.raise_for_status()
                        body = response.json()
                        batch_vectors = self._parse(body, len(batch))
                        version = str(body.get("embedding_version") or version)
                        vectors.extend(batch_vectors)
                        last_error = None
                        break
                    except (httpx.HTTPError, ValueError, EmbeddingError) as exc:
                        last_error = exc
                        if attempt + 1 < self.max_attempts:
                            time.sleep(0.2)
                if last_error is not None:
                    raise EmbeddingError(
                        f"embedding call failed: {type(last_error).__name__}"
                    ) from last_error
        return vectors, version
