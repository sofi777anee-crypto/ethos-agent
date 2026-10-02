from __future__ import annotations

from hermes_cli.web_routers import task_runtime
from hermes_cli.web_routers.execution_adapter import execute_task
from hermes_cli.web_routers.task_planner import compile_plan
from hermes_cli.web_routers.tool_registry import list_tools


def test_execution_adapter_runs_ready_steps_and_persists_evidence(tmp_path, monkeypatch):
    database = tmp_path / "tasks.sqlite3"
    monkeypatch.setattr(task_runtime, "_db_path", lambda: database)
    plan = compile_plan(
        goal="Run a deterministic plan",
        approval_required=True,
        steps=[
            {"key": "prepare", "tool": "runtime.echo", "input": {"value": 1}},
            {"key": "checkpoint", "depends_on": ["prepare"], "tool": "runtime.checkpoint", "input": {"checkpoint": "ready"}},
        ],
    )
    task_id = task_runtime.ensure_task(owner_id="local", source="planner", source_id="planner-job", kind="plan", title="Plan")
    task_runtime.plan_steps(task_id, plan["steps"])
    plan["approval_status"] = "approved"
    task_runtime.save_plan(task_id, plan)

    result = execute_task(task_id=task_id, owner_id="local")

    assert result["status"] == "completed"
    assert [step["step_key"] for step in result["steps"] if step["status"] == "completed"][:2] == ["prepare", "checkpoint"]
    assert result["steps"][0]["checkpoint"]["echoed"] is True
    assert result["steps"][1]["checkpoint"]["checkpoint"] == "ready"
    assert {tool["name"] for tool in list_tools()} >= {"runtime.echo", "runtime.checkpoint"}


def test_execution_adapter_repairs_failed_step_before_retry(tmp_path, monkeypatch):
    from hermes_cli.web_routers.tool_registry import ToolSpec, register_tool

    attempts = {"run": 0, "repair": 0}

    def fail_once(payload, context):
        attempts["run"] += 1
        if attempts["repair"] == 0:
            raise ValueError("synthetic verification failure")
        return {"verified": True}

    def repair(payload, context):
        attempts["repair"] += 1
        return {"repaired": True, "failure": payload.get("failure")}

    for spec in [
        ToolSpec("test.fail_once", "test", "test", False, False, fail_once),
        ToolSpec("test.repair", "test", "test", False, False, repair),
    ]:
        try:
            register_tool(spec)
        except ValueError:
            pass
    database = tmp_path / "tasks.sqlite3"
    monkeypatch.setattr(task_runtime, "_db_path", lambda: database)
    plan = compile_plan(goal="Repair a failed step", approval_required=True, steps=[{"key": "verify", "tool": "test.fail_once", "repair_tool": "test.repair", "max_attempts": 2}])
    task_id = task_runtime.ensure_task(owner_id="local", source="planner", source_id="repair-job", kind="plan", title="Repair")
    task_runtime.plan_steps(task_id, plan["steps"])
    plan["approval_status"] = "approved"
    task_runtime.save_plan(task_id, plan)

    result = execute_task(task_id=task_id, owner_id="local")

    assert result["status"] == "completed"
    assert attempts == {"run": 2, "repair": 1}
    assert any(event["event_type"] == "step_repaired" for event in result["events"])
