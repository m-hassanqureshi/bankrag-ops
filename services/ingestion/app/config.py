"""Ingestion configuration resolved from environment variables.

Every value that changes measured behaviour is a setting, not a constant, so
experiments can sweep chunk size and overlap (ADR-0007). Defaults keep a
single-container demo working when nothing is exported.

Covers: ING-02, ING-09, ING-10, ARCH-08.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

try:  # the container image copies only app/, so common is optional there
    from common.settings import env_bool, env_float, env_int, env_str, is_secret_name
except ModuleNotFoundError:  # pragma: no cover - exercised in the image
    def env_str(name: str, default: str = "") -> str:
        raw = os.environ.get(name)
        return default if raw is None or raw.strip() == "" else raw.strip()

    def env_int(name: str, default: int) -> int:
        try:
            return int(env_str(name, str(default)))
        except ValueError:
            return default

    def env_float(name: str, default: float) -> float:
        try:
            return float(env_str(name, str(default)))
        except ValueError:
            return default

    def env_bool(name: str, default: bool) -> bool:
        value = env_str(name, "").lower()
        if value in {"1", "true", "yes", "on"}:
            return True
        if value in {"0", "false", "no", "off"}:
            return False
        return default

    def is_secret_name(name: str) -> bool:
        upper = name.upper()
        return any(
            marker in upper
            for marker in ("SECRET", "PASSWORD", "PASS", "TOKEN", "API_KEY", "SALT")
        )


SERVICE = "ingestion"
SERVICE_VERSION = "0.1.0"


@dataclass(frozen=True)
class Settings:
    """Resolved service settings."""

    service: str = SERVICE
    version: str = SERVICE_VERSION
    log_level: str = "INFO"

    qdrant_url: str = "http://qdrant:6333"
    qdrant_api_key: str = ""
    qdrant_collection: str = "chunks"
    qdrant_shard_number: int = 2

    rabbitmq_url: str = "amqp://rag:rag@rabbitmq:5672/"
    rabbitmq_queue: str = "ingest.documents"
    prefetch: int = 4
    retry_budget: int = 3
    inline_worker: bool = True

    embedding_url: str = "http://embedding:8082"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_version: str = "bge-small-en-v1.5@pending"
    embedding_dim: int = 384
    embedding_batch_size: int = 16
    embedding_timeout_s: float = 30.0

    parser_version: str = "ingest-parser-v1"
    chunk_size: int = 512
    chunk_overlap: float = 0.1
    min_chunk_size: int = 0
    chunker_version: str = "ingest-chunker-v1"
    config_id: str = "ingest-default-v1"
    classification: str = "public"
    redaction_version: str = "pii-patterns-v1"

    manifest_path: str = "data/manifest.csv"
    jobs_snapshot: str = "/tmp/jobs.json"
    job_list_limit: int = 50
    redaction_map_dir: str = ""

    @property
    def dead_letter_queue(self) -> str:
        return f"{self.rabbitmq_queue}.dlq"

    def as_dict(self) -> dict[str, object]:
        """Return settings with credentials redacted."""
        raw = {
            "service": self.service,
            "version": self.version,
            "log_level": self.log_level,
            "qdrant_url": self.qdrant_url,
            "qdrant_api_key": self.qdrant_api_key,
            "qdrant_collection": self.qdrant_collection,
            "qdrant_shard_number": self.qdrant_shard_number,
            "rabbitmq_url": self.rabbitmq_url,
            "rabbitmq_queue": self.rabbitmq_queue,
            "prefetch": self.prefetch,
            "retry_budget": self.retry_budget,
            "inline_worker": self.inline_worker,
            "embedding_url": self.embedding_url,
            "embedding_model": self.embedding_model,
            "embedding_version": self.embedding_version,
            "embedding_dim": self.embedding_dim,
            "embedding_batch_size": self.embedding_batch_size,
            "embedding_timeout_s": self.embedding_timeout_s,
            "parser_version": self.parser_version,
            "chunk_size": self.chunk_size,
            "chunk_overlap": self.chunk_overlap,
            "min_chunk_size": self.min_chunk_size,
            "chunker_version": self.chunker_version,
            "config_id": self.config_id,
            "classification": self.classification,
            "redaction_version": self.redaction_version,
            "manifest_path": self.manifest_path,
            "jobs_snapshot": self.jobs_snapshot,
            "job_list_limit": self.job_list_limit,
            "redaction_map_dir": self.redaction_map_dir,
        }
        return {
            key: ("***" if is_secret_name(key) and value else value)
            for key, value in raw.items()
        }

    def __repr__(self) -> str:
        return f"Settings({self.as_dict()!r})"

    __str__ = __repr__


def load_settings() -> Settings:
    """Build settings from the environment. Called once per process."""
    return Settings(
        log_level=env_str("LOG_LEVEL", "INFO"),
        qdrant_url=env_str("QDRANT_URL", "http://qdrant:6333"),
        qdrant_api_key=env_str("QDRANT_API_KEY", ""),
        qdrant_collection=env_str("QDRANT_COLLECTION", "chunks"),
        qdrant_shard_number=env_int("QDRANT_SHARD_NUMBER", 2),
        rabbitmq_url=env_str("RABBITMQ_URL", "amqp://rag:rag@rabbitmq:5672/"),
        rabbitmq_queue=env_str("RABBITMQ_QUEUE", "ingest.documents"),
        prefetch=env_int("INGESTION_PREFETCH", env_int("RABBITMQ_PREFETCH", 4)),
        retry_budget=env_int("INGESTION_RETRY_BUDGET", 3),
        inline_worker=env_bool("INGESTION_INLINE_WORKER", True),
        embedding_url=env_str(
            "INGESTION_EMBEDDING_URL",
            env_str("EMBEDDING_URL", "http://embedding:8082"),
        ),
        embedding_model=env_str("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5"),
        embedding_version=env_str("EMBEDDING_VERSION", "bge-small-en-v1.5@pending"),
        embedding_dim=env_int("EMBEDDING_DIM", 384),
        embedding_batch_size=env_int("EMBEDDING_BATCH_SIZE", 16),
        embedding_timeout_s=env_float("INGESTION_EMBEDDING_TIMEOUT_S", 30.0),
        parser_version=env_str("INGESTION_PARSER_VERSION", "ingest-parser-v1"),
        chunk_size=max(1, env_int("INGESTION_CHUNK_SIZE", 512)),
        chunk_overlap=env_float("INGESTION_CHUNK_OVERLAP", 0.1),
        min_chunk_size=env_int("INGESTION_MIN_CHUNK_SIZE", 0),
        chunker_version=env_str("INGESTION_CHUNKER_VERSION", "ingest-chunker-v1"),
        config_id=env_str("INGESTION_CONFIG_ID", "ingest-default-v1"),
        classification=env_str("INGESTION_CLASSIFICATION", "public"),
        redaction_version=env_str(
            "INGESTION_REDACTION_VERSION",
            env_str("PII_PATTERN_VERSION", "pii-patterns-v1"),
        ),
        manifest_path=env_str("INGESTION_MANIFEST_PATH", "data/manifest.csv"),
        jobs_snapshot=env_str("INGESTION_JOBS_SNAPSHOT", "/tmp/jobs.json"),
        job_list_limit=max(1, env_int("INGESTION_JOB_LIST_LIMIT", 50)),
        redaction_map_dir=env_str("INGESTION_REDACTION_MAP_DIR", ""),
    )


settings = load_settings()
