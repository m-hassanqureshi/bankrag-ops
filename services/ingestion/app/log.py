"""Ingestion logging wrapper.

Uses common.logging when the repository root is importable and a compact JSON
formatter otherwise, because the container image copies only app/.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any

try:
    from common.logging import configure_logging as _configure, log_event as _log_event
except ModuleNotFoundError:  # pragma: no cover - exercised in the image
    _configure = None
    _log_event = None

_LEVELS = {"warning": "warn", "warn": "warn", "critical": "error"}


class _FallbackFormatter(logging.Formatter):
    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": _LEVELS.get(record.levelname.lower(), record.levelname.lower()),
            "service": self.service,
            "request_id": getattr(record, "request_id", "") or "-",
            "message": record.getMessage(),
            "duration_ms": getattr(record, "duration_ms", None),
            "retrieved_doc_ids": getattr(record, "retrieved_doc_ids", []),
        }
        for extra in ("job_id", "stage", "error"):
            value = getattr(record, extra, None)
            if value is not None:
                payload[extra] = value
        return json.dumps(payload, ensure_ascii=True, separators=(",", ":"))


def configure_logging(service: str, level: str = "INFO") -> logging.Logger:
    """Return the service logger with one JSON line handler."""
    if _configure is not None:
        return _configure(service, level)
    logger = logging.getLogger(service)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False
    if not any(getattr(handler, "_rag_json", False) for handler in logger.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(_FallbackFormatter(service))
        handler._rag_json = True  # type: ignore[attr-defined]
        logger.handlers = [handler]
    return logger


def log_event(
    logger: logging.Logger,
    level: str,
    message: str,
    request_id: str = "",
    duration_ms: float | None = None,
    **fields: Any,
) -> None:
    """Emit one structured event."""
    if _log_event is not None:
        _log_event(logger, level, message, request_id, duration_ms, **fields)
        return
    extra: dict[str, Any] = {"request_id": request_id, "duration_ms": duration_ms}
    for key in ("job_id", "stage", "error", "retrieved_doc_ids"):
        if key in fields:
            extra[key] = fields[key]
    logger.log(getattr(logging, level.upper(), logging.INFO), message, extra=extra)
