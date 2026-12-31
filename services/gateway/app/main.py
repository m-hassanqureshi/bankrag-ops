"""Gateway: validation, request identity, orchestration and typed errors.

No retrieval or generation logic lives here. The gateway calls the retrieval service, gates on
evidence, then calls generation, and returns one stable response shape.
"""

from __future__ import annotations

import asyncio
import json
import os
import threading
import time
import uuid
from typing import Literal

import httpx
try:
    from app.planner import build_plan
    from app.routing import merge_bank_chunks
except ModuleNotFoundError:  # loaded as a standalone module in unit tests
    from planner import build_plan
    from routing import merge_bank_chunks
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

SERVICE = "gateway"
PORT = 8080
STARTED_AT = time.time()

RETRIEVAL_URL = os.environ.get("RETRIEVAL_SERVICE_URL", "http://retrieval:8083").rstrip("/")
GENERATION_URL = os.environ.get("GENERATION_SERVICE_URL", "http://generation:8084").rstrip("/")
INGESTION_URL = os.environ.get("INGESTION_SERVICE_URL", "http://ingestion:8081").rstrip("/")
EVALUATION_URL = os.environ.get("EVALUATION_SERVICE_URL", "http://evaluation:8085").rstrip("/")
API_KEY = os.environ.get("GATEWAY_API_KEY", "").strip()
TOP_K = int(os.environ.get("RETRIEVAL_TOP_K", "10"))
RETRIEVAL_STRATEGY = os.environ.get("RETRIEVAL_STRATEGY", "hybrid").strip().lower() or "hybrid"
RETRIEVAL_RERANK_ENABLED = os.environ.get("RETRIEVAL_RERANK_ENABLED", "true").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
RETRIEVAL_EXPAND_CONTEXT = os.environ.get("RETRIEVAL_EXPAND_CONTEXT", "false").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
DEFAULT_COLLECTION = os.environ.get("QDRANT_COLLECTION", "chunks")
CORS_ORIGINS = [o.strip() for o in os.environ.get("GATEWAY_CORS_ORIGINS", "").split(",") if o.strip()]
CONFIG_ID = os.environ.get("CONFIG_ID", "cfg-default")
EMBEDDING_VERSION = os.environ.get("EMBEDDING_VERSION", "unknown")
PROMPT_VERSION = os.environ.get("PROMPT_VERSION", "prompt-v2")
RAIL_VERSION = os.environ.get("GUARDRAIL_VERSION", "v0-deterministic")
UPSTREAM_TIMEOUT = float(os.environ.get("GATEWAY_UPSTREAM_TIMEOUT_S", "60"))
RATE_LIMIT_PER_MIN = int(os.environ.get("GATEWAY_RATE_LIMIT_PER_MIN", "0"))
RATE_LIMIT_BURST = int(os.environ.get("GATEWAY_RATE_LIMIT_BURST", "0")) or max(RATE_LIMIT_PER_MIN, 1)

_buckets: dict[str, tuple[float, float]] = {}
_bucket_lock = threading.Lock()

app = FastAPI(title=SERVICE, version="0.1.0")
if CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-API-Key", "X-Request-ID"],
    )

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
ABSTENTIONS = Counter("rag_gateway_abstentions_total", "Abstentions by reason", ["reason"])
UPSTREAM_ERRORS = Counter(
    "rag_gateway_upstream_errors_total", "Upstream failures by dependency", ["upstream", "error_class"]
)
RATE_LIMITED = Counter("rag_gateway_rate_limited_total", "Requests rejected by the local rate limiter", ["scope"])


def _allow(key: str) -> tuple[bool, float]:
    """Token bucket per client. Returns (allowed, retry_after_s)."""
    if RATE_LIMIT_PER_MIN <= 0:
        return True, 0.0
    now = time.monotonic()
    refill_per_s = RATE_LIMIT_PER_MIN / 60.0
    with _bucket_lock:
        tokens, last = _buckets.get(key, (float(RATE_LIMIT_BURST), now))
        tokens = min(float(RATE_LIMIT_BURST), tokens + (now - last) * refill_per_s)
        if tokens < 1.0:
            _buckets[key] = (tokens, now)
            return False, round((1.0 - tokens) / refill_per_s, 2)
        _buckets[key] = (tokens - 1.0, now)
        return True, 0.0


class Envelope(BaseModel):
    code: str
    type: str
    message: str
    retryable: bool = False
    retry_after_s: float | None = None
    request_id: str | None = None


