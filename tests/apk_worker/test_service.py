from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from apk_worker.service import SubmitJob, WorkerStore, create_app


def test_worker_store_is_idempotent(tmp_path: Path):
    store = WorkerStore(tmp_path / "jobs.sqlite3")
    payload = SubmitJob(job_id="a" * 24, project_id="b" * 24)
    first = store.submit(payload)
    second = store.submit(payload)
    assert first["job_id"] == second["job_id"]
    assert first["status"] == "queued"
    assert store.claim()["status"] == "running"


def test_worker_http_contract(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("APK_WORKSPACE_ROOT", str(tmp_path / "workspace"))
    monkeypatch.setenv("APK_WORKER_DB", str(tmp_path / "worker.sqlite3"))
    with TestClient(create_app()) as client:
        assert client.get("/healthz").json() == {"status": "ok", "service": "apk-worker"}
        response = client.post("/v1/jobs", json={"job_id": "c" * 24, "project_id": "d" * 24, "kind": "debug"})
        assert response.status_code == 202
        assert response.json()["status"] == "queued"
        assert client.get("/v1/jobs/" + "c" * 24).status_code == 200
