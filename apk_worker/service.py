"""Durable, isolated APK build worker with artifact and release boundaries."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import shutil
import sqlite3
import subprocess
import threading
import time
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlencode

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field


_KIND = Literal["debug", "release"]
_PROJECT_ID = re.compile(r"^[a-f0-9]{24,64}$")
_TOKEN = re.compile(r"^[A-Za-z0-9_-]{16,128}$")


class SubmitJob(BaseModel):
    job_id: str = Field(min_length=24, max_length=64, pattern=r"^[a-f0-9]{24,64}$")
    project_id: str = Field(min_length=24, max_length=64, pattern=r"^[a-f0-9]{24,64}$")
    owner_id: str = Field(default="local", min_length=1, max_length=256)
    kind: _KIND = "debug"
    approval_id: str | None = Field(default=None, min_length=16, max_length=128, pattern=r"^[A-Za-z0-9_-]{16,128}$")
    version_name: str | None = Field(default=None, max_length=32)


class WorkerStore:
    _columns = {
        "owner_id": "TEXT NOT NULL DEFAULT 'local'",
        "approval_id": "TEXT",
        "version_name": "TEXT",
        "artifact_sha256": "TEXT",
        "artifact_bytes": "INTEGER",
    }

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
                started_at REAL, finished_at REAL, error TEXT, artifact TEXT,
                owner_id TEXT NOT NULL DEFAULT 'local', approval_id TEXT,
                version_name TEXT, artifact_sha256 TEXT, artifact_bytes INTEGER
            )""")
            existing = {row[1] for row in db.execute("PRAGMA table_info(jobs)")}
            for name, definition in self._columns.items():
                if name not in existing:
                    db.execute(f"ALTER TABLE jobs ADD COLUMN {name} {definition}")

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=10000")
        return db

    def submit(self, job: SubmitJob) -> dict[str, Any]:
        now = time.time()
        with self.lock, self._connect() as db:
            db.execute("""INSERT INTO jobs(job_id, project_id, kind, status, created_at, updated_at, owner_id, approval_id, version_name)
                VALUES (?, ?, ?, 'queued', ?, ?, ?, ?, ?)
                ON CONFLICT(job_id) DO NOTHING""", (job.job_id, job.project_id, job.kind, now, now, job.owner_id, job.approval_id, job.version_name))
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

    def finish(self, job_id: str, *, success: bool, artifact: str | None = None, sha256: str | None = None, bytes_count: int | None = None, error: str | None = None) -> None:
        now = time.time()
        with self.lock, self._connect() as db:
            db.execute("UPDATE jobs SET status=?, finished_at=?, updated_at=?, artifact=?, artifact_sha256=?, artifact_bytes=?, error=? WHERE job_id=?", ("succeeded" if success else "failed", now, now, artifact, sha256, bytes_count, error[:1000] if error else None, job_id))

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            return dict(row) if row else None

    def counts(self) -> dict[str, int]:
        with self._connect() as db:
            return {row["status"]: int(row["count"]) for row in db.execute("SELECT status, COUNT(*) AS count FROM jobs GROUP BY status")}


class ArtifactStore:
    def __init__(self, root: Path, secret: str, public_base_url: str = "") -> None:
        if not secret or len(secret) < 32:
            raise ValueError("APK_ARTIFACT_SIGNING_SECRET must be at least 32 characters")
        self.root = root.resolve()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.secret = secret.encode("utf-8")
        self.public_base_url = public_base_url.rstrip("/")

    @staticmethod
    def owner_hash(owner_id: str) -> str:
        return hashlib.sha256(owner_id.encode("utf-8")).hexdigest()[:32]

    def put(self, source: Path, *, owner_id: str, project_id: str, job_id: str) -> tuple[str, str, int]:
        key = f"{self.owner_hash(owner_id)}/{project_id}/{job_id}/{source.name}"
        target = (self.root / key).resolve()
        if self.root not in target.parents or target.name != source.name:
            raise RuntimeError("Invalid artifact key")
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        shutil.copy2(source, target)
        return key, _sha256(target), target.stat().st_size

    def path(self, key: str) -> Path:
        target = (self.root / key).resolve()
        if self.root not in target.parents or ".." in Path(key).parts:
            raise HTTPException(400, "Invalid artifact key")
        return target

    def signature(self, job_id: str, expires: int) -> str:
        payload = f"{job_id}:{expires}".encode("utf-8")
        return hmac.new(self.secret, payload, hashlib.sha256).hexdigest()

    def verify(self, job_id: str, expires: int, signature: str) -> bool:
        return expires >= int(time.time()) and hmac.compare_digest(signature, self.signature(job_id, expires))

    def url(self, job_id: str, expires: int = 900) -> str | None:
        if not self.public_base_url:
            return None
        expires_at = int(time.time()) + expires
        query = urlencode({"expires": expires_at, "signature": self.signature(job_id, expires_at)})
        return f"{self.public_base_url}/v1/jobs/{job_id}/artifact?{query}"

    def cleanup(self, ttl_seconds: int) -> int:
        cutoff = time.time() - max(3600, ttl_seconds)
        removed = 0
        for path in self.root.rglob("*"):
            if path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink(missing_ok=True)
                removed += 1
        return removed


