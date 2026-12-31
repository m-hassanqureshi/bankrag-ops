"""Gateway query planner: fan-out tasks and strategy defaults."""

from __future__ import annotations

import importlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
APP_DIR = ROOT / "services" / "gateway" / "app"


def _planner():
    if str(APP_DIR) not in sys.path:
        sys.path.insert(0, str(APP_DIR))
    return importlib.import_module("planner")


def test_comparison_plan_fans_out_one_task_per_bank():
    planner = _planner()
    plan = planner.build_plan(
        "Compare HBL and UBL fee structures",
        top_k=10,
    )
    assert plan.comparison is True
    assert plan.banks == ("HBL", "UBL")
    assert [task.filters["bank"] for task in plan.tasks] == ["HBL", "UBL"]
    assert all(task.top_k == 5 for task in plan.tasks)


def test_explicit_bank_filter_prevents_fan_out():
    planner = _planner()
    plan = planner.build_plan(
        "Compare HBL and UBL fee structures",
        filters={"bank": "HBL"},
        top_k=10,
    )
    assert plan.banks == ("HBL",)
    assert len(plan.tasks) == 1
    assert plan.tasks[0].filters["bank"] == "HBL"


def test_plan_carries_strategy_and_rerank_defaults():
    planner = _planner()
    plan = planner.build_plan(
        "What is the HBL POS fee?",
        top_k=10,
        strategy=None,
        rerank=None,
        default_strategy="hybrid",
        default_rerank=True,
    )
    assert plan.strategy == "hybrid"
    assert plan.rerank is True
    assert len(plan.tasks) == 1
