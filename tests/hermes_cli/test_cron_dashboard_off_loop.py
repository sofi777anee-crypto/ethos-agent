"""Regression tests: cron dashboard handlers must not run profile I/O on the event loop.

Guards the residual sites missed by the 49fa04a23/346e5673d threadpool
migration: POST /api/cron/fire (_find_cron_job_profile) and
POST /api/cron/blueprints/instantiate (_call_cron_for_profile create_job).
Each stub asserts it is running OFF the event loop thread by checking that
no running asyncio loop is present in its thread.
"""

import asyncio
import hashlib

import pytest
from starlette.testclient import TestClient

from hermes_cli import web_server
import hermes_cli.web_server_cron as _web_server_cron


@pytest.fixture()
def loop_probe():
    """Collect (tag, on_loop) proof from stubbed profile-I/O helpers."""
    seen = []

    def probe(tag):
        try:
            asyncio.get_running_loop()
            seen.append((tag, True))
        except RuntimeError:
            seen.append((tag, False))

    return seen, probe


def test_cron_fire_profile_lookup_off_loop(monkeypatch, loop_probe):
    seen, probe = loop_probe

    def fake_find(job_id):
        probe("find")
        return None

    monkeypatch.setattr(_web_server_cron, "_find_cron_job_profile", fake_find)

    import plugins.cron_providers.chronos.verify as chv
    monkeypatch.setattr(chv, "get_fire_verifier", lambda: (lambda **kw: {"sub": "t"}))

    client = TestClient(web_server.app)
    resp = client.post(
        "/api/cron/fire",
        json={"job_id": "missing-job"},
        headers={"Authorization": "Bearer x"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "gone"
    assert ("find", False) in seen, (
        f"_find_cron_job_profile must run off the event loop; proof: {seen}"
    )


def test_csv_quality_blueprint_is_available_to_dashboard(monkeypatch):
    monkeypatch.setattr(web_server, "_has_valid_session_token", lambda req: True)
    response = TestClient(web_server.app).get("/api/cron/blueprints")

    assert response.status_code == 200
    blueprints = response.json()["blueprints"]
    blueprint = next(item for item in blueprints if item["key"] == "csv-quality-report")
    fields = {field["name"]: field for field in blueprint["fields"]}
    assert "input_path" in fields
    assert fields["duplicate_key_columns"]["default"] == "entire row"
    assert fields["stale_date_column"]["default"] == "none"
    assert fields["alert_threshold"]["default"] == "0"


def test_csv_quality_preview_is_bounded_and_read_only(monkeypatch, tmp_path):
    monkeypatch.setattr(web_server, "_has_valid_session_token", lambda req: True)
    source = tmp_path / "orders.csv"
    source.write_text(
        "order_id,amount,customer_email\n1,,private@example.test\n2,20,hidden@example.test\n",
        encoding="utf-8",
    )
    output_dir = tmp_path / "reports" / "orders"

    response = TestClient(web_server.app).post(
        "/api/cron/blueprints/preview",
        json={
            "blueprint": "csv-quality-report",
            "values": {
                "input_path": str(source),
                "output_dir": str(output_dir),
                "required_columns": "order_id,amount",
                "duplicate_key_columns": "order_id",
            },
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["records_scanned"] == 2
    assert result["sample_limited"] is False
    assert result["columns"] == ["order_id", "amount", "customer_email"]
    assert result["counts"]["missing_value"] == 1
    assert result["alert_threshold"] == 0
    assert result["alert_exceeded"] is True
    assert result["report_path"] is None
    assert "private@example.test" not in response.text
    assert "hidden@example.test" not in response.text
    assert source.read_text(encoding="utf-8").count("private@example.test") == 1
    assert not output_dir.exists()


def test_csv_blueprint_creation_rechecks_preview_and_saves_history_metadata(monkeypatch, tmp_path):
    monkeypatch.setattr(web_server, "_has_valid_session_token", lambda req: True)
    source = tmp_path / "orders.csv"
    source.write_text("order_id,amount\n1,20\n", encoding="utf-8")
    output_dir = tmp_path / "reports"
    captured = {}

    def fake_call(profile, fn, *args, **kwargs):
        captured.update(kwargs)
        return {"id": "csv-job-1", "blueprint_metadata": kwargs["blueprint_metadata"]}

    monkeypatch.setattr(_web_server_cron, "_call_cron_for_profile", fake_call)
    response = TestClient(web_server.app).post(
        "/api/cron/blueprints/instantiate",
        json={
            "blueprint": "csv-quality-report",
            "values": {
                "input_path": str(source),
                "output_dir": str(output_dir),
                "required_columns": "order_id,amount",
                "duplicate_key_columns": "order_id",
                "stale_date_column": "none",
                "stale_after_days": "30",
                "alert_threshold": "0",
            },
        },
    )

    assert response.status_code == 200, response.text
    metadata = response.json()["blueprint_metadata"]
    assert metadata["key"] == "csv-quality-report"
    assert metadata["csv_quality"]["output_dir"] == str(output_dir.resolve())
    assert len(metadata["csv_quality"]["history_key"]) == 64
    assert metadata["csv_quality"]["prompt_sha256"] == hashlib.sha256(
        captured["prompt"].strip().encode("utf-8")
    ).hexdigest()


def test_csv_blueprint_creation_rejects_invalid_threshold_server_side(monkeypatch, tmp_path):
    monkeypatch.setattr(web_server, "_has_valid_session_token", lambda req: True)
    source = tmp_path / "orders.csv"
    source.write_text("id\n1\n", encoding="utf-8")
    called = False

    def fake_call(profile, fn, *args, **kwargs):
        nonlocal called
        called = True
        return {"id": "csv-job-1"}

    monkeypatch.setattr(_web_server_cron, "_call_cron_for_profile", fake_call)
    response = TestClient(web_server.app).post(
        "/api/cron/blueprints/instantiate",
        json={
            "blueprint": "csv-quality-report",
            "values": {
                "input_path": str(source),
                "output_dir": str(tmp_path / "reports"),
                "alert_threshold": "-1",
            },
        },
    )

    assert response.status_code == 422
    assert "alert_threshold" in response.text
    assert called is False


def test_csv_quality_history_endpoint_returns_only_safe_metrics(monkeypatch, tmp_path):
    from cron.csv_quality_report import analyze, csv_quality_history_key

    monkeypatch.setattr(web_server, "_has_valid_session_token", lambda req: True)
    source = tmp_path / "orders.csv"
    output_dir = tmp_path / "reports"
    config = {
        "input_path": str(source),
        "output_dir": str(output_dir),
        "required_columns": "id,amount",
        "duplicate_key_columns": "id",
        "stale_date_column": "none",
        "stale_after_days": "30",
        "alert_threshold": "0",
    }
    source.write_text("id,amount,notes\n1,,PRIVATE-CELL\n", encoding="utf-8")
    analyze(config)
    source.write_text("id,amount,notes\n1,10,private-too\n", encoding="utf-8")
    analyze(config)

    prompt = "CSV quality report prompt"
    job = {
        "id": "csv-job-1",
        "prompt": prompt,
        "skills": ["csv-quality-report"],
        "blueprint_metadata": {
            "key": "csv-quality-report",
            "csv_quality": {
                "output_dir": str(output_dir.resolve()),
                "history_key": csv_quality_history_key(config),
                "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
            },
        },
    }
    monkeypatch.setattr(_web_server_cron, "_call_cron_for_profile", lambda *args, **kwargs: job)

    response = TestClient(web_server.app).get(
        "/api/cron/jobs/csv-job-1/csv-quality/history?profile=default&limit=10",
        headers={"Authorization": "Bearer x"},
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["available"] is True
    assert result["configuration_changed"] is False
    assert [run["finding_count"] for run in result["runs"]] == [0, 1]
    assert [run["finding_delta"] for run in result["runs"]] == [-1, None]
    assert str(source) not in response.text
    assert "PRIVATE-CELL" not in response.text

    job["prompt"] = "edited prompt"
    changed = TestClient(web_server.app).get(
        "/api/cron/jobs/csv-job-1/csv-quality/history?profile=default&limit=10",
        headers={"Authorization": "Bearer x"},
    )
    assert changed.status_code == 200
    assert changed.json()["configuration_changed"] is True
    assert changed.json()["runs"] == []


def test_legacy_csv_job_history_is_unavailable_without_error(monkeypatch):
    monkeypatch.setattr(web_server, "_has_valid_session_token", lambda req: True)
    old_job = {"id": "legacy-csv-job", "prompt": "old prompt", "skills": ["csv-quality-report"]}
    monkeypatch.setattr(_web_server_cron, "_call_cron_for_profile", lambda *args, **kwargs: old_job)

    response = TestClient(web_server.app).get(
        "/api/cron/jobs/legacy-csv-job/csv-quality/history?profile=default",
        headers={"Authorization": "Bearer x"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "runs": [], "limit": 20, "available": False, "configuration_changed": False,
    }


def test_blueprint_instantiate_create_job_off_loop(monkeypatch, loop_probe):
    seen, probe = loop_probe

    def fake_call(profile, fn, *args, **kwargs):
        probe("call")
        return {"id": "bp-job-1", "kwargs_seen": sorted(kwargs.keys())}

    monkeypatch.setattr(_web_server_cron, "_call_cron_for_profile", fake_call)
    monkeypatch.setattr(web_server, "_has_valid_session_token", lambda req: True)

    import cron.blueprint_catalog as bc
    monkeypatch.setattr(bc, "get_blueprint", lambda key: object())
    monkeypatch.setattr(
        bc,
        "fill_blueprint",
        lambda bp, vals: {"name": "t", "schedule": "0 9 * * *", "prompt": "hi"},
    )

    client = TestClient(web_server.app)
    resp = client.post(
        "/api/cron/blueprints/instantiate",
        json={"blueprint": "morning-brief", "values": {}},
    )
    assert resp.status_code == 200
    body = resp.json()
    # **spec kwargs must arrive at create_job intact through the partial.
    assert body["kwargs_seen"] == ["name", "prompt", "schedule"]
    assert ("call", False) in seen, (
        f"_call_cron_for_profile must run off the event loop; proof: {seen}"
    )


def test_blueprint_instantiate_reports_saved_but_unregistered(monkeypatch):
    """The instantiate endpoint maps a registration partial-failure to 424.

    Endpoint-level guard for the shared ``_raise_if_cron_registration_error``
    seam — the unit tests cover ``_create_cron_job_sync``; this proves the
    blueprint route surfaces the same structured envelope through FastAPI.
    """
    from cron.scheduler import CronSchedulerRegistrationError

    failure = CronSchedulerRegistrationError(
        {"id": "bp-saved-job", "name": "bp job"},
        RuntimeError("private callback URL and token"),
    )

    def fail_call(profile, fn, *args, **kwargs):
        raise failure

    monkeypatch.setattr(_web_server_cron, "_call_cron_for_profile", fail_call)
    monkeypatch.setattr(web_server, "_has_valid_session_token", lambda req: True)

    import cron.blueprint_catalog as bc
    monkeypatch.setattr(bc, "get_blueprint", lambda key: object())
    monkeypatch.setattr(
        bc,
        "fill_blueprint",
        lambda bp, vals: {"name": "t", "schedule": "0 9 * * *", "prompt": "hi"},
    )

    client = TestClient(web_server.app)
    resp = client.post(
        "/api/cron/blueprints/instantiate",
        json={"blueprint": "morning-brief", "values": {}},
    )
    assert resp.status_code == 424
    detail = resp.json()["detail"]
    assert detail["job_id"] == "bp-saved-job"
    assert detail["job_saved"] is True
    assert detail["scheduler_registered"] is False
    assert detail["retry_create"] is False
    assert "private callback URL and token" not in detail["error"]