def error(status: int, code: str, kind: str, message: str, request_id: str | None, retryable: bool = False) -> Response:
    body = {"error": Envelope(code=code, type=kind, message=message, retryable=retryable, request_id=request_id).model_dump()}
    return Response(status_code=status, content=json.dumps(body), media_type="application/json")


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> Response:
    request_id = getattr(request.state, "request_id", None)
    return error(exc.status_code, "REQUEST_REJECTED", "validation", str(exc.detail), request_id)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> Response:
    request_id = getattr(request.state, "request_id", None)
    return error(422, "VALIDATION_FAILED", "validation", "request validation failed", request_id)


@app.middleware("http")
async def instrument(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
    request.state.request_id = request_id
    started = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - started
    route = request.url.path
    REQUESTS.labels(service=SERVICE, path=route, status=str(response.status_code)[0] + "xx").inc()
    DURATION.labels(service=SERVICE, path=route).observe(elapsed)
    response.headers["X-Request-ID"] = request_id
    return response


async def require_key(request: Request, x_api_key: str | None = Header(default=None)) -> None:
    if not API_KEY:
        return
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="invalid or missing API key")


class QueryFilters(BaseModel):
    bank: str | None = None
    doc_type: str | None = None
    effective_date_from: str | None = None
    effective_date_to: str | None = None


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    top_k: int | None = Field(default=None, ge=1, le=50)
    filters: QueryFilters | None = None
    config_id: str | None = None
    stream: bool = False
    strategy: Literal["dense", "lexical", "hybrid"] | None = None
    rerank: bool | None = None
    expand_context: bool | None = None


class IngestRequest(BaseModel):
    manifest_row_id: str = Field(min_length=1)
    doc_id: str | None = None
    url: str
    bank: str
    doc_type: str
    title: str
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    dry_run: bool = False


def _upstream_error(upstream: str, request_id: str, status: int, detail: str) -> Response:
    UPSTREAM_ERRORS.labels(upstream=upstream, error_class=f"http_{status}").inc()
    return error(502, "UPSTREAM_FAILED", "upstream", f"{upstream} failed: {detail}", request_id, retryable=True)


