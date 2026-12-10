"""Skeleton service: health and metrics only. Business logic arrives in M1 and M2."""

import os
import time

import httpx
from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

SERVICE = "gateway"
PORT = 8080
STARTED_AT = time.time()

app = FastAPI(title=SERVICE, version="0.0.0")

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

DEPENDENCIES = {"embedding": "http://embedding:8082/health", "retrieval": "http://retrieval:8083/health", "generation": "http://generation:8084/health"}


def _check(url: str) -> dict:
    try:
        response = httpx.get(url, timeout=1.0)
        return {"ok": response.status_code < 500, "status": response.status_code}
    except Exception as exc:  # noqa: BLE001 - readiness must never raise
        return {"ok": False, "error": type(exc).__name__}


@app.get("/health")
def health() -> dict:
    components = {}
    for name, url in DEPENDENCIES.items():
        if url:
            components[name] = _check(url)
    ready = all(item["ok"] for item in components.values()) if components else True
    return {
        "status": "ok" if ready else "degraded",
        "service": SERVICE,
        "ready": ready,
        "uptime_s": round(time.time() - STARTED_AT, 1),
        "components": components,
    }


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
def index() -> dict:
    return {"service": SERVICE, "port": PORT, "docs": "/docs"}
