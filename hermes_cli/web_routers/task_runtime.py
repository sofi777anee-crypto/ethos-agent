"""Generic durable task ledger for the web dashboard.

Website jobs remain the execution authority for now. This module provides the
shared task identity, lifecycle, events, evidence, and read API that future
execution adapters can reuse without coupling the dashboard to chat sessions.
"""
from __future__ import annotations

import json
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from hermes_cli.config import get_hermes_home
from hermes_cli.web_routers.task_planner import PlanValidationError, compile_plan

router = APIRouter()

_ACTIVE = {"queued", "planning", "executing", "waiting_approval", "verifying", "repairing", "paused", "stopping"}
_TERMINAL = {"completed", "failed", "cancelled", "timeout"}
_STATUS_MAP = {
    "queued": "queued",
    "running": "executing",
    "paused": "paused",
    "cancelling": "stopping",
    "succeeded": "completed",
    "failed": "failed",
    "cancelled": "cancelled",
}


def _db_path() -> Path:
    root = (get_hermes_home() / "tasks").resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root / "tasks.sqlite3"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(_db_path()), timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=10000")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY,
            owner_id TEXT NOT NULL,
            source TEXT NOT NULL,
            source_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            title TEXT NOT NULL,
            status TEXT NOT NULL,
            phase TEXT NOT NULL,
            progress INTEGER NOT NULL DEFAULT 0,
            error TEXT,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            last_event_at REAL,
            metadata TEXT
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_tasks_source ON tasks(source, source_id);
        CREATE INDEX IF NOT EXISTS idx_tasks_owner_updated ON tasks(owner_id, updated_at DESC);
        CREATE TABLE IF NOT EXISTS task_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            phase TEXT,
            message TEXT NOT NULL,
            details TEXT,
            created_at REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_task_events_task ON task_events(task_id, created_at, id);
        CREATE TABLE IF NOT EXISTS task_steps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL,
            step_key TEXT NOT NULL,
            position INTEGER NOT NULL,
            title TEXT NOT NULL,
            status TEXT NOT NULL,
            phase TEXT NOT NULL,
            progress INTEGER NOT NULL DEFAULT 0,
            error TEXT,
            evidence TEXT,
            depends_on TEXT,
            attempt INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 2,
            completion_contract TEXT,
            checkpoint TEXT,
            tool_name TEXT NOT NULL DEFAULT 'runtime.checkpoint',
            input_json TEXT,
            repair_tool TEXT,
            repair_input_json TEXT,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            UNIQUE(task_id, step_key)
        );
        CREATE INDEX IF NOT EXISTS idx_task_steps_task ON task_steps(task_id, position);
        CREATE TABLE IF NOT EXISTS task_plans (
            task_id TEXT PRIMARY KEY,
            goal TEXT NOT NULL,
            version INTEGER NOT NULL,
            plan_json TEXT NOT NULL,
            approval_required INTEGER NOT NULL DEFAULT 1,
            approval_status TEXT NOT NULL DEFAULT 'pending',
            approved_by TEXT,
            approved_at REAL,
            updated_at REAL NOT NULL
        );
        """
    )
    columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(task_steps)").fetchall()}
    for name, definition in {
        "depends_on": "TEXT",
        "attempt": "INTEGER NOT NULL DEFAULT 0",
        "max_attempts": "INTEGER NOT NULL DEFAULT 2",
        "completion_contract": "TEXT",
        "checkpoint": "TEXT",
        "tool_name": "TEXT NOT NULL DEFAULT 'runtime.checkpoint'",
        "input_json": "TEXT",
        "repair_tool": "TEXT",
        "repair_input_json": "TEXT",
    }.items():
        if name not in columns:
            conn.execute(f"ALTER TABLE task_steps ADD COLUMN {name} {definition}")
    return conn


def _owner_id(request: Request) -> str:
    session = getattr(request.state, "session", None)
    return str(getattr(session, "user_id", "") or "").strip() or "local"


def _json(value: Any) -> str | None:
    return json.dumps(value, ensure_ascii=False) if value is not None else None


def _decode(row: sqlite3.Row) -> dict[str, Any]:
    result = dict(row)
    try:
        result["metadata"] = json.loads(result["metadata"]) if result.get("metadata") else {}
    except (TypeError, ValueError):
        result["metadata"] = {}
    result["is_active"] = result["status"] in _ACTIVE
    result["is_terminal"] = result["status"] in _TERMINAL
    return result


def _get_by_id(conn: sqlite3.Connection, task_id: str, owner_id: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM tasks WHERE id = ? AND owner_id = ?", (task_id, owner_id)).fetchone()


def ensure_task(*, owner_id: str, source: str, source_id: str, kind: str, title: str, metadata: dict[str, Any] | None = None) -> str:
    """Create or update the generic identity for a source execution."""
    now = time.time()
    with _connect() as conn:
        existing = conn.execute("SELECT id FROM tasks WHERE source = ? AND source_id = ?", (source, source_id)).fetchone()
        if existing:
            conn.execute("UPDATE tasks SET owner_id = ?, kind = ?, title = ?, updated_at = ?, metadata = COALESCE(?, metadata) WHERE id = ?", (owner_id, kind[:120], title[:240], now, _json(metadata), existing["id"]))
            return str(existing["id"])
        task_id = uuid.uuid4().hex
        conn.execute("INSERT INTO tasks (id, owner_id, source, source_id, kind, title, status, phase, progress, created_at, updated_at, metadata) VALUES (?, ?, ?, ?, ?, ?, 'queued', 'queued', 0, ?, ?, ?)", (task_id, owner_id, source[:80], source_id[:160], kind[:120], title[:240], now, now, _json(metadata)))
        return task_id


def plan_steps(task_id: str, steps: list[dict[str, Any]]) -> None:
    """Persist an idempotent execution graph for a task."""
    now = time.time()
    with _connect() as conn:
        for position, spec in enumerate(steps):
            key = str(spec.get("key") or spec.get("step_key") or f"step-{position + 1}").strip()[:100]
            title = str(spec.get("title") or key.replace("_", " ").title()).strip()[:240]
            depends_on = [str(item)[:100] for item in (spec.get("depends_on") or [])]
            contract = spec.get("completion_contract") or spec.get("contract") or {}
            conn.execute(
                "INSERT INTO task_steps (task_id, step_key, position, title, status, phase, progress, depends_on, max_attempts, completion_contract, tool_name, input_json, repair_tool, repair_input_json, created_at, updated_at) VALUES (?, ?, ?, ?, 'pending', ?, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(task_id, step_key) DO UPDATE SET title = excluded.title, position = excluded.position, depends_on = excluded.depends_on, max_attempts = excluded.max_attempts, completion_contract = excluded.completion_contract, tool_name = excluded.tool_name, input_json = excluded.input_json, repair_tool = excluded.repair_tool, repair_input_json = excluded.repair_input_json, updated_at = excluded.updated_at",
                (task_id, key, position, title, key, _json(depends_on), max(1, min(int(spec.get("max_attempts", 2)), 5)), _json(contract), str(spec.get("tool") or "runtime.checkpoint")[:120], _json(spec.get("input") if isinstance(spec.get("input"), dict) else {}), str(spec.get("repair_tool") or "").strip()[:120] or None, _json(spec.get("repair_input") if isinstance(spec.get("repair_input"), dict) else {}), now, now),
            )


def save_plan(task_id: str, plan: dict[str, Any]) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO task_plans (task_id, goal, version, plan_json, approval_required, approval_status, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(task_id) DO UPDATE SET goal = excluded.goal, version = excluded.version, plan_json = excluded.plan_json, approval_required = excluded.approval_required, approval_status = excluded.approval_status, updated_at = excluded.updated_at",
            (task_id, plan["goal"], int(plan["version"]), _json(plan), int(bool(plan["approval_required"])), plan["approval_status"], time.time()),
        )


def _plan(conn: sqlite3.Connection, task_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM task_plans WHERE task_id = ?", (task_id,)).fetchone()
    if not row:
        return None
    try:
        plan = json.loads(row["plan_json"])
    except (TypeError, ValueError):
        plan = {}
    plan.update({"approval_required": bool(row["approval_required"]), "approval_status": row["approval_status"], "approved_by": row["approved_by"], "approved_at": row["approved_at"]})
    return plan


def sync_source(*, source: str, source_id: str, owner_id: str, status: str, phase: str | None = None, progress: int | None = None, error: str | None = None, metadata: dict[str, Any] | None = None) -> None:
    """Mirror a source job state without making the source queue depend on this store."""
    normalized = _STATUS_MAP.get(status, status if status in _ACTIVE | _TERMINAL else "executing")
    now = time.time()
    with _connect() as conn:
        row = conn.execute("SELECT id FROM tasks WHERE source = ? AND source_id = ?", (source, source_id)).fetchone()
        if not row:
            task_id = ensure_task(owner_id=owner_id, source=source, source_id=source_id, kind=source, title=f"{source} task")
        else:
            task_id = str(row["id"])
        conn.execute("UPDATE tasks SET owner_id = ?, status = ?, phase = ?, progress = COALESCE(?, progress), error = ?, updated_at = ?, last_event_at = ?, metadata = COALESCE(?, metadata) WHERE id = ?", (owner_id, normalized, (phase or normalized)[:80], progress, error, now, now, _json(metadata), task_id))


def record_event(*, source: str, source_id: str, owner_id: str, event_type: str, message: str, phase: str | None = None, details: dict[str, Any] | None = None) -> None:
    with _connect() as conn:
        row = conn.execute("SELECT id FROM tasks WHERE source = ? AND source_id = ? AND owner_id = ?", (source, source_id, owner_id)).fetchone()
        if not row:
            task_id = ensure_task(owner_id=owner_id, source=source, source_id=source_id, kind=source, title=f"{source} task")
        else:
            task_id = str(row["id"])
        now = time.time()
        conn.execute("INSERT INTO task_events (task_id, event_type, phase, message, details, created_at) VALUES (?, ?, ?, ?, ?, ?)", (task_id, event_type[:100], phase[:80] if phase else None, message[:2000], _json(details), now))
        conn.execute("UPDATE tasks SET phase = COALESCE(?, phase), last_event_at = ?, updated_at = ? WHERE id = ?", (phase[:80] if phase else None, now, now, task_id))
        _sync_step(conn, task_id, phase or event_type, message, details, now)


def _events(conn: sqlite3.Connection, task_id: str, limit: int) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT id, task_id, event_type, phase, message, details, created_at FROM task_events WHERE task_id = ? ORDER BY created_at, id LIMIT ?", (task_id, max(1, min(limit, 500)))).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        try:
            item["details"] = json.loads(item["details"]) if item["details"] else None
        except (TypeError, ValueError):
            item["details"] = None
        result.append(item)
    return result


def _steps(conn: sqlite3.Connection, task_id: str) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM task_steps WHERE task_id = ? ORDER BY position, id", (task_id,)).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        for field in ("evidence", "depends_on", "completion_contract", "checkpoint", "input_json", "repair_input_json"):
            try:
                item[field] = json.loads(item[field]) if item[field] else None
            except (TypeError, ValueError):
                item[field] = None
        result.append(item)
    return result


def update_step(*, task_id: str, step_key: str, status: str, progress: int = 0, evidence: dict[str, Any] | None = None, error: str | None = None, checkpoint: dict[str, Any] | None = None) -> None:
    if status not in {"pending", "running", "paused", "completed", "failed"}:
        raise ValueError(f"Invalid step status: {status}")
    now = time.time()
    with _connect() as conn:
        conn.execute("UPDATE task_steps SET status = ?, progress = ?, error = ?, evidence = COALESCE(?, evidence), checkpoint = COALESCE(?, checkpoint), attempt = attempt + ?, updated_at = ? WHERE task_id = ? AND step_key = ?", (status, max(0, min(progress, 100)), error, _json(evidence), _json(checkpoint), 1 if status in {"running", "failed"} else 0, now, task_id, step_key))


def task_state(*, task_id: str, owner_id: str) -> dict[str, Any] | None:
    with _connect() as conn:
        row = _get_by_id(conn, task_id, owner_id)
        if not row:
            return None
        return {**_decode(row), "plan": _plan(conn, task_id), "steps": _steps(conn, task_id), "events": _events(conn, task_id, 500)}


def _sync_step(conn: sqlite3.Connection, task_id: str, phase: str, message: str, details: dict[str, Any] | None, now: float) -> None:
    key = (phase or "executing").strip().lower().replace(" ", "_")[:100] or "executing"
    row = conn.execute("SELECT id, position, status FROM task_steps WHERE task_id = ? AND step_key = ?", (task_id, key)).fetchone()
    position = int(row["position"]) if row else int(conn.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM task_steps WHERE task_id = ?", (task_id,)).fetchone()[0])
    terminal = key in {"completed", "succeeded", "published", "preview_ready"}
    failed = key in {"failed", "timeout", "timed_out", "cancelled"}
    paused = key in {"paused", "stopping", "cancelling"}
    status = "completed" if terminal else "failed" if failed else "paused" if paused else "pending" if key == "queued" else "running"
    progress = 100 if terminal else 0
    title = message[:240] or key.replace("_", " ").title()
    evidence = _json(details)
    if row:
        if row["status"] == "completed" and status not in {"failed", "paused"}:
            status = "completed"
            progress = 100
        conn.execute("UPDATE task_steps SET title = ?, status = ?, phase = ?, progress = ?, error = ?, evidence = COALESCE(?, evidence), attempt = attempt + ?, checkpoint = COALESCE(?, checkpoint), updated_at = ? WHERE id = ?", (title, status, key, progress, message[:2000] if failed else None, evidence, 1 if status in {"running", "failed"} else 0, evidence if terminal else None, now, row["id"]))
    else:
        conn.execute("INSERT INTO task_steps (task_id, step_key, position, title, status, phase, progress, error, evidence, checkpoint, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (task_id, key, position, title, status, key, progress, message[:2000] if failed else None, evidence, evidence if terminal else None, now, now))


@router.get("/api/tasks")
async def list_tasks(request: Request, status: str | None = None, limit: int = 100) -> dict[str, Any]:
    owner = _owner_id(request)
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM tasks WHERE owner_id = ?" + (" AND status = ?" if status else "") + " ORDER BY updated_at DESC LIMIT ?", (owner, status, max(1, min(limit, 200))) if status else (owner, max(1, min(limit, 200)))).fetchall()
    return {"tasks": [_decode(row) for row in rows]}


@router.get("/api/tasks/{task_id}")
async def get_task(request: Request, task_id: str) -> dict[str, Any]:
    with _connect() as conn:
        row = _get_by_id(conn, task_id, _owner_id(request))
        if not row:
            raise HTTPException(404, "Task not found")
        result = _decode(row)
        result["events"] = _events(conn, task_id, 200)
        result["steps"] = _steps(conn, task_id)
        result["plan"] = _plan(conn, task_id)
        return result


@router.get("/api/tasks/{task_id}/events")
async def get_task_events(request: Request, task_id: str, limit: int = 200) -> dict[str, Any]:
    with _connect() as conn:
        if not _get_by_id(conn, task_id, _owner_id(request)):
            raise HTTPException(404, "Task not found")
        return {"task_id": task_id, "events": _events(conn, task_id, limit)}


@router.post("/api/tasks/plan")
async def create_planned_task(request: Request) -> dict[str, Any]:
    try:
        payload = await request.json()
        if not isinstance(payload, dict):
            raise ValueError("Plan payload must be an object")
        plan = compile_plan(goal=payload.get("goal", ""), steps=payload.get("steps", []), approval_required=payload.get("approval_required", True))
    except PlanValidationError as exc:
        raise HTTPException(422, str(exc)) from exc
    except (TypeError, ValueError) as exc:
        raise HTTPException(400, "Invalid plan payload") from exc
    owner = _owner_id(request)
    source_id = uuid.uuid4().hex
    task_id = ensure_task(owner_id=owner, source="planner", source_id=source_id, kind=str(payload.get("kind") or "planned_task"), title=str(payload.get("title") or plan["goal"][:240]), metadata={"planner": "deterministic", "plan_hash": plan["plan_hash"]})
    plan_steps(task_id, plan["steps"])
    save_plan(task_id, plan)
    record_event(source="planner", source_id=source_id, owner_id=owner, event_type="plan_compiled", phase="planning", message="Execution plan compiled", details={"plan_hash": plan["plan_hash"], "step_count": len(plan["steps"])})
    sync_source(source="planner", source_id=source_id, owner_id=owner, status="waiting_approval" if plan["approval_required"] else "planning", phase="waiting_approval" if plan["approval_required"] else "planning")
    with _connect() as conn:
        row = _get_by_id(conn, task_id, owner)
        assert row is not None
        return {**_decode(row), "plan": _plan(conn, task_id), "steps": _steps(conn, task_id), "events": _events(conn, task_id, 200)}


async def _decide_plan(request: Request, task_id: str, decision: str) -> dict[str, Any]:
    owner = _owner_id(request)
    with _connect() as conn:
        row = _get_by_id(conn, task_id, owner)
        plan = _plan(conn, task_id)
    if not row or not plan:
        raise HTTPException(404, "Planned task not found")
    if plan["approval_status"] != "pending":
        raise HTTPException(409, "Plan has already been decided")
    source_id = str(row["source_id"])
    now = time.time()
    status = "planning" if decision == "approved" else "cancelled"
    phase = "planning" if decision == "approved" else "cancelled"
    with _connect() as conn:
        conn.execute("UPDATE task_plans SET approval_status = ?, approved_by = ?, approved_at = ?, updated_at = ? WHERE task_id = ?", (decision, owner, now, now, task_id))
    sync_source(source="planner", source_id=source_id, owner_id=owner, status=status, phase=phase, error=None if decision == "approved" else "Plan rejected")
    record_event(source="planner", source_id=source_id, owner_id=owner, event_type=f"plan_{decision}", phase=phase, message=f"Plan {decision}", details={"approved_by": owner})
    with _connect() as conn:
        latest = _get_by_id(conn, task_id, owner)
        assert latest is not None
        return {**_decode(latest), "plan": _plan(conn, task_id), "steps": _steps(conn, task_id), "events": _events(conn, task_id, 200)}


@router.post("/api/tasks/{task_id}/approve")
async def approve_plan(request: Request, task_id: str) -> dict[str, Any]:
    return await _decide_plan(request, task_id, "approved")


@router.post("/api/tasks/{task_id}/reject")
async def reject_plan(request: Request, task_id: str) -> dict[str, Any]:
    return await _decide_plan(request, task_id, "rejected")


@router.get("/api/tools")
async def list_registered_tools() -> dict[str, Any]:
    from hermes_cli.web_routers.tool_registry import list_tools

    return {"tools": list_tools()}


@router.get("/api/tool-packs")
async def list_registered_tool_packs() -> dict[str, Any]:
    from hermes_cli.web_routers.tool_registry import list_tool_packs

    return {"packs": list_tool_packs()}


@router.get("/api/tools/discover")
async def discover_registered_tools(request: Request) -> dict[str, Any]:
    from hermes_cli.web_routers.tool_registry import discover_tools

    packs = [value for value in request.query_params.getlist("pack") if value]
    allow_mutations = request.query_params.get("allow_mutations", "false").lower() in {"1", "true", "yes"}
    return {"tools": discover_tools(request.query_params.get("query", ""), packs=packs, allow_mutations=allow_mutations, limit=int(request.query_params.get("limit", "20")))}


@router.post("/api/tasks/{task_id}/execute")
async def execute_planned_task(request: Request, task_id: str) -> dict[str, Any]:
    from hermes_cli.web_routers.execution_adapter import ExecutionError, execute_task

    try:
        return execute_task(task_id=task_id, owner_id=_owner_id(request))
    except ExecutionError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/api/tasks/{task_id}/{action}")
async def control_task(request: Request, task_id: str, action: str) -> dict[str, Any]:
    """Dispatch safe lifecycle controls to the source execution queue."""
    if action not in {"pause", "resume", "cancel"}:
        raise HTTPException(400, "Unsupported task action")
    with _connect() as conn:
        row = _get_by_id(conn, task_id, _owner_id(request))
    if not row:
        raise HTTPException(404, "Task not found")
    if row["source"] != "website":
        raise HTTPException(409, "This task source does not expose lifecycle controls yet")
    from hermes_cli.web_routers import website_job_queue

    job = website_job_queue.get(str(row["source_id"]))
    if job is None or job.owner_id != _owner_id(request):
        raise HTTPException(404, "Source task not found")
    result = {"pause": website_job_queue.pause, "resume": website_job_queue.resume, "cancel": website_job_queue.cancel}[action](job.id)
    if result is None:
        raise HTTPException(409, "Task cannot be controlled in its current state")
    expected = {"pause": {"paused"}, "resume": {"queued", "running"}, "cancel": {"cancelled", "cancelling"}}[action]
    if result.status not in expected:
        raise HTTPException(409, "Task cannot be controlled in its current state")
    with _connect() as conn:
        latest = _get_by_id(conn, task_id, _owner_id(request))
        assert latest is not None
        return {**_decode(latest), "plan": _plan(conn, task_id), "steps": _steps(conn, task_id), "events": _events(conn, task_id, 200)}


__all__ = ["ensure_task", "plan_steps", "record_event", "router", "save_plan", "sync_source"]
