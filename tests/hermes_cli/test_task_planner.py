from __future__ import annotations

import pytest

from hermes_cli.web_routers.task_planner import PlanValidationError, compile_plan, topological_order


def test_compile_plan_returns_stable_topological_order_and_hash():
    plan = compile_plan(
        goal="Build and verify a website",
        steps=[
            {"key": "verify", "depends_on": ["build"], "contract": {"browser": "passed"}},
            {"key": "build", "depends_on": ["prepare"]},
            {"key": "prepare"},
        ],
    )

    assert plan["order"] == ["prepare", "build", "verify"]
    assert [step["position"] for step in plan["steps"]] == [0, 1, 2]
    assert plan["approval_required"] is True
    assert len(plan["plan_hash"]) == 64


def test_planner_rejects_unknown_dependencies_and_cycles():
    with pytest.raises(PlanValidationError, match="Unknown dependency"):
        compile_plan(goal="x", steps=[{"key": "build", "depends_on": ["missing"]}])

    with pytest.raises(PlanValidationError, match="Circular dependency"):
        topological_order([
            {"key": "a", "depends_on": ["b"]},
            {"key": "b", "depends_on": ["a"]},
        ])
