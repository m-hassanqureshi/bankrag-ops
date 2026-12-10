"""Test environment helpers: path bootstrap and dependency probes."""

from __future__ import annotations

import os
import socket
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
INGESTION_ROOT = REPO_ROOT / "services" / "ingestion"


def bootstrap_paths() -> None:
    """Make app.* and common.* importable from the repository checkout."""
    for entry in (str(INGESTION_ROOT), str(REPO_ROOT)):
        if entry not in sys.path:
            sys.path.insert(0, entry)


def claim_app_package() -> None:
    """Bind the `app` package name to the ingestion service.

    Every service uses the same `app` package name, so a test process that
    collected another service first would otherwise resolve `app.errors` to the
    wrong tree. Purging the name and putting the ingestion root first makes this
    module independent of collection order.
    """
    for name in [item for item in sys.modules if item == "app" or item.startswith("app.")]:
        del sys.modules[name]
    if str(INGESTION_ROOT) in sys.path:
        sys.path.remove(str(INGESTION_ROOT))
    sys.path.insert(0, str(INGESTION_ROOT))


def release_app_package() -> None:
    """Drop the `app` package binding so later modules can bind their own.

    Bound imports inside the calling test module keep working. Lazy imports
    re-execute the empty ingestion package and resolve from the path entry that
    claim_app_package left in place.
    """
    for name in [item for item in sys.modules if item == "app" or item.startswith("app.")]:
        del sys.modules[name]


def _reachable(host: str, port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def qdrant_url() -> str:
    return os.environ.get("QDRANT_URL", "http://127.0.0.1:6333")


def rabbitmq_url() -> str:
    return os.environ.get("RABBITMQ_URL", "amqp://rag:rag@localhost:5672/")


def qdrant_available() -> bool:
    url = qdrant_url()
    host = url.split("://", 1)[-1].split("/")[0]
    name, _, port = host.partition(":")
    return _reachable(name or "localhost", int(port or "6333"))


def rabbitmq_available() -> bool:
    from urllib.parse import urlparse

    parsed = urlparse(rabbitmq_url())
    return _reachable(parsed.hostname or "localhost", parsed.port or 5672)