@app.post("/v1/query", dependencies=[Depends(require_key)])
async def query(body: QueryRequest, request: Request) -> Response:
    request_id = request.state.request_id
    scope = request.headers.get("x-api-key") or (request.client.host if request.client else "anonymous")
    allowed, retry_after = _allow(scope)
    if not allowed:
        RATE_LIMITED.labels(scope="client").inc()
        throttled = error(429, "RATE_LIMITED", "throttled", "request rate above the configured limit", request_id, retryable=True)
        throttled.headers["Retry-After"] = str(max(1, int(retry_after)))
        return throttled
    if body.stream:
        return error(422, "STREAMING_NOT_IMPLEMENTED", "validation", "streaming is not implemented in M2", request_id)

    intent_started = time.perf_counter()
    intent = "policy"
    try:
        async with httpx.AsyncClient(timeout=min(UPSTREAM_TIMEOUT, 15.0)) as client:
            classified = await client.post(
                f"{GENERATION_URL}/v1/intent", json={"question": body.question}
            )
        if classified.status_code < 400:
            intent = str(classified.json().get("intent") or "policy")
    except Exception:  # noqa: BLE001 - routing failure must not block the answer
        intent = "policy"
    intent_ms = round((time.perf_counter() - intent_started) * 1000.0, 3)

    if intent == "casual":
        try:
            async with httpx.AsyncClient(timeout=UPSTREAM_TIMEOUT) as client:
                generated = await client.post(
                    f"{GENERATION_URL}/v1/chat", json={"question": body.question}
                )
        except Exception as exc:  # noqa: BLE001
            UPSTREAM_ERRORS.labels(upstream="generation", error_class=type(exc).__name__).inc()
            return error(503, "GENERATION_UNAVAILABLE", "unavailable", "generation service unreachable", request_id, True)
        if generated.status_code >= 400:
            return _upstream_error("generation", request_id, generated.status_code, generated.text[:200])
        answer = generated.json()
        timings = {"intent_ms": intent_ms}
        timings.update(answer.get("timings") or {})
        total = sum(float(value) for value in timings.values() if isinstance(value, (int, float)))
        timings["total_ms"] = round(total, 3)
        return Response(
            content=httpx._content.json_dumps(
                {
                    "request_id": request_id,
                    "config_id": body.config_id or CONFIG_ID,
                    "mode": "casual",
                    "answer": answer.get("answer"),
                    "abstained": False,
                    "abstain_reason": None,
                    "citations": [],
                    "guardrails": answer.get("guardrails"),
                    "provider": answer.get("provider"),
                    "model": answer.get("model"),
                    "fallback_used": bool(answer.get("fallback_used")),
                    "timings": timings,
                    "tokens": answer.get("tokens"),
                    "error": None,
                }
            ),
            media_type="application/json",
        )

    top_k = body.top_k or TOP_K
    filters = body.filters.model_dump(exclude_none=True) if body.filters else {}
    plan = build_plan(
        body.question,
        filters=filters,
        top_k=top_k,
        strategy=body.strategy,
        rerank=body.rerank,
        default_strategy=RETRIEVAL_STRATEGY,
        default_rerank=RETRIEVAL_RERANK_ENABLED,
    )
    expand_context = (
        RETRIEVAL_EXPAND_CONTEXT
        if body.expand_context is None
        else body.expand_context
    )
    payloads = []
    for task in plan.tasks:
        payload: dict = {
            "query_text": task.question,
            "collection": DEFAULT_COLLECTION,
            "top_k": task.top_k,
            "strategy": plan.strategy,
            "rerank": plan.rerank,
            "expand_context": expand_context,
        }
        if task.filters:
            payload["filters"] = task.filters
        payloads.append(payload)

    try:
        async with httpx.AsyncClient(timeout=UPSTREAM_TIMEOUT) as client:
            responses = await asyncio.gather(
                *(client.post(f"{RETRIEVAL_URL}/v1/retrieve", json=item) for item in payloads)
            )
    except Exception as exc:  # noqa: BLE001
        UPSTREAM_ERRORS.labels(upstream="retrieval", error_class=type(exc).__name__).inc()
        return error(503, "RETRIEVAL_UNAVAILABLE", "unavailable", "retrieval service unreachable", request_id, True)

    failed = next((item for item in responses if item.status_code >= 400), None)
    if failed is not None:
        return _upstream_error("retrieval", request_id, failed.status_code, failed.text[:200])

    if len(responses) > 1:
        bodies = [item.json() for item in responses]
        chunks = merge_bank_chunks([item.get("chunks", []) for item in bodies], top_k)
        stats_list = [item.get("stats", {}) for item in bodies]
        retrieval_stats = {
            "candidates_scanned": sum(int(item.get("candidates_scanned") or 0) for item in stats_list),
            "returned": len(chunks),
            "collection": DEFAULT_COLLECTION,
            "qdrant_latency_ms": max(
                (float(item.get("qdrant_latency_ms") or 0.0) for item in stats_list),
                default=0.0,
            ),
            "strategy": plan.strategy,
            "reranked": plan.rerank,
            "expanded_chunks": sum(
                int(item.get("expanded_chunks") or 0) for item in stats_list
            ),
        }
    else:
        data = responses[0].json()
        chunks = data.get("chunks", [])
        retrieval_stats = data.get("stats", {})

    base = {
        "request_id": request_id,
        "config_id": body.config_id or CONFIG_ID,
        "mode": "policy",
        "provider": None,
        "model": None,
        "fallback_used": False,
        "timings": {
            "intent_ms": intent_ms,
            "retrieval_ms": retrieval_stats.get("qdrant_latency_ms"),
        },
        "tokens": None,
        "guardrails": None,
        "error": None,
    }

    if not chunks:
        ABSTENTIONS.labels(reason="NO_CONTEXT").inc()
        base.update({"answer": None, "abstained": True, "abstain_reason": "NO_CONTEXT", "citations": []})
        return Response(content=httpx._content.json_dumps(base), media_type="application/json")

    generation_payload = {"question": body.question, "chunks": chunks, "config_id": body.config_id}
    try:
        async with httpx.AsyncClient(timeout=UPSTREAM_TIMEOUT) as client:
            generated = await client.post(f"{GENERATION_URL}/v1/answer", json=generation_payload)
    except Exception as exc:  # noqa: BLE001
        UPSTREAM_ERRORS.labels(upstream="generation", error_class=type(exc).__name__).inc()
        return error(503, "GENERATION_UNAVAILABLE", "unavailable", "generation service unreachable", request_id, True)

    if generated.status_code >= 400:
        return _upstream_error("generation", request_id, generated.status_code, generated.text[:200])

    answer = generated.json()
    if answer.get("abstained"):
        ABSTENTIONS.labels(reason=str(answer.get("abstain_reason") or "UNKNOWN")).inc()

    timings = dict(base["timings"])
    timings.update(answer.get("timings") or {})
    total = sum(float(value) for value in timings.values() if isinstance(value, (int, float)))
    timings["total_ms"] = round(total, 3)

    body_out = {
        "request_id": request_id,
        "config_id": body.config_id or CONFIG_ID,
        "mode": "policy",
        "answer": answer.get("answer"),
        "abstained": bool(answer.get("abstained")),
        "abstain_reason": answer.get("abstain_reason"),
        "citations": answer.get("citations") or [],
        "guardrails": answer.get("guardrails"),
        "provider": answer.get("provider"),
        "model": answer.get("model"),
        "fallback_used": bool(answer.get("fallback_used")),
        "timings": timings,
        "tokens": answer.get("tokens"),
        "error": None,
    }
    return Response(content=httpx._content.json_dumps(body_out), media_type="application/json")


