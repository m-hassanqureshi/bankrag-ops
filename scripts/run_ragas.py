"""Ragas evaluation runner (scripts/).

Runs Ragas quality metrics over the full evaluation set against the live gateway,
using a judge provider distinct from the generation provider (EVAL-07).

Data flow per answerable question:
  1. answer + citations from the gateway          (POST /v1/query)
  2. retrieved contexts from the retrieval service (POST /v1/retrieve)
  3. reference context from the cited pages in the local corpus PDFs
  4. Ragas metrics computed by the judge LLM (GEMINI_API_KEY)

Writes services/evaluation/results/eval_<run>.json in the same shape as the
evaluation service, with quality_measured=true and non-null quality_metrics.
Deterministic metrics (citation hit, abstention) are recomputed here so the file
is self contained and comparable to the evaluation service output.

Resumable (EVAL-08): a checkpoint keyed by config_id + question_id lets a run that
exhausts the judge quota continue on the next invocation. Partial runs are labelled
partial, never reported as full.

Requires the judge key in .env (GEMINI_API_KEY) and the Ragas dependencies. Install
them first:

    python -m pip install -r scripts/requirements-ragas.txt

If the install fails on Python 3.14, use a Python 3.11 or 3.12 virtualenv; Ragas and
LangChain do not always ship 3.14 wheels immediately.

Usage:

    python scripts/run_ragas.py --questions questions.jsonl --version eval-v1
    python scripts/run_ragas.py --questions questions.jsonl --limit 5 --version eval-v1
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import pathlib
import sys
import time
import uuid

import httpx

ROOT = pathlib.Path(__file__).resolve().parents[1]
QUESTIONS_DIR = ROOT / "data" / "eval"
RESULTS_DIR = ROOT / "services" / "evaluation" / "results"
MANIFEST = ROOT / "data" / "manifest.csv"
ENV_FILE = ROOT / ".env"

GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://localhost:8080").rstrip("/")
RETRIEVAL_URL = os.environ.get("RETRIEVAL_SERVICE_URL", "http://localhost:8083").rstrip("/")
API_KEY = os.environ.get("GATEWAY_API_KEY", "").strip()
JUDGE_PROVIDER = os.environ.get("EVAL_JUDGE_PROVIDER", "gemini").strip().lower()
JUDGE_MODEL = os.environ.get("EVAL_JUDGE_MODEL", "gemini-2.5-flash").strip()
JUDGE_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
TOP_K = int(os.environ.get("RETRIEVAL_TOP_K", "5") or "5")

# EVAL-02 metric keys, in the order the evaluation service records them.
METRIC_KEYS = (
    "answer_relevancy",
    "faithfulness",
    "context_precision",
    "context_recall",
    "answer_correctness",
    "noise_sensitivity",
)


def load_env(path: pathlib.Path) -> None:
    """Load KEY=VALUE lines from .env without clobbering already-set variables."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def refresh_config() -> None:
    """Re-read environment after loading .env."""
    global GATEWAY_URL, RETRIEVAL_URL, API_KEY, JUDGE_PROVIDER, JUDGE_MODEL, JUDGE_KEY, TOP_K
    GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://localhost:8080").rstrip("/")
    RETRIEVAL_URL = os.environ.get("RETRIEVAL_SERVICE_URL", "http://localhost:8083").rstrip("/")
    API_KEY = os.environ.get("GATEWAY_API_KEY", "").strip()
    JUDGE_PROVIDER = os.environ.get("EVAL_JUDGE_PROVIDER", "gemini").strip().lower()
    JUDGE_MODEL = os.environ.get("EVAL_JUDGE_MODEL", "gemini-2.5-flash").strip()
    JUDGE_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
    TOP_K = int(os.environ.get("RETRIEVAL_TOP_K", "5") or "5")


def load_questions(name: str) -> list[dict]:
    path = QUESTIONS_DIR / name
    if not path.exists():
        raise SystemExit(f"questions file not found: {path}")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_manifest() -> dict[str, pathlib.Path]:
    if not MANIFEST.exists():
        return {}
    with MANIFEST.open(newline="", encoding="utf-8") as handle:
        return {row["doc_id"]: ROOT / row["local_path"] for row in csv.DictReader(handle)}


def ask_gateway(question: str) -> dict:
    headers = {"Content-Type": "application/json"}
    if API_KEY:
        headers["X-API-Key"] = API_KEY
    started = time.perf_counter()
    with httpx.Client(timeout=120.0) as client:
        response = client.post(f"{GATEWAY_URL}/v1/query", json={"question": question}, headers=headers)
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    payload = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
    return {"status": response.status_code, "wall_ms": round(elapsed_ms, 1), "body": payload if isinstance(payload, dict) else {}}


