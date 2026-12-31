"""Retrieval service: top-k search over the shared Qdrant collection."""

import time
import uuid
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated, Literal

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest
from pydantic import BaseModel, ConfigDict, Field

from . import retriever

SERVICE = "retrieval"
PORT = 8083
VERSION = "1.0.0"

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
CANDIDATES = Histogram(
    "rag_retrieval_candidates_scanned",
    "Points examined per retrieval request",
    ["service"],
    registry=REGISTRY,
)
RETURNED = Histogram(
    "rag_retrieval_returned",
    "Chunks returned per retrieval request",
    ["service"],
    registry=REGISTRY,
)

DOC_TYPES = Literal["circular", "terms", "schedule_of_charges", "wallet_terms", "other"]


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bank: Annotated[str, Field(min_length=1)] | None = None
    doc_type: DOC_TYPES | None = None
    effective_date_from: date | None = None
    effective_date_to: date | None = None
    doc_id: Annotated[str, Field(min_length=1)] | None = None


class RetrieveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query_vector: Annotated[list[float], Field(min_length=1)] | None = None
    query_text: Annotated[str, Field(min_length=1)] | None = None
    top_k: Annotated[int, Field(ge=1)] | None = None
    filters: Filters | None = None
    collection: Annotated[str, Field(min_length=1)] | None = None
    score_threshold: float | None = None
    strategy: Literal["dense", "lexical", "hybrid"] | None = None
    rerank: bool | None = None
    expand_context: bool | None = None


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


@asynccontextmanager
async def lifespan(_: FastAPI):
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


@app.post("/v1/retrieve")
def retrieve(payload: RetrieveRequest, request: Request):
    started = time.perf_counter()
    started_candidates = 0
    returned = 0
    status_code = 200
    try:
        config = retriever.get_config()
        has_vector = payload.query_vector is not None
        has_text = payload.query_text is not None
        if has_vector == has_text:
            status_code = 422
            return _error(
                request,
                status_code=422,
                code="INVALID_QUERY",
                error_type="validation",
                message="Supply exactly one of query_vector or query_text.",
            )
        if has_vector and len(payload.query_vector) != config.dim:
            status_code = 422
            return _error(
                request,
                status_code=422,
                code="INVALID_VECTOR_DIM",
                error_type="validation",
                message=f"query_vector must have {config.dim} components.",
                details={"expected_dim": config.dim, "received_dim": len(payload.query_vector)},
            )
        strategy = payload.strategy or config.default_strategy
        if strategy not in ("dense", "lexical", "hybrid"):
            status_code = 422
            return _error(
                request,
                status_code=422,
                code="INVALID_STRATEGY",
                error_type="validation",
                message="strategy must be one of dense, lexical or hybrid.",
            )
        if strategy in ("lexical", "hybrid") and not has_text:
            if payload.strategy is None and has_vector:
                strategy = "dense"
            else:
                status_code = 422
                return _error(
                    request,
                    status_code=422,
                    code="TEXT_REQUIRED_FOR_STRATEGY",
                    error_type="validation",
                    message=f"strategy {strategy!r} requires query_text.",
                )
        if (
            payload.filters
            and payload.filters.effective_date_from
            and payload.filters.effective_date_to
            and payload.filters.effective_date_from > payload.filters.effective_date_to
        ):
            status_code = 422
            return _error(
                request,
                status_code=422,
                code="INVALID_DATE_RANGE",
                error_type="validation",
                message="effective_date_from must not be after effective_date_to.",
            )

        filters = payload.filters.model_dump(mode="json", exclude_none=True) if payload.filters else None
        collection = payload.collection or config.default_collection
        vector = None
        if strategy in ("dense", "hybrid"):
            vector = payload.query_vector if has_vector else retriever.embed_text(payload.query_text)
        if "score_threshold" in payload.model_fields_set:
            threshold = payload.score_threshold
        else:
            threshold = config.default_score_threshold
        rerank_enabled = config.rerank_enabled if payload.rerank is None else payload.rerank
        expand_enabled = (
            config.expand_context if payload.expand_context is None else payload.expand_context
        )

        result = retriever.run_search(
            collection=collection,
            strategy=strategy,
            vector=vector,
            query_text=payload.query_text,
            top_k=payload.top_k or config.default_top_k,
            filters=filters,
            score_threshold=threshold,
            rerank_enabled=rerank_enabled,
            expand_context=expand_enabled,
        )
        started_candidates = result.candidates_scanned
        chunks = result.chunks
        returned = len(chunks)
        CANDIDATES.labels(SERVICE).observe(started_candidates)
        RETURNED.labels(SERVICE).observe(returned)
        return {
            "chunks": chunks,
            "stats": {
                "candidates_scanned": started_candidates,
                "returned": returned,
                "collection": collection,
                "qdrant_latency_ms": round(result.latency_ms, 3),
                "strategy": result.strategy,
                "reranked": result.reranked,
                "expanded_chunks": result.expanded_chunks,
                "dense_candidates": result.dense_candidates,
                "lexical_candidates": result.lexical_candidates,
            },
        }
    except retriever.CollectionMissing as exc:
        status_code = 503
        return _error(
            request,
            status_code=503,
            code=exc.code,
            error_type="unavailable",
            message=exc.message,
            retryable=True,
            retry_after=30,
        )
    except retriever.QdrantUnreachable as exc:
        status_code = 503
        return _error(
            request,
            status_code=503,
            code=exc.code,
            error_type="unavailable",
            message=exc.message,
            retryable=True,
            retry_after=5,
        )
    except retriever.EmbeddingUnavailable as exc:
        status_code = 503
        return _error(
            request,
            status_code=503,
            code=exc.code,
            error_type="upstream",
            message=exc.message,
            retryable=True,
            retry_after=5,
        )
    finally:
        REQUESTS.labels(SERVICE, "/v1/retrieve", str(status_code)).inc()
        DURATION.labels(SERVICE, "/v1/retrieve").observe(time.perf_counter() - started)


@app.get("/v1/collections/{name}")
def get_collection(name: str, request: Request):
    try:
        return retriever.collection_info(name)
    except retriever.CollectionMissing as exc:
        return _error(
            request,
            status_code=404,
            code=exc.code,
            error_type="validation",
            message=exc.message,
        )
    except retriever.QdrantUnreachable as exc:
        return _error(
            request,
            status_code=503,
            code=exc.code,
            error_type="unavailable",
            message=exc.message,
            retryable=True,
            retry_after=5,
        )


@app.get("/health")
def health() -> dict:
    state = retriever.probe()
    return {
        "service": SERVICE,
        "status": "ok" if state["status"] == "ok" else "degraded",
        "version": VERSION,
        "dependencies": {"qdrant": state},
    }


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(REGISTRY), media_type="text/plain; version=0.0.4")


@app.get("/")
def index() -> dict:
    return {"service": SERVICE, "port": PORT, "docs": "/docs"}
