"""Durable, isolated APK build worker.

The dashboard submits only a project id and job id. The worker resolves the
project under its mounted workspace root and never accepts an arbitrary host
path. Release signing is intentionally handled in a later stage.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import threading
import time
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field


_KIND = Literal["debug"]
_PROJECT_ID = __import__("re").compile(r"^[a-f0-9]{24,64}$")


class SubmitJob(BaseModel):
    job_id: str = Field(min_length=24, max_length=64, pattern=r"^[a-f0-9]{24,64}$")
    project_id: str = Field(min_length=24, max_length=64, pattern=r"^[a-f0-9]{24,64}$")
    kind: _KIND = "debug"


class WorkerStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.lock = threading.Lock()
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                job_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, kind TEXT NOT NULL,
                status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL, updated_at REAL NOT NULL,
                started_at REAL, finished_at REAL, error TEXT, artifact TEXT
            )""")

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=10000")
        return db

    def submit(self, job: SubmitJob) -> dict[str, Any]:
        now = time.time()
        with self.lock, self._connect() as db:
            db.execute("""INSERT INTO jobs(job_id, project_id, kind, status, created_at, updated_at)
                VALUES (?, ?, ?, 'queued', ?, ?)
                ON CONFLICT(job_id) DO NOTHING""", (job.job_id, job.project_id, job.kind, now, now))
            row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job.job_id,)).fetchone()
            return dict(row)

    def claim(self) -> dict[str, Any] | None:
        now = time.time()
        with self.lock, self._connect() as db:
            row = db.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created_at LIMIT 1").fetchone()
            if row is None:
                return None
            db.execute("UPDATE jobs SET status='running', attempts=attempts+1, started_at=?, updated_at=? WHERE job_id=? AND status='queued'", (now, now, row["job_id"]))
            return dict(db.execute("SELECT * FROM jobs WHERE job_id=?", (row["job_id"],)).fetchone())

    def finish(self, job_id: str, *, success: bool, artifact: str | None = None, error: str | None = None) -> None:
        now = time.time()
        with self.lock, self._connect() as db:
            db.execute("UPDATE jobs SET status=?, finished_at=?, updated_at=?, artifact=?, error=? WHERE job_id=?", ("succeeded" if success else "failed", now, now, artifact, error[:1000] if error else None, job_id))

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            return dict(row) if row else None


class ApkWorker:
    def __init__(self, workspace_root: Path, store: WorkerStore) -> None:
        self.workspace_root = workspace_root.resolve()
        self.store = store
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._loop, name="hermes-apk-worker", daemon=True)

    def start(self) -> None:
        self.thread.start()

    def close(self) -> None:
        self.stop.set()
        self.thread.join(timeout=5)

    def _project(self, project_id: str) -> Path:
        if not _PROJECT_ID.fullmatch(project_id):
            raise RuntimeError("invalid project id")
        project = (self.workspace_root / project_id).resolve()
        if project.parent != self.workspace_root:
            raise RuntimeError("invalid project path")
        if not project.is_dir():
            raise RuntimeError("project workspace not found")
        return project

    def _loop(self) -> None:
        while not self.stop.wait(0.5):
            job = self.store.claim()
            if job is None:
                continue
            try:
                artifact = self.build(job)
                self.store.finish(job["job_id"], success=True, artifact=str(artifact.relative_to(self.workspace_root)))
            except Exception as exc:  # noqa: BLE001
                self.store.finish(job["job_id"], success=False, error=str(exc))

    def build(self, job: dict[str, Any]) -> Path:
        project = self._project(job["project_id"])
        source = project / "source"
        wrapper = source / "gradlew"
        if wrapper.is_file() and os.access(wrapper, os.X_OK):
            command = [str(wrapper), "assembleDebug"]
        elif shutil.which("gradle"):
            command = ["gradle", "assembleDebug"]
        else:
            raise RuntimeError("Gradle is unavailable in APK worker")
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(project / ".worker-home")}
        for key in ("JAVA_HOME", "ANDROID_HOME", "ANDROID_SDK_ROOT", "GRADLE_USER_HOME"):
            if os.environ.get(key):
                env[key] = os.environ[key]
        (project / ".worker-home").mkdir(mode=0o700, exist_ok=True)
        subprocess.run(command, cwd=source, env=env, capture_output=True, text=True, timeout=900, check=True)
        candidates = sorted(source.glob("app/build/outputs/apk/debug/*.apk"), key=lambda item: item.stat().st_mtime, reverse=True)
        if not candidates:
            raise RuntimeError("Gradle completed but no debug APK was produced")
        artifact_dir = project / "artifacts"
        artifact_dir.mkdir(mode=0o700, exist_ok=True)
        target = artifact_dir / "app-debug.apk"
        shutil.copy2(candidates[0], target)
        if not zipfile.is_zipfile(target):
            raise RuntimeError("Produced artifact is not a valid APK ZIP")
        result = {"job_id": job["job_id"], "artifact": target.name, "sha256": self._sha256(target), "bytes": target.stat().st_size, "finished_at": time.time()}
        (project / "worker-result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        return target

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()


def create_app() -> FastAPI:
    workspace = Path(os.getenv("APK_WORKSPACE_ROOT", "/workspace-root")).resolve()
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        workspace.mkdir(mode=0o700, parents=True, exist_ok=True)
        state = ApkWorker(workspace, WorkerStore(Path(os.getenv("APK_WORKER_DB", "/var/lib/hermes-apk-worker/jobs.sqlite3"))))
        app.state.worker = state
        state.start()
        try:
            yield
        finally:
            state.close()

    app = FastAPI(title="Hermes APK Worker", version="1.0", lifespan=lifespan)

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok", "service": "apk-worker"}

    @app.post("/v1/jobs", status_code=202)
    def submit(job: SubmitJob) -> dict[str, Any]:
        return app.state.worker.store.submit(job)

    @app.get("/v1/jobs/{job_id}")
    def status(job_id: str) -> dict[str, Any]:
        job = app.state.worker.store.get(job_id)
        if not job:
            raise HTTPException(404, "Job not found")
        return job

    return app


app = create_app()