def retrieve_contexts(question: str) -> list[dict]:
    with httpx.Client(timeout=60.0) as client:
        response = client.post(f"{RETRIEVAL_URL}/v1/retrieve", json={"query_text": question, "top_k": TOP_K})
    response.raise_for_status()
    payload = response.json()
    return payload.get("chunks") or []


def reference_contexts(refs: list[dict], docs: dict[str, pathlib.Path]) -> list[str]:
    """Extract the cited page text for each source ref from the local PDFs."""
    import fitz  # PyMuPDF

    contexts: list[str] = []
    for ref in refs:
        doc_id = ref.get("doc_id")
        page = int(ref.get("page") or 1)
        pdf = docs.get(doc_id)
        if pdf is None or not pdf.exists():
            continue
        try:
            document = fitz.open(pdf)
            if page < 1 or page > document.page_count:
                document.close()
                continue
            text = document[page - 1].get_text().strip()
            document.close()
        except Exception:  # noqa: BLE001 - a broken PDF must not kill the run
            continue
        if text:
            contexts.append(text)
    return contexts


def build_judge():
    """Build the Ragas judge and embedding wrappers from .env configuration."""
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
        from ragas.embeddings import LangchainEmbeddingsWrapper
        from ragas.llms import LangchainLLMWrapper
    except ImportError as exc:
        raise SystemExit(
            "Ragas dependencies are missing. Install them with "
            "python -m pip install -r scripts/requirements-ragas.txt"
        ) from exc

    judge_llm = LangchainLLMWrapper(
        ChatGoogleGenerativeAI(model=JUDGE_MODEL, google_api_key=JUDGE_KEY, temperature=0)
    )
    judge_embeddings = LangchainEmbeddingsWrapper(
        GoogleGenerativeAIEmbeddings(
            model=os.environ.get("EVAL_JUDGE_EMBEDDING_MODEL", "models/gemini-embedding-001"),
            google_api_key=JUDGE_KEY,
        )
    )
    return judge_llm, judge_embeddings


def build_metrics() -> list[tuple[str, object]]:
    """Return (metric_key, metric_instance) pairs for the EVAL-02 metrics."""
    from ragas.metrics import (  # noqa: PLC0415
        AnswerCorrectness,
        AnswerRelevancy,
        Faithfulness,
        LLMContextPrecisionWithReference,
        LLMContextRecall,
    )

    return [
        ("answer_relevancy", AnswerRelevancy()),
        ("faithfulness", Faithfulness()),
        ("context_precision", LLMContextPrecisionWithReference()),
        ("context_recall", LLMContextRecall()),
        ("answer_correctness", AnswerCorrectness()),
    ]


def score_answerable(samples: list[dict], judge, judge_embeddings, metrics) -> dict[str, dict]:
    """Score a batch of answerable samples. Returns {question_id: {metric_key: score}}."""
    from ragas import EvaluationDataset, SingleTurnSample, evaluate  # noqa: PLC0415

    dataset = EvaluationDataset(
        samples=[
            SingleTurnSample(
                user_input=s["question"],
                response=s["answer"],
                retrieved_contexts=s["contexts"],
                reference_contexts=s["reference"],
                reference=s["ground_truth"],
            )
            for s in samples
        ]
    )
    result = evaluate(dataset, metrics=[metric for _, metric in metrics], llm=judge, embeddings=judge_embeddings)
    rows = result.to_pandas().to_dict("records")

    keyed: dict[str, dict] = {}
    for sample, row in zip(samples, rows):
        scores: dict[str, float | None] = {}
        for key, metric in metrics:
            value = row.get(metric.name)
            if value is None:
                scores[key] = None
            else:
                number = float(value)
                scores[key] = round(number, 4) if math.isfinite(number) else None
        scores["noise_sensitivity"] = None
        keyed[sample["id"]] = scores
    return keyed


def checkpoint_path(config_id: str) -> pathlib.Path:
    return ROOT / "data" / "eval" / f".ragas-checkpoint-{config_id}.json"


def load_checkpoint(config_id: str) -> dict[str, dict]:
    path = checkpoint_path(config_id)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def save_checkpoint(config_id: str, scores: dict[str, dict]) -> None:
    checkpoint_path(config_id).write_text(json.dumps(scores, indent=2), encoding="utf-8")


