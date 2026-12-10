"""Ingestion service HTTP app: lifecycle, middleware, health and metrics.

Kept as the ASGI entry point (`uvicorn app.main:app`). Document and job routes
live in app.api; this module owns readiness probes against Qdrant, RabbitMQ and
the embedding service, plus the JSON request log and Prometheus scrape.

Covers: ARCH-08, ING-10, MON-08, REL-01, REL-02.
"""

from __future__ import annotations

import asyncio
import socket
import time
import uuid
from contextlib import asynccontextmanager, suppress
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from app.api import ApiError, get_embedder, get_indexer, get_settings, get_store, router
from app.log import configure_logging, log_event

SERVICE = "ingestion"
PORT = 8081
STARTED_AT = time.time()

REQUESTS = Counter(
    "rag_service_requests_total",
    "Requests handled by this service",
    ["service", "path", "status"],
)
DURATION = Histogram(
    "rag_service_request_duration_seconds",
    "Request duration by path",
    ["service", "path"],
)

logger = configure_logging(SERVICE, get_settings().log_level)


@asynccontextmanager
async def lifespan(app: FastAPI):
    current = get_settings()
    task: asyncio.Task[None] | None = None
    if current.inline_worker:
        from app.worker import run_consumer

        task = asyncio.create_task(
            run_consumer(
                current,
                get_store(),
                get_indexer(),
                get_embedder(),
                logger,
            )
        )
        log_event(logger, "info", "inline worker started")
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await task
        log_event(logger, "info", "ingestion shutting down")


app = FastAPI(title=SERVICE, version=get_settings().version, lifespan=lifespan)
app.include_router(router)


@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError) -> JSONResponse:
    if not exc.request_id:
        exc.request_id = getattr(request.state, "request_id", "") or "-"
    return exc.response()


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    details = [
        {
            "loc": [str(part) for part in error.get("loc", ())],
            "msg": str(error.get("msg", "invalid value")),
            "type": str(error.get("type", "value_error")),
        }
        for error in exc.errors()
    ]
    request_id = getattr(request.state, "request_id", "") or "-"
    return JSONResponse(
        {
            "error": {
                "code": "VALIDATION_FAILED",
                "type": "validation",
                "message": "request validation failed",
                "retryable": False,
                "request_id": request_id,
                "details": {"fields": details},
            }
        },
        status_code=422,
        headers={"X-Request-ID": request_id},
    )


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("x-request-id", "").strip()
    if not request_id or len(request_id) > 128:
        request_id = uuid.uuid4().hex
    request.state.request_id = request_id
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        REQUESTS.labels(service=SERVICE, path=request.url.path, status="500").inc()
        log_event(logger, "error", "request failed", request_id, duration_ms)
        raise
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    REQUESTS.labels(
        service=SERVICE,
        path=request.url.path,
        status=str(response.status_code),
    ).inc()
    DURATION.labels(service=SERVICE, path=request.url.path).observe(duration_ms / 1000)
    log_event(logger, "info", "request handled", request_id, duration_ms)
    return response


def _probe_http(url: str) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        response = httpx.get(url, timeout=1.0)
        latency = round((time.perf_counter() - started) * 1000, 2)
        return {
            "ok": response.status_code < 500,
            "status": response.status_code,
            "latency_ms": latency,
            "body": response.json() if "json" in response.headers.get("content-type", "") else {},
        }
    except Exception:  # noqa: BLE001 - readiness must never raise
        return {"ok": False, "status": None, "latency_ms": None, "body": {}}


def _probe_embedding(url: str) -> dict[str, Any]:
    probe = _probe_http(url)
    body = probe.get("body") or {}
    model_ready = body.get("model_ready")
    if not isinstance(model_ready, bool):
        model_ready = bool(probe["ok"])
    return {
        "status": "ok" if probe["ok"] else "down",
        "latency_ms": probe["latency_ms"],
        "model_ready": model_ready,
    }


def _probe_rabbit(rabbitmq_url: str) -> dict[str, Any]:
    parsed = urlparse(rabbitmq_url)
    host = parsed.hostname or "rabbitmq"
    port = parsed.port or 5672
    started = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=1.0):
            latency = round((time.perf_counter() - started) * 1000, 2)
        return {"status": "ok", "latency_ms": latency, "queue_depth": None}
    except OSError:
        return {"status": "down", "latency_ms": None, "queue_depth": None}


@app.get("/health")
def health(response: Response) -> dict[str, Any]:
    current = get_settings()
    qdrant = _probe_http(f"{current.qdrant_url.rstrip('/')}/healthz")
    rabbit = _probe_rabbit(current.rabbitmq_url)
    embedding = _probe_embedding(f"{current.embedding_url.rstrip('/')}/health")

    qdrant_state = {
        "status": "ok" if qdrant["ok"] else "down",
        "latency_ms": qdrant.get("latency_ms"),
    }
    dependencies = {
        "qdrant": qdrant_state,
        "rabbitmq": rabbit,
        "embedding": embedding,
    }
    down = [
        name
        for name, state in dependencies.items()
        if state.get("status") != "ok"
    ]
    if not down:
        overall = "ok"
    elif len(down) == len(dependencies):
        overall = "unavailable"
    else:
        overall = "degraded"

    if not qdrant["ok"]:
        response.status_code = 503
    return {
        "service": SERVICE,
        "status": overall,
        "version": current.version,
        "dependencies": dependencies,
    }


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
def index() -> dict[str, Any]:
    return {
        "service": SERVICE,
        "port": PORT,
        "version": get_settings().version,
        "docs": "/docs",
    }
