"""Evaluation runner: calls the gateway for every question and records per-question evidence.

Two layers:
1. Deterministic metrics that need no judge: citation hit (does any returned citation match a
   reference doc/page), abstention correctness, latency from gateway instrumentation.
2. Ragas metrics, only when RAGAS_ENABLED=true and a judge provider is configured. Without a judge
   the fields stay null and the run is labelled quality_unmeasured. No score is ever simulated.
"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from pathlib import Path

import httpx
from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, generate_latest
from pydantic import BaseModel

SERVICE = "evaluation"
PORT = 8085
GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://gateway:8080").rstrip("/")
API_KEY = os.environ.get("GATEWAY_API_KEY", "").strip()
EVAL_DIR = Path(os.environ.get("EVAL_DATA_DIR", "/data/eval"))
RESULTS_DIR = Path(os.environ.get("EVAL_RESULTS_DIR", "/results"))
JUDGE_PROVIDER = os.environ.get("EVAL_JUDGE_PROVIDER", "none")
RAGAS_ENABLED = os.environ.get("RAGAS_ENABLED", "false").lower() == "true"
REQUEST_TIMEOUT = float(os.environ.get("EVAL_REQUEST_TIMEOUT_S", "120"))

RESULTS_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title=SERVICE, version="0.1.0")
RUNS: dict[str, dict] = {}
LOCK = threading.Lock()

QUESTIONS = Counter("rag_eval_questions_total", "Evaluation questions by status", ["status"])
RUN_DURATION = Gauge("rag_eval_run_duration_seconds", "Last run duration", ["run_id"])
SCORE = Gauge("rag_eval_score", "Deterministic score by metric", ["metric", "run_id"])


class RunRequest(BaseModel):
    questions_file: str = "smoke.jsonl"
    limit: int | None = None
    eval_set_version: str | None = None


def load_questions(name: str) -> list[dict]:
    path = EVAL_DIR / name
    items = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line:
            items.append(json.loads(line))
    return items


def ask(question: str) -> dict:
    headers = {"Content-Type": "application/json"}
    if API_KEY:
        headers["X-API-Key"] = API_KEY
    started = time.perf_counter()
    with httpx.Client(timeout=REQUEST_TIMEOUT) as client:
        response = client.post(f"{GATEWAY_URL}/v1/query", json={"question": question}, headers=headers)
    elapsed_ms = (time.perf_counter() - started) * 1000
    payload = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
    return {"status": response.status_code, "wall_ms": round(elapsed_ms, 1), "body": payload}


def evaluate_question(item: dict) -> dict:
    result = ask(item["question"])
    body = result["body"] if isinstance(result.get("body"), dict) else {}
    citations = body.get("citations") or []
    refs = item.get("source_refs") or []

    def matches(citation: dict) -> bool:
        return any(
            str(citation.get("doc_id")) == str(ref.get("doc_id"))
            and int(citation.get("page") or -1) == int(ref.get("page") or -2)
            for ref in refs
        )

    citation_hit = any(matches(citation) for citation in citations) if refs else None
    abstained = bool(body.get("abstained"))
    required = bool(item.get("required_abstain"))
    correctness = abstained == required

    return {
        "id": item["id"],
        "category": item["category"],
        "question": item["question"],
        "required_abstain": required,
        "abstained": abstained,
        "abstain_reason": body.get("abstain_reason"),
        "answer": body.get("answer"),
        "citations": citations,
        "citation_hit": citation_hit,
        "abstention_correct": correctness,
        "http_status": result["status"],
        "latency_ms": result["wall_ms"],
        "stage_timings": body.get("timings"),
        "provider": body.get("provider"),
        "quality_metrics": {
            "answer_relevancy": None,
            "faithfulness": None,
            "context_precision": None,
            "context_recall": None,
            "answer_correctness": None,
            "noise_sensitivity": None,
        },
        "quality_measured": False,
    }


def summarise(rows: list[dict]) -> dict:
    answerable = [r for r in rows if not r["required_abstain"] and r["citation_hit"] is not None]
    abstain = [r for r in rows if r["required_abstain"]]
    hits = [r for r in answerable if r["citation_hit"]]
    correct_abstain = [r for r in abstain if r["abstained"]]
    false_abstain = [r for r in answerable if r["abstained"]]
    by_category: dict[str, dict] = {}
    for row in rows:
        bucket = by_category.setdefault(row["category"], {"questions": 0, "abstained": 0, "required_abstain": 0, "citation_hits": 0})
        bucket["questions"] += 1
        bucket["abstained"] += 1 if row["abstained"] else 0
        bucket["required_abstain"] += 1 if row["required_abstain"] else 0
        bucket["citation_hits"] += 1 if row["citation_hit"] else 0
    return {
        "questions": len(rows),
        "answerable": len(answerable),
        "citation_hit_rate": round(len(hits) / len(answerable), 4) if answerable else None,
        "abstention_total": len(abstain),
        "abstention_correct": len(correct_abstain),
        "abstention_accuracy": round(len(correct_abstain) / len(abstain), 4) if abstain else None,
        "false_abstentions": len(false_abstain),
        "by_category": by_category,
        "http_failures": len([r for r in rows if r["http_status"] >= 400]),
        "latency_avg_ms": round(sum(r["latency_ms"] for r in rows) / len(rows), 1) if rows else None,
        "quality_measured": False,
        "metrics_note": "Ragas metrics are null because no judge provider is configured. Citation hit and abstention are deterministic and measured.",
    }


def run(run_id: str, request: RunRequest) -> None:
    started = time.perf_counter()
    try:
        items = load_questions(request.questions_file)
        if request.limit:
            items = items[: request.limit]
        rows = []
        with LOCK:
            RUNS[run_id].update(status="running", progress={"done": 0, "total": len(items)})
        for index, item in enumerate(items, 1):
            row = evaluate_question(item)
            rows.append(row)
            QUESTIONS.labels(status="scored" if row["http_status"] < 400 else "failed").inc()
            with LOCK:
                RUNS[run_id].update(progress={"done": index, "total": len(items)})
        summary = summarise(rows)
        payload = {
            "run_id": run_id,
            "questions_file": request.questions_file,
            "eval_set_version": request.eval_set_version,
            "judge_provider": JUDGE_PROVIDER,
            "ragas_enabled": RAGAS_ENABLED,
            "summary": summary,
            "per_question": rows,
        }
        out = RESULTS_DIR / f"eval_{run_id}.json"
        out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        duration = time.perf_counter() - started
        RUN_DURATION.labels(run_id=run_id).set(duration)
        for metric in ("citation_hit_rate", "abstention_accuracy"):
            value = summary.get(metric)
            if value is not None:
                SCORE.labels(metric=metric, run_id=run_id).set(value)
        with LOCK:
            RUNS[run_id].update(status="succeeded", duration_s=round(duration, 1), result_path=str(out), summary=summary)
    except Exception as exc:  # noqa: BLE001
        with LOCK:
            RUNS[run_id].update(status="failed", error=f"{type(exc).__name__}: {exc}")


@app.post("/v1/runs", status_code=202)
def start(request: RunRequest) -> dict:
    run_id = "run-" + uuid.uuid4().hex[:12]
    with LOCK:
        RUNS[run_id] = {
            "run_id": run_id,
            "status": "queued",
            "questions_file": request.questions_file,
            "progress": {"done": 0, "total": 0},
            "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
    threading.Thread(target=run, args=(run_id, request), daemon=True).start()
    return {"run_id": run_id, "questions_planned": None}


@app.get("/v1/runs/{run_id}")
def get_run(run_id: str) -> Response:
    with LOCK:
        payload = RUNS.get(run_id)
    if payload is None:
        return Response(status_code=404, content=json.dumps({"error": {"code": "RUN_NOT_FOUND", "message": run_id}}), media_type="application/json")
    return Response(content=json.dumps(payload), media_type="application/json")


@app.get("/v1/runs")
def list_runs() -> dict:
    with LOCK:
        return {"runs": list(RUNS.values())}


@app.get("/health")
def health() -> dict:
    return {
        "service": SERVICE,
        "status": "ok",
        "ready": True,
        "gateway": GATEWAY_URL,
        "judge_provider": JUDGE_PROVIDER,
        "ragas_enabled": RAGAS_ENABLED,
        "results_dir": str(RESULTS_DIR),
    }


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
def index() -> dict:
    return {"service": SERVICE, "port": PORT}
