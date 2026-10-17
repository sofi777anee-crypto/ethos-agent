"""Durable website job queue backed by SQLite.

The callback remains process-local, but job identity and lifecycle state survive
worker restarts. Website project recovery rebinds persisted work to a new callback
when the process starts again.
"""
from __future__ import annotations

import json
import os
import queue
import sqlite3
import threading
import time
import uuid
from contextvars import copy_context
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ethos_cli.web_routers import task_runtime
from ethos_cli.dashboard_auth.user_home import user_home_scope

_LEASE_SECONDS = 60.0
_HEARTBEAT_SECONDS = 5.0
_TERMINAL = {"succeeded", "failed", "cancelled"}

_pending: queue.Queue[tuple["Job", Callable[[threading.Event], None]]] = queue.Queue()
_lock = threading.RLock()
_events: dict[str, threading.Event] = {}
_project_locks: dict[str, threading.Lock] = {}
_started = False
_initialized: set[str] = set()


@dataclass
class Job:
    id: str
    project_id: str
    owner_id: str
    kind: str
    status: str = "queued"
    error: str | None = None
    created_at: float = 0.0
    updated_at: float = 0.0
    heartbeat_at: float | None = None
    lease_until: float | None = None
    pause_requested: bool = False
    cancel_requested: bool = False
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "project_id": self.project_id,
            "owner_id": self.owner_id,
            "kind": self.kind,
            "status": self.status,
            "error": self.error,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "heartbeat_at": self.heartbeat_at,
            "lease_until": self.lease_until,
            "pause_requested": self.pause_requested,
            "cancel_requested": self.cancel_requested,
        }


def _db_path() -> Path:
    from ethos_cli.config import get_ethos_home

    root = (get_ethos_home() / "website-projects").resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root / "jobs.sqlite3"


