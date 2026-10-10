from __future__ import annotations

import time

from hermes_cli import apk_job_queue


def test_enqueue_is_idempotent_and_force_creates_new_job(tmp_path, monkeypatch):
    monkeypatch.setattr(apk_job_queue, "get_hermes_home", lambda: tmp_path)
    first = apk_job_queue.enqueue(project_id="a" * 24, owner_id="owner", kind="debug", payload={"x": 1})
    same = apk_job_queue.enqueue(project_id="a" * 24, owner_id="owner", kind="debug", payload={"x": 2})
    forced = apk_job_queue.enqueue(project_id="a" * 24, owner_id="owner", kind="debug", payload={"x": 3}, force=True)

    assert same["job_id"] == first["job_id"]
    assert same["payload"] == {"x": 1}
    assert forced["job_id"] != first["job_id"]


def test_claim_finish_and_recovery(tmp_path, monkeypatch):
    monkeypatch.setattr(apk_job_queue, "get_hermes_home", lambda: tmp_path)
    job = apk_job_queue.enqueue(project_id="b" * 24, owner_id="owner", kind="generate", payload={})
    claimed = apk_job_queue.claim(job["job_id"], lease_seconds=1)
    assert claimed and claimed["status"] == "running"
    assert apk_job_queue.recoverable() == []

    time.sleep(1.05)
    recoverable = apk_job_queue.recoverable()
    assert [item["job_id"] for item in recoverable] == [job["job_id"]]
    assert apk_job_queue.finish(job["job_id"], success=True)["status"] == "succeeded"
    assert apk_job_queue.get(job["job_id"])["status"] == "succeeded"
