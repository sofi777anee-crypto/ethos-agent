"""Plan execution adapter for approved web tasks."""
from __future__ import annotations

from typing import Any

from hermes_cli.web_routers import task_runtime
from hermes_cli.web_routers.tool_registry import execute_tool


class ExecutionError(RuntimeError):
    pass


def _completed_keys(steps: list[dict[str, Any]]) -> set[str]:
    return {str(step["step_key"]) for step in steps if step["status"] == "completed"}


def execute_task(*, task_id: str, owner_id: str) -> dict[str, Any]:
    """Execute every ready step once, stopping on the first failed contract."""
    state = task_runtime.task_state(task_id=task_id, owner_id=owner_id)
    if not state:
        raise ExecutionError("Task not found")
    plan = state.get("plan")
    if not plan:
        raise ExecutionError("Task has no compiled plan")
    if plan.get("approval_required") and plan.get("approval_status") != "approved":
        raise ExecutionError("Plan approval is required before execution")

    task_runtime.sync_source(source=state["source"], source_id=state["source_id"], owner_id=owner_id, status="running", phase="executing")
    task_runtime.record_event(source=state["source"], source_id=state["source_id"], owner_id=owner_id, event_type="execution_started", phase="executing", message="Execution adapter started", details={"plan_hash": plan.get("plan_hash")})

    max_iterations = max(1, sum(max(1, int(step.get("max_attempts") or 1)) + 1 for step in state["steps"]))
    for _ in range(max_iterations):
        state = task_runtime.task_state(task_id=task_id, owner_id=owner_id)
        assert state is not None
        steps = state["steps"]
        pending = [step for step in steps if step["status"] == "pending"]
        if not pending:
            task_runtime.sync_source(source=state["source"], source_id=state["source_id"], owner_id=owner_id, status="succeeded", phase="completed", progress=100)
            task_runtime.record_event(source=state["source"], source_id=state["source_id"], owner_id=owner_id, event_type="execution_completed", phase="completed", message="Execution adapter completed the plan", details={"plan_hash": plan.get("plan_hash")})
            return task_runtime.task_state(task_id=task_id, owner_id=owner_id) or state

        completed = _completed_keys(steps)
        ready = [step for step in pending if set(step.get("depends_on") or []) <= completed]
        if not ready:
            message = "No executable step remains; dependency graph is blocked"
            task_runtime.sync_source(source=state["source"], source_id=state["source_id"], owner_id=owner_id, status="failed", phase="failed", error=message)
            raise ExecutionError(message)

        for step in ready:
            key = str(step["step_key"])
            task_runtime.update_step(task_id=task_id, step_key=key, status="running", progress=0)
            task_runtime.record_event(source=state["source"], source_id=state["source_id"], owner_id=owner_id, event_type="step_started", phase=key, message=f"Started step: {key}", details={"tool": step.get("tool_name")})
            try:
                evidence = execute_tool(str(step.get("tool_name") or "runtime.checkpoint"), step.get("input_json") if isinstance(step.get("input_json"), dict) else {}, {"task_id": task_id, "owner_id": owner_id, "step_key": key, "plan_hash": plan.get("plan_hash")}, approved=plan.get("approval_status") in {"approved", "not_required"})
                task_runtime.update_step(task_id=task_id, step_key=key, status="completed", progress=100, evidence=evidence, checkpoint=evidence)
                task_runtime.record_event(source=state["source"], source_id=state["source_id"], owner_id=owner_id, event_type="step_completed", phase=key, message=f"Completed step: {key}", details=evidence)
            except Exception as exc:
                message = str(exc)[:2000]
                attempt_number = int(step.get("attempt") or 0) + 1
                repair_tool = str(step.get("repair_tool") or "").strip()
                max_attempts = max(1, int(step.get("max_attempts") or 1))
                if repair_tool and attempt_number < max_attempts:
                    try:
                        repair_input = step.get("repair_input_json") if isinstance(step.get("repair_input_json"), dict) else {}
                        repair_input = {**repair_input, "failure": message, "step_key": key}
                        repair_evidence = execute_tool(
                            repair_tool,
                            repair_input,
                            {"task_id": task_id, "owner_id": owner_id, "step_key": key, "plan_hash": plan.get("plan_hash")},
                            approved=plan.get("approval_status") in {"approved", "not_required"},
                        )
                        task_runtime.update_step(task_id=task_id, step_key=key, status="pending", progress=0, evidence={"repair": repair_evidence})
                        task_runtime.record_event(source=state["source"], source_id=state["source_id"], owner_id=owner_id, event_type="step_repaired", phase=key, message=f"Repair completed; retrying step: {key}", details=repair_evidence)
                        task_runtime.update_step(task_id=task_id, step_key=key, status="pending", progress=0, evidence={"repair": repair_evidence})
                        break
                    except Exception as repair_exc:
                        message = f"{message}; repair failed: {str(repair_exc)[:1200]}"
                task_runtime.update_step(task_id=task_id, step_key=key, status="failed", error=message, evidence={"error": message})
                task_runtime.sync_source(source=state["source"], source_id=state["source_id"], owner_id=owner_id, status="failed", phase="failed", error=message)
                task_runtime.record_event(source=state["source"], source_id=state["source_id"], owner_id=owner_id, event_type="step_failed", phase=key, message=message, details={"tool": step.get("tool_name")})
                raise ExecutionError(message) from exc

    raise ExecutionError("Execution exceeded its bounded iteration limit")


__all__ = ["ExecutionError", "execute_task"]