@app.post("/v1/ingest", dependencies=[Depends(require_key)])
async def ingest(body: IngestRequest, request: Request) -> Response:
    try:
        async with httpx.AsyncClient(timeout=UPSTREAM_TIMEOUT) as client:
            response = await client.post(f"{INGESTION_URL}/v1/documents", json=body.model_dump(exclude_none=True))
    except Exception as exc:  # noqa: BLE001
        UPSTREAM_ERRORS.labels(upstream="ingestion", error_class=type(exc).__name__).inc()
        return error(503, "INGESTION_UNAVAILABLE", "unavailable", "ingestion service unreachable", request.state.request_id, True)
    return Response(content=response.content, status_code=response.status_code, media_type="application/json")


@app.get("/v1/ingest/jobs/{job_id}", dependencies=[Depends(require_key)])
async def job_status(job_id: str, request: Request) -> Response:
    async with httpx.AsyncClient(timeout=UPSTREAM_TIMEOUT) as client:
        response = await client.get(f"{INGESTION_URL}/v1/jobs/{job_id}")
    return Response(content=response.content, status_code=response.status_code, media_type="application/json")


@app.delete("/v1/ingest/documents/{doc_id}", dependencies=[Depends(require_key)])
async def delete_ingested_document(doc_id: str, request: Request) -> Response:
    try:
        async with httpx.AsyncClient(timeout=UPSTREAM_TIMEOUT) as client:
            response = await client.delete(f"{INGESTION_URL}/v1/documents/{doc_id}")
    except Exception as exc:  # noqa: BLE001
        UPSTREAM_ERRORS.labels(upstream="ingestion", error_class=type(exc).__name__).inc()
        return error(
            503,
            "INGESTION_UNAVAILABLE",
            "unavailable",
            "ingestion service unreachable",
            request.state.request_id,
            True,
        )
    return Response(content=response.content, status_code=response.status_code, media_type="application/json")


@app.api_route("/v1/evals/{path:path}", methods=["GET", "POST"], dependencies=[Depends(require_key)])
async def evaluation_proxy(path: str, request: Request) -> Response:
    try:
        body = await request.body()
        async with httpx.AsyncClient(timeout=UPSTREAM_TIMEOUT) as client:
            response = await client.request(
                request.method,
                f"{EVALUATION_URL}/v1/{path}",
                content=body,
                headers={"Content-Type": request.headers.get("content-type", "application/json")},
            )
    except Exception as exc:  # noqa: BLE001
        UPSTREAM_ERRORS.labels(upstream="evaluation", error_class=type(exc).__name__).inc()
        return error(
            503,
            "EVALUATION_UNAVAILABLE",
            "unavailable",
            "evaluation service unreachable",
            request.state.request_id,
            True,
        )
    content_type = response.headers.get("content-type", "application/json")
    return Response(content=response.content, status_code=response.status_code, media_type=content_type)


@app.get("/v1/config")
def config() -> dict:
    return {
        "config_id": CONFIG_ID,
        "embedding_version": EMBEDDING_VERSION,
        "prompt_version": PROMPT_VERSION,
        "rail_version": RAIL_VERSION,
        "collection_name": DEFAULT_COLLECTION,
        "top_k": TOP_K,
        "retrieval_strategy": RETRIEVAL_STRATEGY,
        "retrieval_rerank": RETRIEVAL_RERANK_ENABLED,
        "retrieval_expand_context": RETRIEVAL_EXPAND_CONTEXT,
        "llm_providers": [p.strip() for p in os.environ.get("LLM_PROVIDER_ORDER", "mock").split(",") if p.strip()],
    }


@app.get("/health")
def health() -> dict:
    components = {}
    for name, url in {
        "retrieval": f"{RETRIEVAL_URL}/health",
        "generation": f"{GENERATION_URL}/health",
    }.items():
        try:
            response = httpx.get(url, timeout=1.5)
            components[name] = {"ok": response.status_code < 500, "status": response.status_code}
        except Exception as exc:  # noqa: BLE001
            components[name] = {"ok": False, "error": type(exc).__name__}
    ready = all(item["ok"] for item in components.values())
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
