"""RAGOps change-driven pipeline helpers and orchestration."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import ragops_pipeline as pipeline  # noqa: E402


def _rows(*items: tuple[str, str]) -> list[dict[str, str]]:
    return [
        {
            "doc_id": doc_id,
            "sha256": sha,
            "url": f"https://example.test/{doc_id}.pdf",
            "bank": "HBL",
            "doc_type": "terms",
            "title": doc_id,
        }
        for doc_id, sha in items
    ]


def test_detect_changes_reports_added_updated_removed_and_unchanged():
    rows = _rows(("a", "1"), ("b", "2-new"), ("c", "3"))
    state = pipeline.new_state()
    state["documents"] = {"a": {"sha256": "1"}, "b": {"sha256": "2"}, "d": {"sha256": "4"}}

    changes = pipeline.detect_changes(rows, state)

    assert changes.added == ("c",)
    assert changes.updated == ("b",)
    assert changes.removed == ("d",)
    assert changes.unchanged == ("a",)
    assert changes.has_changes is True


def test_manifest_fingerprint_is_order_independent():
    first = _rows(("a", "1"), ("b", "2"))
    second = list(reversed(first))

    assert pipeline.manifest_fingerprint(first) == pipeline.manifest_fingerprint(second)
    assert pipeline.manifest_fingerprint(_rows(("a", "1"), ("b", "3"))) != pipeline.manifest_fingerprint(first)


def test_select_steps_runs_only_pending_stage_or_force():
    rows = _rows(("a", "1"))
    fingerprint = pipeline.manifest_fingerprint(rows)
    state = pipeline.new_state()
    state["documents"] = {"a": {"sha256": "1"}}
    state["documents_fingerprint"] = fingerprint

    assert pipeline.select_steps(["ingest", "evaluate", "deploy"], state, fingerprint, force=False) == [
        "evaluate",
        "deploy",
    ]

    state["evaluated_fingerprint"] = fingerprint
    assert pipeline.select_steps(["ingest", "evaluate", "deploy"], state, fingerprint, force=False) == [
        "deploy"
    ]

    state["deployed_fingerprint"] = fingerprint
    assert pipeline.select_steps(["ingest", "evaluate", "deploy"], state, fingerprint, force=False) == []

    assert pipeline.select_steps(["ingest", "evaluate"], state, fingerprint, force=True) == [
        "ingest",
        "evaluate",
    ]


def test_run_pipeline_runs_ordered_stages_and_persists_stage_state():
    rows = _rows(("a", "1"))
    state = pipeline.new_state()
    saved: list[dict] = []
    calls: list[str] = []

    def ingest(changes, all_rows):
        calls.append(f"ingest:{len(all_rows)}")

    def evaluate(fingerprint):
        calls.append("evaluate")
        return {"citation_hit_rate": 0.95, "abstention_accuracy": 0.8}

    def deploy(fingerprint):
        calls.append("deploy")
        return "succeeded"

    result = pipeline.run_pipeline(
        rows,
        state,
        save_state=saved.append,
        ingest=ingest,
        evaluate=evaluate,
        deploy=deploy,
        min_citation_hit=0.9,
        min_abstention_accuracy=0.5,
    )

    assert calls == ["ingest:1", "evaluate", "deploy"]
    assert result["status"] == "succeeded"
    assert saved
    assert state["documents"]["a"]["sha256"] == "1"
    assert state["evaluated_fingerprint"] == pipeline.manifest_fingerprint(rows)
    assert state["deployed_fingerprint"] == pipeline.manifest_fingerprint(rows)


def test_run_pipeline_blocks_deploy_when_gate_fails_and_resumes_at_evaluate():
    rows = _rows(("a", "1"))
    state = pipeline.new_state()
    saved: list[dict] = []
    calls: list[str] = []

    def ingest(changes, all_rows):
        calls.append("ingest")

    def evaluate_bad(fingerprint):
        calls.append("evaluate-bad")
        return {"citation_hit_rate": 0.5, "abstention_accuracy": 0.4}

    def deploy(fingerprint):
        calls.append("deploy")
        return "succeeded"

    result = pipeline.run_pipeline(
        rows,
        state,
        save_state=saved.append,
        ingest=ingest,
        evaluate=evaluate_bad,
        deploy=deploy,
        min_citation_hit=0.9,
        min_abstention_accuracy=0.5,
    )

    assert result["status"] == "failed"
    assert calls == ["ingest", "evaluate-bad"]
    assert "citation_hit_rate" in result["error"]
    assert state["documents"]["a"]["sha256"] == "1"
    assert state["evaluated_fingerprint"] is None

    calls.clear()
    result = pipeline.run_pipeline(
        rows,
        state,
        save_state=saved.append,
        ingest=ingest,
        evaluate=lambda fingerprint: (calls.append("evaluate-ok") or {"citation_hit_rate": 0.95, "abstention_accuracy": 0.8}),
        deploy=lambda fingerprint: (calls.append("deploy") or "succeeded"),
        min_citation_hit=0.9,
        min_abstention_accuracy=0.5,
    )
    assert result["status"] == "succeeded"
    assert calls == ["evaluate-ok", "deploy"]


def test_run_pipeline_skips_when_state_is_current():
    rows = _rows(("a", "1"))
    fingerprint = pipeline.manifest_fingerprint(rows)
    state = pipeline.new_state()
    state["documents"] = {"a": {"sha256": "1"}}
    state["documents_fingerprint"] = fingerprint
    state["evaluated_fingerprint"] = fingerprint
    state["deployed_fingerprint"] = fingerprint

    result = pipeline.run_pipeline(
        rows,
        state,
        save_state=lambda value: None,
        ingest=lambda changes, all_rows: (_ for _ in ()).throw(AssertionError("ingest should not run")),
        evaluate=lambda value: (_ for _ in ()).throw(AssertionError("evaluate should not run")),
        deploy=lambda value: (_ for _ in ()).throw(AssertionError("deploy should not run")),
    )

    assert result["status"] == "unchanged"
    assert result["steps"] == []


def test_plan_only_does_not_call_steps_or_save():
    rows = _rows(("a", "1"))
    state = pipeline.new_state()
    saved: list[dict] = []

    result = pipeline.run_pipeline(
        rows,
        state,
        plan_only=True,
        save_state=saved.append,
        ingest=lambda changes, all_rows: (_ for _ in ()).throw(AssertionError("ingest should not run")),
        evaluate=lambda value: (_ for _ in ()).throw(AssertionError("evaluate should not run")),
        deploy=lambda value: (_ for _ in ()).throw(AssertionError("deploy should not run")),
    )

    assert result["status"] == "plan"
    assert result["steps"] == ["ingest", "evaluate", "deploy"]
    assert saved == []


def test_deploy_skipped_does_not_advance_deployed_fingerprint():
    rows = _rows(("a", "1"))
    fingerprint = pipeline.manifest_fingerprint(rows)
    state = pipeline.new_state()
    state["documents"] = {"a": {"sha256": "1"}}
    state["documents_fingerprint"] = fingerprint
    state["evaluated_fingerprint"] = fingerprint

    result = pipeline.run_pipeline(
        rows,
        state,
        steps=["deploy"],
        save_state=lambda value: None,
        deploy=lambda value: "skipped",
    )

    assert result["status"] == "succeeded"
    assert state["deployed_fingerprint"] is None


def test_force_ingest_reingests_all_current_rows():
    rows = _rows(("a", "1"), ("b", "2"))
    fingerprint = pipeline.manifest_fingerprint(rows)
    state = pipeline.new_state()
    state["documents"] = {"a": {"sha256": "1"}, "b": {"sha256": "2"}}
    state["documents_fingerprint"] = fingerprint
    state["evaluated_fingerprint"] = fingerprint
    state["deployed_fingerprint"] = fingerprint
    seen: list[tuple[str, ...]] = []

    result = pipeline.run_pipeline(
        rows,
        state,
        steps=["ingest"],
        force=True,
        save_state=lambda value: None,
        ingest=lambda changes, all_rows: seen.append(changes.to_ingest),
    )

    assert result["status"] == "succeeded"
    assert seen == [("a", "b")]


def test_deploy_handler_runs_shell_command_and_checks_exit_code():
    ok = pipeline.make_deploy_handler(f'"{sys.executable}" -c "import sys; sys.exit(0)"')
    assert ok is not None
    assert ok("fp") == "succeeded"

    bad = pipeline.make_deploy_handler(f'"{sys.executable}" -c "import sys; sys.exit(3)"')
    assert bad is not None
    try:
        bad("fp")
    except pipeline.PipelineError as exc:
        assert "exited 3" in str(exc)
    else:
        raise AssertionError("deploy command failure must raise PipelineError")


def test_evaluation_handler_uses_eval_base_and_api_key(monkeypatch):
    calls: list[tuple[str, str, str]] = []

    def fake_http(method, url, payload=None, *, api_key="", timeout=60.0):
        calls.append((method, url, api_key))
        if method == "POST":
            return 202, {"run_id": "run-1"}
        return 200, {"status": "succeeded", "summary": {"citation_hit_rate": 0.9}}

    monkeypatch.setattr(pipeline, "_http_json", fake_http)
    handler = pipeline.make_evaluation_handler(
        eval_url="https://example.test/v1/evals",
        questions_file="questions.jsonl",
        limit=None,
        version="eval-v1",
        api_key="secret-key",
        poll_interval=0,
    )

    summary = handler("fingerprint")

    assert summary == {"citation_hit_rate": 0.9}
    assert calls == [
        ("POST", "https://example.test/v1/evals/runs", "secret-key"),
        ("GET", "https://example.test/v1/evals/runs/run-1", "secret-key"),
    ]


def test_state_round_trip(tmp_path: Path):
    path = tmp_path / "state.json"
    state = pipeline.new_state()
    state["documents"] = {"a": {"sha256": "1"}}
    pipeline.save_state(path, state)

    loaded = pipeline.load_state(path)
    assert loaded["documents"] == {"a": {"sha256": "1"}}
    assert json.loads(path.read_text(encoding="utf-8"))["version"] == 1
