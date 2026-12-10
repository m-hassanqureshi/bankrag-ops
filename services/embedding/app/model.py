"""Lazy embedding backend registry.

The default backend is fastembed with BAAI/bge-small-en-v1.5. The hash backend is a deterministic
stand-in used by CI and unit tests so they never download a model or touch the network.
"""

import hashlib
import math
import os
import threading
from dataclasses import dataclass

DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"
DEFAULT_DIM = 384
DEFAULT_BATCH_SIZE = 16
DEFAULT_THREADS = 2
BACKENDS = ("fastembed", "hash")

_EMBEDDER = None
_LOAD_ERROR = None
_LOCK = threading.Lock()


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from exc
    if value < 1:
        raise ValueError(f"{name} must be >= 1, got {value}")
    return value


@dataclass(frozen=True)
class Settings:
    backend: str
    model: str
    revision: str
    embedding_version: str
    dim: int
    batch_size: int
    threads: int


def get_settings() -> Settings:
    backend = os.environ.get("EMBEDDING_BACKEND", "fastembed").strip().lower() or "fastembed"
    if backend not in BACKENDS:
        raise ValueError(f"EMBEDDING_BACKEND must be one of {BACKENDS}, got {backend!r}")
    model = os.environ.get("EMBEDDING_MODEL", "").strip() or DEFAULT_MODEL
    revision = os.environ.get("EMBEDDING_REVISION", "").strip()
    if not revision:
        revision = "hash-v1" if backend == "hash" else "unpinned"
    version = os.environ.get("EMBEDDING_VERSION", "").strip()
    if not version:
        version = f"bge-small-en-v1.5@{revision}"
    return Settings(
        backend=backend,
        model=model,
        revision=revision,
        embedding_version=version,
        dim=_env_int("EMBEDDING_DIM", DEFAULT_DIM),
        batch_size=_env_int("EMBEDDING_BATCH_SIZE", DEFAULT_BATCH_SIZE),
        threads=_env_int("EMBEDDING_THREADS", DEFAULT_THREADS),
    )


def normalize(vector) -> list:
    values = [float(item) for item in vector]
    norm = math.sqrt(sum(item * item for item in values))
    if norm == 0.0:
        return values
    return [item / norm for item in values]


def _hash_vector(text: str, dim: int) -> list:
    payload = text.encode("utf-8")
    values = []
    counter = 0
    while len(values) < dim:
        digest = hashlib.sha256(payload + counter.to_bytes(4, "big")).digest()
        for offset in range(0, 32, 4):
            if len(values) >= dim:
                break
            chunk = digest[offset : offset + 4]
            values.append(int.from_bytes(chunk, "big") / 2147483648.0 - 1.0)
        counter += 1
    return normalize(values)


class HashEmbedder:
    """Deterministic, dependency-free embedder for tests and CI."""

    def __init__(self, dim: int = DEFAULT_DIM) -> None:
        self.dim = dim

    def embed(self, texts: list) -> list:
        return [_hash_vector(text, self.dim) for text in texts]


class FastEmbedEmbedder:
    """fastembed wrapper. Import and model load stay inside the constructor."""

    def __init__(self, model_name: str, threads: int) -> None:
        os.environ.setdefault("OMP_NUM_THREADS", str(threads))
        from fastembed import TextEmbedding  # deferred so import app.main stays cheap

        self._model = TextEmbedding(model_name=model_name, threads=threads)

    def embed(self, texts: list) -> list:
        return [normalize(item) for item in self._model.embed(texts)]


def build_embedder(settings: Settings):
    if settings.backend == "hash":
        return HashEmbedder(settings.dim)
    return FastEmbedEmbedder(settings.model, settings.threads)


def get_embedder(settings: Settings | None = None):
    """Return the singleton, constructing it on first call. Thread safe."""
    global _EMBEDDER, _LOAD_ERROR
    if _EMBEDDER is None:
        with _LOCK:
            if _EMBEDDER is None:
                active = settings or get_settings()
                try:
                    _EMBEDDER = build_embedder(active)
                    _LOAD_ERROR = None
                except Exception as exc:  # noqa: BLE001 - surface as 503, never crash health
                    _LOAD_ERROR = f"{type(exc).__name__}: {exc}"
                    raise
    return _EMBEDDER


def model_ready() -> bool:
    return _EMBEDDER is not None


def load_error() -> str | None:
    return _LOAD_ERROR


def reset() -> None:
    """Test hook: drop the singleton so the next call rebuilds from env."""
    global _EMBEDDER, _LOAD_ERROR
    with _LOCK:
        _EMBEDDER = None
        _LOAD_ERROR = None
