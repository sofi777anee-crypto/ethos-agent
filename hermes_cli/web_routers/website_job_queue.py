"""Small process-local worker queue for website jobs.

The queue is deliberately independent from HTTP request lifetimes. Job state is
also mirrored by the website project metadata, so clients can recover by polling
/api/website-projects/{id} after a worker restart. Production deployments can
replace this module with Redis/Celery without changing the router contract.
"""
from __future__ import annotations

import queue
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable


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
    pause_requested: bool = False
    cancel_requested: bool = False
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)

    def as_dict(self) -> dict[str, Any]:
        return {key: value for key, value in self.__dict__.items() if key != "cancel_event"}


_jobs: dict[str, Job] = {}
_pending: queue.Queue[tuple[Job, Callable[[threading.Event], None]]] = queue.Queue()
_lock = threading.RLock()
_started = False


def _worker() -> None:
    while True:
        job, callback = _pending.get()
        try:
            with _lock:
                job.status = "running"
                job.updated_at = time.time()
            while True:
                with _lock:
                    paused = job.pause_requested
                    if not paused:
                        break
                    job.status = "paused"
                    job.updated_at = time.time()
                time.sleep(0.1)
            if job.cancel_requested:
                with _lock:
                    job.status = "cancelled"
                    job.updated_at = time.time()
                continue
            callback(job.cancel_event)
            with _lock:
                job.status = "cancelled" if job.cancel_requested else "succeeded"
                job.updated_at = time.time()
        except Exception as exc:  # the router callback persists project failure state
            with _lock:
                job.status = "failed"
                job.error = str(exc)[-4000:]
                job.updated_at = time.time()
        finally:
            _pending.task_done()


def _ensure_worker() -> None:
    global _started
    with _lock:
        if _started:
            return
        threading.Thread(target=_worker, name="hermes-website-worker", daemon=True).start()
        _started = True


def enqueue(project_id: str, owner_id: str, kind: str, callback: Callable[[threading.Event], None]) -> Job:
    _ensure_worker()
    now = time.time()
    job = Job(uuid.uuid4().hex, project_id, owner_id, kind, created_at=now, updated_at=now)
    with _lock:
        _jobs[job.id] = job
    _pending.put((job, callback))
    return job


def get(job_id: str) -> Job | None:
    with _lock:
        return _jobs.get(job_id)


def list_for_project(project_id: str, owner_id: str) -> list[dict[str, Any]]:
    with _lock:
        return [j.as_dict() for j in _jobs.values() if j.project_id == project_id and j.owner_id == owner_id]


def wait(job: Job, timeout: float = 0) -> None:
    """Compatibility helper for local/test callers that want synchronous behavior."""
    deadline = time.monotonic() + timeout if timeout else None
    while job.status in {"queued", "running"} and (deadline is None or time.monotonic() < deadline):
        time.sleep(0.01)


def pause(job_id: str) -> Job | None:
    with _lock:
        job = _jobs.get(job_id)
        if job is None or job.status in {"succeeded", "failed"}:
            return job
        if job.status != "queued":
            return job
        job.pause_requested = True
        job.status = "paused"
        job.updated_at = time.time()
        return job


def cancel(job_id: str) -> Job | None:
    with _lock:
        job = _jobs.get(job_id)
        if job is None or job.status in {"succeeded", "failed", "cancelled"}:
            return job
        job.cancel_requested = True
        job.cancel_event.set()
        job.status = "cancelled" if job.status == "queued" else "cancelling"
        job.updated_at = time.time()
        return job


def resume(job_id: str) -> Job | None:
    with _lock:
        job = _jobs.get(job_id)
        if job is None or job.status in {"succeeded", "failed"}:
            return job
        job.pause_requested = False
        if job.status == "paused":
            job.status = "queued"
        job.updated_at = time.time()
        return job


__all__ = ["Job", "cancel", "enqueue", "get", "list_for_project", "pause", "resume", "wait"]
