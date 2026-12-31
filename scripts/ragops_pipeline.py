"""Change-driven RAGOps pipeline.

Detects manifest changes by SHA-256, runs only the selected pending stages, gates deployment on
the frozen evaluation, and records stage state so a failed run resumes at the failed stage.

Usage:
    python scripts/ragops_pipeline.py --plan
    python scripts/ragops_pipeline.py --steps ingest,evaluate
    python scripts/ragops_pipeline.py --gateway http://localhost:8080 --api-key KEY
    python scripts/ragops_pipeline.py --steps deploy --deploy-command "git pull && docker compose up -d --build"
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Sequence

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "data" / "manifest.csv"
DEFAULT_STATE = ROOT / ".ragops" / "state.json"
DEFAULT_STEPS = ("ingest", "evaluate", "deploy")
FINGERPRINT_VERSION = 1
REQUIRED_COLUMNS = ("doc_id", "url", "bank", "doc_type", "title", "sha256")

ManifestRow = dict[str, str]
ChangeHandler = Callable[["ChangeSet", Sequence[ManifestRow]], None]
EvaluateHandler = Callable[[str], Mapping[str, Any]]
DeployHandler = Callable[[str], str]
StateSaver = Callable[[dict[str, Any]], None]


@dataclass(frozen=True)
class ChangeSet:
    added: tuple[str, ...]
    updated: tuple[str, ...]
    removed: tuple[str, ...]
    unchanged: tuple[str, ...]

    @property
    def has_changes(self) -> bool:
        return bool(self.added or self.updated or self.removed)

    @property
    def to_ingest(self) -> tuple[str, ...]:
        return tuple(sorted((*self.added, *self.updated)))

    def as_dict(self) -> dict[str, list[str]]:
        return {
            "added": list(self.added),
            "updated": list(self.updated),
            "removed": list(self.removed),
            "unchanged": list(self.unchanged),
        }


class PipelineError(RuntimeError):
    """A stage failed and the pipeline should stop."""


def new_state() -> dict[str, Any]:
    return {
        "version": 1,
        "documents": {},
        "documents_fingerprint": None,
        "evaluated_fingerprint": None,
        "deployed_fingerprint": None,
    }


def load_state(path: pathlib.Path | str) -> dict[str, Any]:
    target = pathlib.Path(path)
    if not target.exists():
        return new_state()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PipelineError(f"state file is not valid JSON: {target}: {type(exc).__name__}") from exc
    if not isinstance(raw, dict):
        raise PipelineError(f"state file must contain a JSON object: {target}")
    state = new_state()
    state.update(raw)
    documents = state.get("documents")
    if not isinstance(documents, dict):
        state["documents"] = {}
    return state


def save_state(path: pathlib.Path | str, state: dict[str, Any]) -> None:
    target = pathlib.Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".tmp")
    temp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temp.replace(target)


def load_manifest_rows(path: pathlib.Path | str = DEFAULT_MANIFEST) -> list[ManifestRow]:
    target = pathlib.Path(path)
    if not target.exists():
        raise PipelineError(f"manifest not found: {target}")
    with target.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = [column for column in REQUIRED_COLUMNS if column not in (reader.fieldnames or [])]
        if missing:
            raise PipelineError(f"manifest missing columns: {', '.join(missing)}")
        rows: list[ManifestRow] = []
        seen: set[str] = set()
        for raw in reader:
            doc_id = str(raw.get("doc_id") or "").strip()
            if not doc_id:
                continue
            if doc_id in seen:
                raise PipelineError(f"duplicate manifest doc_id: {doc_id}")
            seen.add(doc_id)
            row = {key: str(value or "").strip() for key, value in raw.items()}
            row["sha256"] = row["sha256"].lower()
            rows.append(row)
    return rows


def manifest_fingerprint(rows: Sequence[ManifestRow]) -> str:
    digest = hashlib.sha256()
    digest.update(f"v{FINGERPRINT_VERSION}\n".encode("ascii"))
    for row in sorted(rows, key=lambda item: item["doc_id"]):
        digest.update(str(row["doc_id"]).encode("utf-8"))
        digest.update(b"\0")
        digest.update(str(row["sha256"]).lower().encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def detect_changes(rows: Sequence[ManifestRow], state: Mapping[str, Any]) -> ChangeSet:
    documents = state.get("documents") or {}
    existing: dict[str, str] = {}
    if isinstance(documents, Mapping):
        for doc_id, entry in documents.items():
            if isinstance(entry, Mapping):
                existing[str(doc_id)] = str(entry.get("sha256") or "").lower()
            else:
                existing[str(doc_id)] = str(entry).lower()
    current = {str(row["doc_id"]): str(row["sha256"]).lower() for row in rows}
    added = sorted(set(current) - set(existing))
    removed = sorted(set(existing) - set(current))
    updated = sorted(
        doc_id for doc_id in set(current) & set(existing) if current[doc_id] != existing[doc_id]
    )
    unchanged = sorted(
        doc_id for doc_id in set(current) & set(existing) if current[doc_id] == existing[doc_id]
    )
    return ChangeSet(
        added=tuple(added),
        updated=tuple(updated),
        removed=tuple(removed),
        unchanged=tuple(unchanged),
    )


def parse_steps(value: str | Sequence[str] | None) -> list[str]:
    if value is None:
        raw: list[str] = list(DEFAULT_STEPS)
    elif isinstance(value, str):
        raw = [item.strip().lower() for item in value.split(",") if item.strip()]
    else:
        raw = [str(item).strip().lower() for item in value if str(item).strip()]
    if not raw:
        raise PipelineError("at least one pipeline step is required")
    unknown = [item for item in raw if item not in DEFAULT_STEPS]
    if unknown:
        raise PipelineError(f"unknown pipeline step(s): {', '.join(unknown)}")
    unique = list(dict.fromkeys(raw))
    return [step for step in DEFAULT_STEPS if step in unique]


def select_steps(
    steps: Sequence[str] | str | None,
    state: Mapping[str, Any],
    fingerprint: str,
    *,
    force: bool = False,
) -> list[str]:
    selected = parse_steps(steps)
    if force:
        return selected
    pending: list[str] = []
    if "ingest" in selected and state.get("documents_fingerprint") != fingerprint:
        pending.append("ingest")
    if "evaluate" in selected and state.get("evaluated_fingerprint") != fingerprint:
        pending.append("evaluate")
    if "deploy" in selected and state.get("deployed_fingerprint") != fingerprint:
        pending.append("deploy")
    return pending


def check_gate(
    summary: Mapping[str, Any],
    min_citation_hit: float | None,
    min_abstention_accuracy: float | None,
) -> list[str]:
    failures: list[str] = []
    metrics = (
        ("citation_hit_rate", min_citation_hit),
        ("abstention_accuracy", min_abstention_accuracy),
    )
    for metric, threshold in metrics:
        if threshold is None:
            continue
        raw = summary.get(metric)
        if raw is None:
            failures.append(f"{metric} missing from evaluation summary")
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError):
            failures.append(f"{metric} is not numeric: {raw!r}")
            continue
        if value < threshold:
            failures.append(f"{metric} {value:.4f} below threshold {threshold:.4f}")
    return failures


def run_pipeline(
    rows: Sequence[ManifestRow],
    state: dict[str, Any],
    *,
    steps: Sequence[str] | str | None = None,
    force: bool = False,
    plan_only: bool = False,
    save_state: StateSaver | None = None,
    ingest: ChangeHandler | None = None,
    evaluate: EvaluateHandler | None = None,
    deploy: DeployHandler | None = None,
    min_citation_hit: float | None = 0.9,
    min_abstention_accuracy: float | None = 0.5,
) -> dict[str, Any]:
    selected = parse_steps(steps)
    fingerprint = manifest_fingerprint(rows)
    changes = detect_changes(rows, state)
    pending = select_steps(selected, state, fingerprint, force=force)
    base = {
        "fingerprint": fingerprint,
        "changes": changes.as_dict(),
        "steps": pending,
    }
    if plan_only:
        return {**base, "status": "plan"}
    if not pending:
        return {**base, "status": "unchanged"}

    saver = save_state or (lambda value: None)
    steps_run: list[str] = []
    evaluation_summary: dict[str, Any] | None = None
    deploy_status = "not_requested"
    effective_changes = changes
    if force:
        effective_changes = ChangeSet(
            added=tuple(sorted(str(row["doc_id"]) for row in rows)),
            updated=(),
            removed=changes.removed,
            unchanged=(),
        )

    for step in pending:
        if step == "ingest":
            if ingest is None:
                return {**base, "status": "failed", "steps_run": steps_run, "error": "ingest handler is not configured"}
            try:
                ingest(effective_changes, rows)
            except Exception as exc:  # noqa: BLE001 - CLI boundary reports the typed failure
                return {
                    **base,
                    "status": "failed",
                    "steps_run": steps_run,
                    "error": f"ingest failed: {type(exc).__name__}: {exc}",
                }
            state["documents"] = {
                str(row["doc_id"]): {"sha256": str(row["sha256"]).lower()} for row in rows
            }
            state["documents_fingerprint"] = fingerprint
            saver(state)
            steps_run.append(step)
        elif step == "evaluate":
            if evaluate is None:
                return {
                    **base,
                    "status": "failed",
                    "steps_run": steps_run,
                    "error": "evaluate handler is not configured",
                }
            try:
                evaluation_summary = dict(evaluate(fingerprint) or {})
            except Exception as exc:  # noqa: BLE001 - CLI boundary reports the typed failure
                return {
                    **base,
                    "status": "failed",
                    "steps_run": steps_run,
                    "error": f"evaluate failed: {type(exc).__name__}: {exc}",
                }
            failures = check_gate(evaluation_summary, min_citation_hit, min_abstention_accuracy)
            if failures:
                return {
                    **base,
                    "status": "failed",
                    "steps_run": steps_run,
                    "summary": evaluation_summary,
                    "error": "evaluation gate failed: " + "; ".join(failures),
                }
            state["evaluated_fingerprint"] = fingerprint
            saver(state)
            steps_run.append(step)
        elif step == "deploy":
            if state.get("evaluated_fingerprint") != fingerprint:
                return {
                    **base,
                    "status": "failed",
                    "steps_run": steps_run,
                    "error": "deploy requires successful evaluation for the current manifest fingerprint",
                }
            if deploy is None:
                deploy_status = "skipped"
                steps_run.append(step)
                continue
            try:
                deploy_status = deploy(fingerprint) or "succeeded"
            except Exception as exc:  # noqa: BLE001 - CLI boundary reports the typed failure
                return {
                    **base,
                    "status": "failed",
                    "steps_run": steps_run,
                    "error": f"deploy failed: {type(exc).__name__}: {exc}",
                }
            if deploy_status == "skipped":
                steps_run.append(step)
                continue
            state["deployed_fingerprint"] = fingerprint
            saver(state)
            steps_run.append(step)

    return {
        **base,
        "status": "succeeded",
        "steps_run": steps_run,
        "summary": evaluation_summary,
        "deploy_status": deploy_status,
    }


def _http_json(
    method: str,
    url: str,
    payload: Mapping[str, Any] | None = None,
    *,
    api_key: str = "",
    timeout: float = 60.0,
) -> tuple[int, dict[str, Any]]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    if api_key:
        request.add_header("X-API-Key", api_key)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read() or b"{}"
            return response.status, json.loads(raw or b"{}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(body) if body else {}
        except json.JSONDecodeError:
            parsed = {"raw": body}
        return exc.code, parsed


def make_ingest_handler(
    rows_by_id: Mapping[str, ManifestRow],
    *,
    gateway: str,
    api_key: str,
    timeout: float = 900.0,
    poll_interval: float = 3.0,
) -> ChangeHandler:
    gateway_url = gateway.rstrip("/")

    def handler(changes: ChangeSet, all_rows: Sequence[ManifestRow]) -> None:
        del all_rows
        for doc_id in changes.removed:
            encoded = urllib.parse.quote(doc_id, safe="")
            status, body = _http_json(
                "DELETE", f"{gateway_url}/v1/ingest/documents/{encoded}", api_key=api_key, timeout=60.0
            )
            if status not in (200, 204, 404):
                raise PipelineError(f"delete {doc_id} returned {status}: {body}")
            print(f"pruned {doc_id}")
        for doc_id in changes.to_ingest:
            row = rows_by_id.get(doc_id)
            if row is None:
                raise PipelineError(f"manifest row missing for changed doc_id: {doc_id}")
            payload = {
                "manifest_row_id": doc_id,
                "doc_id": doc_id,
                "url": row.get("url", ""),
                "bank": row.get("bank", ""),
                "doc_type": row.get("doc_type", ""),
                "title": row.get("title", ""),
                "sha256": row["sha256"],
            }
            status, body = _http_json("POST", f"{gateway_url}/v1/ingest", payload, api_key=api_key)
            if status not in (200, 202):
                raise PipelineError(f"ingest {doc_id} returned {status}: {body}")
            job_id = body.get("job_id")
            if not job_id:
                raise PipelineError(f"ingest {doc_id} returned no job_id: {body}")
            print(f"submitted {doc_id} job={job_id} duplicate={body.get('deduplicated')}")
            _wait_for_job(gateway_url, api_key, job_id, doc_id, timeout, poll_interval)

    return handler


def _wait_for_job(
    gateway_url: str,
    api_key: str,
    job_id: str,
    doc_id: str,
    timeout: float,
    poll_interval: float,
) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status, job = _http_json(
            "GET", f"{gateway_url}/v1/ingest/jobs/{job_id}", api_key=api_key, timeout=60.0
        )
        if status != 200:
            raise PipelineError(f"job {job_id} status returned {status}: {job}")
        state = job.get("status")
        if state == "succeeded":
            print(f"indexed {doc_id} chunks={job.get('chunks_indexed')}")
            return
        if state in ("partial", "failed"):
            raise PipelineError(f"job {job_id} for {doc_id} ended {state}: {job.get('errors')}")
        time.sleep(poll_interval)
    raise PipelineError(f"job {job_id} for {doc_id} timed out after {timeout:.0f}s")


def make_evaluation_handler(
    *,
    eval_url: str,
    questions_file: str,
    limit: int | None,
    version: str | None,
    api_key: str = "",
    timeout: float = 1800.0,
    poll_interval: float = 3.0,
) -> EvaluateHandler:
    base = eval_url.rstrip("/")

    def handler(fingerprint: str) -> Mapping[str, Any]:
        del fingerprint
        payload: dict[str, Any] = {"questions_file": questions_file}
        if limit is not None:
            payload["limit"] = limit
        if version:
            payload["eval_set_version"] = version
        status, started = _http_json(
            "POST",
            f"{base}/runs",
            payload,
            api_key=api_key,
            timeout=120.0,
        )
        if status not in (200, 202):
            raise PipelineError(f"evaluation start returned {status}: {started}")
        run_id = started.get("run_id")
        if not run_id:
            raise PipelineError(f"evaluation start returned no run_id: {started}")
        print(f"evaluation run {run_id} started")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            status, run = _http_json(
                "GET",
                f"{base}/runs/{run_id}",
                api_key=api_key,
                timeout=60.0,
            )
            if status != 200:
                raise PipelineError(f"evaluation run {run_id} returned {status}: {run}")
            state = run.get("status")
            if state == "succeeded":
                return run.get("summary") or {}
            if state == "failed":
                raise PipelineError(f"evaluation run {run_id} failed: {run.get('error')}")
            time.sleep(poll_interval)
        raise PipelineError(f"evaluation run {run_id} timed out after {timeout:.0f}s")

    return handler


def make_deploy_handler(command: str | None) -> DeployHandler | None:
    if not command or not command.strip():
        return None

    def handler(fingerprint: str) -> str:
        del fingerprint
        print(f"deploy command: {command}")
        completed = subprocess.run(command, cwd=ROOT, shell=True, check=False)
        if completed.returncode != 0:
            raise PipelineError(f"deploy command exited {completed.returncode}")
        return "succeeded"

    return handler


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the change-driven RAGOps pipeline")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--state", default=str(DEFAULT_STATE))
    parser.add_argument("--steps", default=",".join(DEFAULT_STEPS), help="comma list: ingest,evaluate,deploy")
    parser.add_argument("--force", action="store_true", help="run selected steps even when state is current")
    parser.add_argument("--plan", action="store_true", help="print changes and pending steps only")
    parser.add_argument("--gateway", default=os.environ.get("RAGOPS_GATEWAY_URL", "http://localhost:8080"))
    parser.add_argument("--api-key", default=os.environ.get("GATEWAY_API_KEY", ""))
    parser.add_argument("--eval-url", default=os.environ.get("RAGOPS_EVAL_URL", "http://localhost:8085/v1"))
    parser.add_argument("--questions", default=os.environ.get("RAGOPS_QUESTIONS", "questions.jsonl"))
    parser.add_argument("--eval-limit", type=int, default=None)
    parser.add_argument("--eval-version", default="eval-v1")
    parser.add_argument("--min-citation-hit", type=float, default=0.9)
    parser.add_argument("--min-abstention-accuracy", type=float, default=0.5)
    parser.add_argument("--timeout", type=float, default=900.0)
    parser.add_argument("--job-timeout", type=float, default=900.0)
    parser.add_argument("--eval-timeout", type=float, default=1800.0)
    parser.add_argument("--poll-interval", type=float, default=3.0)
    parser.add_argument("--deploy-command", default=os.environ.get("RAGOPS_DEPLOY_COMMAND", ""))
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    manifest_path = pathlib.Path(args.manifest)
    state_path = pathlib.Path(args.state)
    try:
        rows = load_manifest_rows(manifest_path)
        state = load_state(state_path)
        rows_by_id = {row["doc_id"]: row for row in rows}
        ingest_handler = None
        evaluate_handler = None
        deploy_handler = None
        if not args.plan:
            ingest_handler = make_ingest_handler(
                rows_by_id,
                gateway=args.gateway,
                api_key=args.api_key,
                timeout=args.job_timeout,
                poll_interval=args.poll_interval,
            )
            evaluate_handler = make_evaluation_handler(
                eval_url=args.eval_url,
                questions_file=args.questions,
                limit=args.eval_limit,
                version=args.eval_version,
                api_key=args.api_key,
                timeout=args.eval_timeout,
                poll_interval=args.poll_interval,
            )
            deploy_handler = make_deploy_handler(args.deploy_command)
        result = run_pipeline(
            rows,
            state,
            steps=args.steps,
            force=args.force,
            plan_only=args.plan,
            save_state=lambda value: save_state(state_path, value),
            ingest=ingest_handler,
            evaluate=evaluate_handler,
            deploy=deploy_handler,
            min_citation_hit=args.min_citation_hit,
            min_abstention_accuracy=args.min_abstention_accuracy,
        )
    except PipelineError as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, indent=2))
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("status") in ("plan", "unchanged", "succeeded") else 1


if __name__ == "__main__":
    sys.exit(main())