def _connect() -> sqlite3.Connection:
    path = _db_path()
    key = str(path)
    conn = sqlite3.connect(str(path), timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=10000")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    with _lock:
        if key not in _initialized:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS website_jobs (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    owner_id TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    status TEXT NOT NULL,
                    error TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    heartbeat_at REAL,
                    lease_until REAL,
                    pause_requested INTEGER NOT NULL DEFAULT 0,
                    cancel_requested INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_website_jobs_project
                    ON website_jobs(project_id, owner_id, created_at);
                CREATE TABLE IF NOT EXISTS website_job_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    phase TEXT,
                    message TEXT NOT NULL,
                    details TEXT,
                    created_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_website_job_events_job
                    ON website_job_events(job_id, created_at, id);
                """
            )
            _initialized.add(key)
    return conn


def _row_to_job(row: sqlite3.Row) -> Job:
    with _lock:
        event = _events.setdefault(str(row["id"]), threading.Event())
    if row["cancel_requested"]:
        event.set()
    return Job(
        id=str(row["id"]),
        project_id=str(row["project_id"]),
        owner_id=str(row["owner_id"]),
        kind=str(row["kind"]),
        status=str(row["status"]),
        error=row["error"],
        created_at=float(row["created_at"]),
        updated_at=float(row["updated_at"]),
        heartbeat_at=float(row["heartbeat_at"]) if row["heartbeat_at"] is not None else None,
        lease_until=float(row["lease_until"]) if row["lease_until"] is not None else None,
        pause_requested=bool(row["pause_requested"]),
        cancel_requested=bool(row["cancel_requested"]),
        cancel_event=event,
    )


def _read(job_id: str) -> Job | None:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM website_jobs WHERE id = ?", (job_id,)).fetchone()
    return _row_to_job(row) if row else None


def _update(job_id: str, **values: Any) -> None:
    if not values:
        return
    values["updated_at"] = time.time()
    assignments = ", ".join(f"{key} = ?" for key in values)
    with _connect() as conn:
        conn.execute(f"UPDATE website_jobs SET {assignments} WHERE id = ?", (*values.values(), job_id))
    try:
        job = _read(job_id)
        if job is not None:
            task_runtime.sync_source(
                source="website",
                source_id=job.id,
                owner_id=job.owner_id,
                status=job.status,
                phase=str(values.get("phase") or job.status),
                error=job.error,
                metadata={"project_id": job.project_id, "kind": job.kind},
            )
    except Exception:
        # The generic ledger is observability state; it must never break the
        # durable execution queue when its database is unavailable.
        pass


def _heartbeat_loop(job: Job, stop: threading.Event) -> None:
    while not stop.wait(_HEARTBEAT_SECONDS):
        now = time.time()
        _update(job.id, heartbeat_at=now, lease_until=now + _LEASE_SECONDS)


def record_event(job_id: str, event_type: str, message: str, *, phase: str | None = None, details: dict[str, Any] | None = None) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO website_job_events (job_id, event_type, phase, message, details, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (job_id, event_type, phase, message[:2000], json.dumps(details, ensure_ascii=False) if details else None, time.time()),
        )
    try:
        job = _read(job_id)
        if job is not None:
            task_runtime.record_event(
                source="website",
                source_id=job.id,
                owner_id=job.owner_id,
                event_type=event_type,
                phase=phase,
                message=message,
                details={"project_id": job.project_id, "kind": job.kind, **(details or {})},
            )
    except Exception:
        pass


def list_events(job_id: str, *, limit: int = 200) -> list[dict[str, Any]]:
    safe_limit = max(1, min(int(limit), 500))
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, job_id, event_type, phase, message, details, created_at FROM website_job_events WHERE job_id = ? ORDER BY created_at, id LIMIT ?",
            (job_id, safe_limit),
        ).fetchall()
    events = []
    for row in rows:
        try:
            details = json.loads(row["details"]) if row["details"] else None
        except (TypeError, ValueError):
            details = None
        events.append({"id": row["id"], "job_id": row["job_id"], "event_type": row["event_type"], "phase": row["phase"], "message": row["message"], "details": details, "created_at": row["created_at"]})
    return events


def list_events_for_project(project_id: str, owner_id: str, *, limit: int = 500) -> list[dict[str, Any]]:
    safe_limit = max(1, min(int(limit), 1000))
    with _connect() as conn:
        rows = conn.execute(
            """SELECT e.id, e.job_id, e.event_type, e.phase, e.message, e.details, e.created_at
               FROM website_job_events AS e
               JOIN website_jobs AS j ON j.id = e.job_id
               WHERE j.project_id = ? AND j.owner_id = ?
               ORDER BY e.created_at DESC, e.id DESC LIMIT ?""",
            (project_id, owner_id, safe_limit),
        ).fetchall()
    events = []
    for row in reversed(rows):
        try:
            details = json.loads(row["details"]) if row["details"] else None
        except (TypeError, ValueError):
            details = None
        events.append({"id": row["id"], "job_id": row["job_id"], "event_type": row["event_type"], "phase": row["phase"], "message": row["message"], "details": details, "created_at": row["created_at"]})
    return events


def _run_in_owner_home(owner_id: str, callback: Callable[[], Any]) -> Any:
    if owner_id == "local":
        return callback()
    with user_home_scope(owner_id):
        return callback()


def _process_job(job: Job, callback: Callable[[threading.Event], None]) -> None:
    heartbeat_stop = threading.Event()
    heartbeat_thread: threading.Thread | None = None
    project_lock = None
    try:
        latest = _read(job.id) or job
        if latest.cancel_requested:
            _update(job.id, status="cancelled", lease_until=None)
            record_event(job.id, "cancelled", "Website job cancelled before execution", phase="cancelled")
            return
        now = time.time()
        with _lock:
            project_lock = _project_locks.setdefault(job.project_id, threading.Lock())
        project_lock.acquire()
        latest = _read(job.id) or job
        if latest.cancel_requested:
            _update(job.id, status="cancelled", lease_until=None)
            record_event(job.id, "cancelled", "Website job cancelled before execution", phase="cancelled")
            return
        _update(job.id, status="running", heartbeat_at=now, lease_until=now + _LEASE_SECONDS)
        record_event(job.id, "started", "Website worker started", phase="running")
        heartbeat_context = copy_context()
        heartbeat_thread = threading.Thread(
            target=heartbeat_context.run,
            args=(_heartbeat_loop, job, heartbeat_stop),
            daemon=True,
        )
        heartbeat_thread.start()
        callback(job.cancel_event)
        final_status = "cancelled" if job.cancel_requested or job.cancel_event.is_set() else "succeeded"
        _update(job.id, status=final_status, heartbeat_at=time.time(), lease_until=None)
        record_event(job.id, final_status, "Website job cancelled" if final_status == "cancelled" else "Website job completed", phase=final_status)
    except Exception as exc:
        _update(job.id, status="failed", error=str(exc)[-4000:], lease_until=None)
        record_event(job.id, "failed", str(exc)[-2000:], phase="failed")
    finally:
        heartbeat_stop.set()
        if heartbeat_thread is not None:
            heartbeat_thread.join(timeout=1)
        if project_lock is not None and project_lock.locked():
            project_lock.release()


def _worker() -> None:
    while True:
        job, callback = _pending.get()
        try:
            _run_in_owner_home(job.owner_id, lambda: _process_job(job, callback))
        finally:
            _pending.task_done()


def _ensure_worker() -> None:
    global _started
    with _lock:
        if _started:
            return
        worker_count = max(1, min(int(os.getenv("ETHOS_WEBSITE_MAX_WORKERS", "2")), 8))
        for index in range(worker_count):
            threading.Thread(target=_worker, name=f"ethos-website-worker-{index + 1}", daemon=True).start()
        _started = True


def _task_graph_for_kind(kind: str) -> list[dict[str, Any]]:
    common = {
        "queued": {"title": "وضع المهمة في قائمة التنفيذ", "contract": {"event": "queued"}},
        "running": {"title": "بدء عامل التنفيذ", "depends_on": ["queued"], "contract": {"worker_started": True}},
        "succeeded": {"title": "تأكيد اكتمال المهمة", "depends_on": ["running"], "contract": {"source_status": "succeeded"}},
    }
    middle = {
        "generate": [
            ("generating", "توليد ملفات الموقع", ["running"], {"files_changed": True}),
            ("draft_ready", "تثبيت المسودة الناتجة", ["generating"], {"draft": "persisted"}),
        ],
        "build": [
            ("building", "بناء نسخة المعاينة", ["running"], {"build": "passed"}),
            ("browser_verified", "التحقق من المعاينة بالمتصفح", ["building"], {"browser_report": "passed"}),
            ("preview_ready", "حفظ النسخة الموثقة", ["browser_verified"], {"version": "persisted"}),
        ],
        "deploy": [
            ("deploying", "نشر الموقع", ["running"], {"deployment": "created"}),
            ("published_verified", "التحقق من الموقع المنشور", ["deploying"], {"published_url": "verified"}),
            ("published", "تثبيت النشر الناجح", ["published_verified"], {"deployment": "verified"}),
        ],
    }.get(kind, [])
    graph = [
        {"key": "queued", **common["queued"]},
        {"key": "running", **common["running"]},
        *[{"key": key, "title": title, "depends_on": dependencies, "contract": contract} for key, title, dependencies, contract in middle],
        {"key": "succeeded", "title": "تأكيد اكتمال المهمة", "depends_on": [middle[-1][0]] if middle else ["running"], "contract": common["succeeded"]["contract"], "max_attempts": 1},
    ]
    if kind == "build":
        for step in graph:
            if step["key"] == "browser_verified":
                step.update(tool="website.verify_preview", repair_tool="website.repair_preview", max_attempts=2)
    return graph


def enqueue(project_id: str, owner_id: str, kind: str, callback: Callable[[threading.Event], None], *, on_created: Callable[[Job], None] | None = None) -> Job:
    _ensure_worker()
    cleanup_terminal()
    now = time.time()
    job = Job(uuid.uuid4().hex, project_id, owner_id, kind, created_at=now, updated_at=now)
    with _lock:
        _events[job.id] = job.cancel_event
    with _connect() as conn:
        conn.execute(
            "INSERT INTO website_jobs (id, project_id, owner_id, kind, status, created_at, updated_at) VALUES (?, ?, ?, ?, 'queued', ?, ?)",
            (job.id, project_id, owner_id, kind, now, now),
        )
    try:
        task_id = task_runtime.ensure_task(
            owner_id=owner_id,
            source="website",
            source_id=job.id,
            kind=kind,
            title=f"Website {kind}",
            metadata={"project_id": project_id, "source_job_id": job.id},
        )
        task_runtime.plan_steps(task_id, _task_graph_for_kind(kind))
        task_runtime.sync_source(source="website", source_id=job.id, owner_id=owner_id, status="queued", phase="queued", progress=0, metadata={"project_id": project_id, "kind": kind})
    except Exception:
        pass
    record_event(job.id, "queued", "Website job queued", phase="queued", details={"kind": kind})
    if on_created is not None:
        try:
            on_created(job)
        except Exception:
            pass
    _pending.put((job, callback))
    return job


def get(job_id: str) -> Job | None:
    return _read(job_id)


def list_for_project(project_id: str, owner_id: str) -> list[dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM website_jobs WHERE project_id = ? AND owner_id = ? ORDER BY created_at",
            (project_id, owner_id),
        ).fetchall()
    return [_row_to_job(row).as_dict() for row in rows]


def cleanup_terminal(max_age_seconds: float = 7 * 24 * 3600) -> int:
    """Delete old terminal jobs and their events while retaining active work."""
    cutoff = time.time() - max(60.0, float(max_age_seconds))
    with _connect() as conn:
        rows = conn.execute("SELECT id FROM website_jobs WHERE status IN ('succeeded', 'failed', 'cancelled') AND updated_at < ?", (cutoff,)).fetchall()
        ids = [str(row["id"]) for row in rows]
        if ids:
            marks = ",".join("?" for _ in ids)
            conn.execute(f"DELETE FROM website_job_events WHERE job_id IN ({marks})", ids)
            conn.execute(f"DELETE FROM website_jobs WHERE id IN ({marks})", ids)
    with _lock:
        for job_id in ids:
            _events.pop(job_id, None)
    return len(ids)


def stats() -> dict[str, int]:
    with _connect() as conn:
        rows = conn.execute("SELECT status, COUNT(*) AS count FROM website_jobs GROUP BY status").fetchall()
    result = {str(row["status"]): int(row["count"]) for row in rows}
    result["workers"] = max(1, min(int(os.getenv("ETHOS_WEBSITE_MAX_WORKERS", "2")), 8))
    return result


def wait(job: Job, timeout: float = 0) -> None:
    deadline = time.monotonic() + timeout if timeout else None
    while True:
        current = get(job.id)
        if current is None or current.status not in {"queued", "running", "paused", "cancelling"}:
            return
        if deadline is not None and time.monotonic() >= deadline:
            return
        time.sleep(0.01)


def pause(job_id: str) -> Job | None:
    job = get(job_id)
    if job is None or job.status in _TERMINAL:
        return job
    if job.status != "queued":
        return job
    _update(job_id, status="paused", pause_requested=1)
    record_event(job_id, "paused", "Website job paused", phase="paused")
    return get(job_id)


def cancel(job_id: str) -> Job | None:
    job = get(job_id)
    if job is None or job.status in _TERMINAL:
        return job
    with _lock:
        _events.setdefault(job_id, threading.Event()).set()
    _update(job_id, status="cancelled" if job.status == "queued" else "cancelling", cancel_requested=1)
    record_event(job_id, "cancel_requested", "Website job cancellation requested", phase="cancelling")
    return get(job_id)


def resume(job_id: str) -> Job | None:
    job = get(job_id)
    if job is None or job.status in _TERMINAL:
        return job
    _update(job_id, status="queued", pause_requested=0)
    record_event(job_id, "resumed", "Website job resumed", phase="queued")
    return get(job_id)


def claim_interrupted(job_id: str) -> bool | None:
    """Atomically claim a stale job before a recovered project is rebound."""
    existing = get(job_id)
    if existing is None:
        return None
    if existing.status in _TERMINAL:
        return False
    now = time.time()
    error = "Worker restarted before the website job completed."
    with _connect() as conn:
        cursor = conn.execute(
            "UPDATE website_jobs SET status = 'failed', error = ?, lease_until = NULL, updated_at = ? WHERE id = ? AND status IN ('queued', 'running', 'paused', 'cancelling')",
            (error, now, job_id),
        )
        claimed = cursor.rowcount == 1
    if claimed:
        record_event(job_id, "interrupted", error, phase="failed")
    return claimed


__all__ = ["Job", "cancel", "claim_interrupted", "enqueue", "get", "list_events", "list_events_for_project", "list_for_project", "pause", "record_event", "resume", "wait"]
