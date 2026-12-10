"""Embedding service: pinned artefact, batch cap enforced at the API edge."""

import threading
import time
import uuid
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest
from pydantic import BaseModel, ConfigDict, Field

from . import model

SERVICE = "embedding"
PORT = 8082
VERSION = "1.0.0"
STARTED_AT = time.time()

REGISTRY = CollectorRegistry()
REQUESTS = Counter(
    "rag_service_requests_total",
    "Requests handled by this service",
    ["service", "path", "status"],
    registry=REGISTRY,
)
DURATION = Histogram(
    "rag_service_request_duration_seconds",
    "Request duration by path",
    ["service", "path"],
    registry=REGISTRY,
)
TEXTS = Counter(
    "rag_embedding_texts_total",
    "Texts embedded",
    ["service"],
    registry=REGISTRY,
)
BATCH = Histogram(
    "rag_embedding_batch_size",
    "Texts per embedding request",
    ["service"],
    registry=REGISTRY,
)


class EmbeddingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    texts: Annotated[list[Annotated[str, Field(min_length=1)]], Field(min_length=1)]
    model: Annotated[str, Field(min_length=1)]
    embedding_version: Annotated[str, Field(min_length=1)]


def _request_id(request: Request) -> str:
    return request.headers.get("x-request-id") or uuid.uuid4().hex


def _error(
    request: Request,
    status_code: int,
    code: str,
    error_type: str,
    message: str,
    retryable: bool = False,
    details: dict | None = None,
    retry_after: int | None = None,
) -> JSONResponse:
    request_id = _request_id(request)
    body = {
        "error": {
            "code": code,
            "type": error_type,
            "message": message,
            "retryable": retryable,
            "retry_after_s": retry_after,
            "request_id": request_id,
            "details": details,
        }
    }
    headers = {"X-Request-ID": request_id}
    if retry_after is not None:
        headers["Retry-After"] = str(retry_after)
    return JSONResponse(status_code=status_code, content=body, headers=headers)


def _warmup() -> None:
    try:
        model.get_embedder()
    except Exception:  # noqa: BLE001 - warmup failure is reported through /health
        pass


@asynccontextmanager
async def lifespan(_: FastAPI):
    thread = threading.Thread(target=_warmup, name="embedding-warmup", daemon=True)
    thread.start()
    yield


app = FastAPI(title=SERVICE, version=VERSION, lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    details = {
        "errors": [
            {"loc": list(item.get("loc", [])), "type": item.get("type", ""), "msg": item.get("msg", "")}
            for item in exc.errors()
        ]
    }
    return _error(
        request,
        status_code=422,
        code="VALIDATION_FAILED",
        error_type="validation",
        message="Request body failed schema validation.",
        details=details,
    )


@app.post("/v1/embeddings")
def create_embeddings(payload: EmbeddingRequest, request: Request):
    started = time.perf_counter()
    status = 200
    try:
        settings = model.get_settings()
        if len(payload.texts) > settings.batch_size:
            status = 422
            return _error(
                request,
                status_code=422,
                code="BATCH_TOO_LARGE",
                error_type="validation",
                message=f"Batch of {len(payload.texts)} exceeds the configured cap of {settings.batch_size}.",
                details={"batch_size": len(payload.texts), "batch_size_limit": settings.batch_size},
            )
        if payload.model != settings.model:
            status = 422
            return _error(
                request,
                status_code=422,
                code="MODEL_MISMATCH",
                error_type="validation",
                message="Requested model does not match the loaded model.",
                details={"expected": settings.model, "received": payload.model},
            )
        if payload.embedding_version != settings.embedding_version:
            status = 422
            return _error(
                request,
                status_code=422,
                code="EMBEDDING_VERSION_MISMATCH",
                error_type="validation",
                message="Requested embedding_version does not match the pinned artefact.",
                details={
                    "expected": settings.embedding_version,
                    "received": payload.embedding_version,
                },
            )

        try:
            embedder = model.get_embedder(settings)
        except Exception:  # noqa: BLE001 - model load failure is a retryable 503
            status = 503
            return _error(
                request,
                status_code=503,
                code="MODEL_UNAVAILABLE",
                error_type="unavailable",
                message="Embedding model is not loaded; retry after the model finishes loading.",
                retryable=True,
                retry_after=10,
            )

        vectors = [[float(value) for value in vector] for vector in embedder.embed(payload.texts)]
        if len(vectors) != len(payload.texts) or any(len(vec) != settings.dim for vec in vectors):
            status = 503
            return _error(
                request,
                status_code=503,
                code="MODEL_DIMENSION_MISMATCH",
                error_type="unavailable",
                message="Loaded model did not return vectors at the configured dimension.",
                details={"configured_dim": settings.dim},
                retryable=False,
            )

        TEXTS.labels(SERVICE).inc(len(payload.texts))
        BATCH.labels(SERVICE).observe(len(payload.texts))
        return {
            "vectors": vectors,
            "dim": settings.dim,
            "model": settings.model,
            "embedding_version": settings.embedding_version,
            "model_revision": settings.revision,
            "usage": {"texts": len(payload.texts), "tokens": None},
        }
    finally:
        REQUESTS.labels(SERVICE, "/v1/embeddings", str(status)).inc()
        DURATION.labels(SERVICE, "/v1/embeddings").observe(time.perf_counter() - started)


@app.get("/v1/models/current")
def current_model() -> dict:
    settings = model.get_settings()
    return {
        "model": settings.model,
        "revision": settings.revision,
        "dim": settings.dim,
        "embedding_version": settings.embedding_version,
        "normalized": True,
    }


@app.get("/health")
def health() -> dict:
    ready = model.model_ready()
    try:
        dim = model.get_settings().dim if ready else None
    except ValueError:
        dim = None
    return {
        "service": SERVICE,
        "status": "ok" if ready else "degraded",
        "version": VERSION,
        "model_ready": ready,
        "model_loaded": ready,
        "dim": dim,
    }


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(REGISTRY), media_type="text/plain; version=0.0.4")


@app.get("/")
def index() -> dict:
    return {"service": SERVICE, "port": PORT, "docs": "/docs"}
