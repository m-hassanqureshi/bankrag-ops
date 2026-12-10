"""JSON line logging shared by services.

Every record carries service, level, timestamp, request_id, message and
duration_ms so Loki and the log contract can filter on them. Raw customer text
and credentials are never passed in by callers.

Covers: LOG-01, LOG-02, LOG-03.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any

_LEVELS = {
    "debug": "debug",
    "info": "info",
    "warning": "warn",
    "warn": "warn",
    "error": "error",
    "critical": "error",
}


def utc_now_iso() -> str:
    """Return the current UTC time as an ISO 8601 string with offset."""
    return datetime.now(timezone.utc).isoformat()


class JsonFormatter(logging.Formatter):
    """Render a LogRecord as one JSON object per line."""

    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": utc_now_iso(),
            "level": _LEVELS.get(record.levelname.lower(), "info"),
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
    """Attach one JSON handler to the service logger and return it."""
    logger = logging.getLogger(service)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False
    if not any(getattr(handler, "_rag_json", False) for handler in logger.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter(service))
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
    """Emit one structured event. Fields are limited to contract keys."""
    extra: dict[str, Any] = {
        "request_id": request_id,
        "duration_ms": duration_ms,
    }
    for key in ("job_id", "stage", "error", "retrieved_doc_ids"):
        if key in fields:
            extra[key] = fields[key]
    logger.log(
        getattr(logging, level.upper(), logging.INFO),
        message,
        extra=extra,
    )
