"""Regression tests: cron dashboard handlers must not run profile I/O on the event loop.

Guards the residual sites missed by the 49fa04a23/346e5673d threadpool
migration: POST /api/cron/fire (_find_cron_job_profile) and
POST /api/cron/blueprints/instantiate (_call_cron_for_profile create_job).
Each stub asserts it is running OFF the event loop thread by checking that
no running asyncio loop is present in its thread.
"""

import asyncio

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
    assert result["report_path"] is None
    assert "private@example.test" not in response.text
    assert "hidden@example.test" not in response.text
    assert source.read_text(encoding="utf-8").count("private@example.test") == 1
    assert not output_dir.exists()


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