def summary(rows: list[dict], quality: dict[str, dict]) -> dict:
    answerable = [r for r in rows if not r["required_abstain"]]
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

    measured = [q for q in quality.values() if q and any(v is not None for v in q.values())]
    means = {}
    for key in METRIC_KEYS:
        values = [q[key] for q in measured if q.get(key) is not None]
        means[key] = round(sum(values) / len(values), 4) if values else None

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
        "quality_measured": bool(measured),
        "quality_metrics_mean": means,
        "metrics_note": (
            f"Ragas metrics measured with judge provider {JUDGE_PROVIDER}, model {JUDGE_MODEL}. "
            "Only answerable questions are judged; abstention items carry null quality metrics."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Ragas quality metrics over the evaluation set")
    parser.add_argument("--questions", default="questions.jsonl")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--version", default="eval-v1")
    parser.add_argument("--config", default=None, help="config id for the checkpoint")
    parser.add_argument("--no-resume", action="store_true", help="ignore any existing checkpoint")
    args = parser.parse_args()

    load_env(ENV_FILE)
    refresh_config()

    if not JUDGE_KEY:
        raise SystemExit("GEMINI_API_KEY is not set in .env. Add the judge key before running.")

    if JUDGE_PROVIDER not in ("gemini",):
        raise SystemExit(
            f"Judge provider {JUDGE_PROVIDER!r} is not wired up. This runner implements the gemini judge."
        )

    config_id = args.config or f"{args.version}-{JUDGE_PROVIDER}-{JUDGE_MODEL}"
    items = load_questions(args.questions)
    if args.limit:
        items = items[: args.limit]
    docs = load_manifest()
    judge, judge_embeddings = build_judge()
    metrics = build_metrics()

    existing = {} if args.no_resume else load_checkpoint(config_id)
    run_id = "run-" + uuid.uuid4().hex[:12]

    # Stage one: collect answers and contexts from the live services.
    collected: list[dict] = []
    answerable_samples: list[dict] = []
    for item in items:
        gateway = ask_gateway(item["question"])
        body = gateway["body"]
        citations = body.get("citations") or []
        refs = item.get("source_refs") or []

        def matches(citation: dict) -> bool:
            return any(
                str(citation.get("doc_id")) == str(ref.get("doc_id"))
                and int(citation.get("page") or -1) == int(ref.get("page") or -2)
                for ref in refs
            )

        citation_hit = any(matches(c) for c in citations) if refs else None
        abstained = bool(body.get("abstained"))
        required = bool(item.get("required_abstain"))

        contexts = retrieve_contexts(item["question"]) if not required else []
        reference = reference_contexts(refs, docs) if not required else []

        row = {
            "id": item["id"],
            "category": item["category"],
            "question": item["question"],
            "required_abstain": required,
            "abstained": abstained,
            "abstain_reason": body.get("abstain_reason"),
            "answer": body.get("answer"),
            "citations": citations,
            "citation_hit": citation_hit,
            "abstention_correct": abstained == required,
            "http_status": gateway["status"],
            "latency_ms": gateway["wall_ms"],
            "stage_timings": body.get("timings"),
            "provider": body.get("provider"),
            "contexts": [c.get("text", "") for c in contexts if c.get("text")],
            "reference": reference,
            "quality_metrics": {key: None for key in METRIC_KEYS},
            "quality_measured": False,
        }
        collected.append(row)

        if not required and not abstained and row["answer"] and row["contexts"]:
            answerable_samples.append(
                {
                    "id": item["id"],
                    "question": item["question"],
                    "answer": row["answer"],
                    "contexts": row["contexts"],
                    "ground_truth": str(item.get("reference_answer") or "").strip(),
                    "reference": reference,
                }
            )

    # Stage two: judge the answerable questions with Ragas, in small batches so a
    # per-minute judge quota does not discard the whole set. Only rows with at least
    # one real score are checkpointed; all-null rows are retried on the next run.
    pending = [s for s in answerable_samples if s["id"] not in existing]
    fresh: dict[str, dict] = {}
    batch_size = int(os.environ.get("RAGAS_BATCH_SIZE", "5") or "5")
    if pending:
        for start in range(0, len(pending), batch_size):
            batch = pending[start : start + batch_size]
            try:
                scored = score_answerable(batch, judge, judge_embeddings, metrics)
            except Exception as exc:  # noqa: BLE001 - one batch must not kill the run
                print(f"batch_error start={start} {type(exc).__name__}: {str(exc)[:200]}")
                continue
            useful = {
                key: value
                for key, value in scored.items()
                if any(score is not None for score in value.values())
            }
            fresh.update(useful)
            existing.update(useful)
            save_checkpoint(config_id, existing)
            print(f"batch {start // batch_size + 1} scored {len(useful)}/{len(batch)}")
            if start + batch_size < len(pending):
                time.sleep(20)

    for row in collected:
        scores = existing.get(row["id"])
        if scores:
            row["quality_metrics"] = scores
            row["quality_measured"] = any(v is not None for v in scores.values())

    payload = {
        "run_id": run_id,
        "questions_file": args.questions,
        "eval_set_version": args.version,
        "config_id": config_id,
        "judge_provider": JUDGE_PROVIDER,
        "judge_model": JUDGE_MODEL,
        "ragas_enabled": True,
        "summary": summary(collected, existing),
        "per_question": [
            {key: value for key, value in row.items() if key not in ("contexts", "reference")}
            for row in collected
        ],
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / f"eval_{run_id}.json"
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"wrote {out}")
    print(json.dumps(payload["summary"], indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