class ApkWorker:
    def __init__(self, workspace_root: Path, store: WorkerStore, artifacts: ArtifactStore) -> None:
        self.workspace_root = workspace_root.resolve()
        self.store = store
        self.artifacts = artifacts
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
        if project.parent != self.workspace_root or not project.is_dir():
            raise RuntimeError("project workspace not found")
        return project

    def _loop(self) -> None:
        last_cleanup = 0.0
        while not self.stop.wait(0.5):
            if time.time() - last_cleanup > 300:
                self.artifacts.cleanup(int(os.getenv("APK_ARTIFACT_TTL_SECONDS", "604800")))
                last_cleanup = time.time()
            job = self.store.claim()
            if job is None:
                continue
            try:
                artifact = self.build(job)
                key, digest, size = self.artifacts.put(artifact, owner_id=job["owner_id"], project_id=job["project_id"], job_id=job["job_id"])
                self.store.finish(job["job_id"], success=True, artifact=key, sha256=digest, bytes_count=size)
            except Exception as exc:  # noqa: BLE001
                self.store.finish(job["job_id"], success=False, error=str(exc))

    def build(self, job: dict[str, Any]) -> Path:
        project = self._project(job["project_id"])
        source = project / "source"
        variant = str(job["kind"])
        if variant == "release" and not job.get("approval_id"):
            raise RuntimeError("Release signing requires a one-time approval_id")
        wrapper = source / "gradlew"
        task = "assembleRelease" if variant == "release" else "assembleDebug"
        if wrapper.is_file() and os.access(wrapper, os.X_OK):
            command = [str(wrapper), task]
        elif shutil.which("gradle"):
            command = ["gradle", task]
        else:
            raise RuntimeError("Gradle is unavailable in APK worker")
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(project / ".worker-home")}
        for key in ("JAVA_HOME", "ANDROID_HOME", "ANDROID_SDK_ROOT", "GRADLE_USER_HOME"):
            if os.environ.get(key):
                env[key] = os.environ[key]
        (project / ".worker-home").mkdir(mode=0o700, exist_ok=True)
        subprocess.run(command, cwd=source, env=env, capture_output=True, text=True, timeout=900, check=True)
        candidates = sorted(source.glob(f"app/build/outputs/apk/{variant}/*.apk"), key=lambda item: item.stat().st_mtime, reverse=True)
        if not candidates:
            raise RuntimeError(f"Gradle completed but no {variant} APK was produced")
        artifact_dir = project / "artifacts"
        artifact_dir.mkdir(mode=0o700, exist_ok=True)
        target = artifact_dir / ("app-release.apk" if variant == "release" else "app-debug.apk")
        if variant == "release":
            self._sign_release(candidates[0], target, job)
        else:
            shutil.copy2(candidates[0], target)
        if not zipfile.is_zipfile(target):
            raise RuntimeError("Produced artifact is not a valid APK ZIP")
        preview = self._preview(project, target)
        result = {"job_id": job["job_id"], "artifact": target.name, "sha256": _sha256(target), "bytes": target.stat().st_size, "preview": preview, "finished_at": time.time()}
        (project / "worker-result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        return target

    @staticmethod
    def _preview(project: Path, apk: Path) -> dict[str, Any]:
        adb = shutil.which("adb")
        if not adb:
            return {"status": "unavailable", "reason": "adb/emulator is not available"}
        preview = project / "artifacts" / "preview.png"
        try:
            subprocess.run([adb, "install", "-r", str(apk)], capture_output=True, text=True, timeout=120, check=True)
            subprocess.run([adb, "shell", "monkey", "-p", "com.hermes.generated", "1"], capture_output=True, text=True, timeout=30, check=True)
            with preview.open("wb") as stream:
                subprocess.run([adb, "exec-out", "screencap", "-p"], stdout=stream, stderr=subprocess.PIPE, timeout=30, check=True)
            return {"status": "ready", "name": preview.name}
        except Exception as exc:  # noqa: BLE001
            preview.unlink(missing_ok=True)
            return {"status": "unavailable", "reason": str(exc)[:200]}

    def _sign_release(self, source: Path, target: Path, job: dict[str, Any]) -> None:
        root_value = os.getenv("APK_SIGNING_KEY_DIR", "").strip()
        if not root_value:
            raise RuntimeError("Release signing is not configured")
        root = Path(root_value).expanduser().resolve()
        owner_hash = ArtifactStore.owner_hash(str(job["owner_id"]))
        key = root / f"{owner_hash}.jks"
        password_file = root / f"{owner_hash}.pass"
        if not key.is_file() or not password_file.is_file() or key.is_symlink() or password_file.is_symlink() or key.stat().st_mode & 0o077 or password_file.stat().st_mode & 0o077:
            raise RuntimeError("Tenant keystore is missing or permissions are insecure")
        password = password_file.read_text(encoding="utf-8").strip()
        if not password:
            raise RuntimeError("Tenant keystore password is empty")
        sdk = Path(os.environ.get("ANDROID_SDK_ROOT", os.environ.get("ANDROID_HOME", "")))
        tools = sorted(sdk.glob("build-tools/*"), reverse=True) if sdk.is_dir() else []
        apksigner = shutil.which("apksigner") or next((str(item / "apksigner") for item in tools if (item / "apksigner").is_file()), None)
        zipalign = shutil.which("zipalign") or next((str(item / "zipalign") for item in tools if (item / "zipalign").is_file()), None)
        if not apksigner or not zipalign:
            raise RuntimeError("apksigner and zipalign are required for Release signing")
        aligned = target.with_name(".aligned-release.apk")
        subprocess.run([zipalign, "-f", "4", str(source), str(aligned)], capture_output=True, text=True, timeout=120, check=True)
        signing_env = dict(os.environ, APK_KEYSTORE_PASSWORD=password, APK_KEY_PASSWORD=password)
        alias = os.getenv("APK_SIGNING_KEY_ALIAS", "hermes").strip() or "hermes"
        subprocess.run([apksigner, "sign", "--ks", str(key), "--ks-key-alias", alias, "--ks-pass", "env:APK_KEYSTORE_PASSWORD", "--key-pass", "env:APK_KEY_PASSWORD", "--out", str(target), str(aligned)], env=signing_env, capture_output=True, text=True, timeout=120, check=True)
        aligned.unlink(missing_ok=True)
        subprocess.run([apksigner, "verify", "--verbose", str(target)], capture_output=True, text=True, timeout=120, check=True)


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
        store = WorkerStore(Path(os.getenv("APK_WORKER_DB", "/var/lib/hermes-apk-worker/jobs.sqlite3")))
        artifacts = ArtifactStore(Path(os.getenv("APK_ARTIFACT_ROOT", "/var/lib/hermes-apk-worker/artifacts")), os.getenv("APK_ARTIFACT_SIGNING_SECRET", ""), os.getenv("APK_ARTIFACT_PUBLIC_BASE_URL", ""))
        state = ApkWorker(workspace, store, artifacts)
        app.state.worker = state
        state.start()
        try:
            yield
        finally:
            state.close()

    app = FastAPI(title="Hermes APK Worker", version="1.1", lifespan=lifespan)

    def authorize(token: str | None) -> None:
        expected = os.getenv("APK_WORKER_TOKEN", "").strip()
        if expected and not hmac.compare_digest(token or "", expected):
            raise HTTPException(401, "Invalid worker token")

    @app.get("/healthz")
    def healthz() -> dict[str, Any]:
        return {"status": "ok", "service": "apk-worker", "release_signing": bool(os.getenv("APK_SIGNING_KEY_DIR"))}

    @app.get("/metrics")
    def metrics(worker_token: str | None = Header(default=None, alias="X-APK-Worker-Token")) -> dict[str, Any]:
        authorize(worker_token)
        return {"service": "apk-worker", "jobs": app.state.worker.store.counts()}

    @app.post("/v1/jobs", status_code=202)
    def submit(job: SubmitJob, worker_token: str | None = Header(default=None, alias="X-APK-Worker-Token")) -> dict[str, Any]:
        authorize(worker_token)
        if job.kind == "release" and not job.approval_id:
            raise HTTPException(400, "Release jobs require approval_id")
        return app.state.worker.store.submit(job)

    @app.get("/v1/jobs/{job_id}")
    def status(job_id: str, worker_token: str | None = Header(default=None, alias="X-APK-Worker-Token")) -> dict[str, Any]:
        authorize(worker_token)
        job = app.state.worker.store.get(job_id)
        if not job:
            raise HTTPException(404, "Job not found")
        if job.get("artifact"):
            job["download_url"] = app.state.worker.artifacts.url(job_id)
        job.pop("approval_id", None)
        job.pop("owner_id", None)
        return job

    @app.get("/v1/jobs/{job_id}/artifact")
    def artifact(job_id: str, expires: int = Query(...), signature: str = Query(...)) -> FileResponse:
        if not app.state.worker.artifacts.verify(job_id, expires, signature):
            raise HTTPException(403, "Invalid or expired artifact signature")
        job = app.state.worker.store.get(job_id)
        if not job or not job.get("artifact") or job.get("status") != "succeeded":
            raise HTTPException(404, "Artifact not available")
        target = app.state.worker.artifacts.path(job["artifact"])
        if not target.is_file() or not zipfile.is_zipfile(target):
            raise HTTPException(404, "Artifact not available")
        return FileResponse(target, media_type="application/vnd.android.package-archive", filename=target.name, headers={"Cache-Control": "private, no-store"})

    return app


app = create_app()
