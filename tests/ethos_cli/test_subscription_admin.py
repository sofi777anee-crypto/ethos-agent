from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from ethos_cli.dashboard_auth.base import Session
from ethos_cli.web_routers import subscriptions
from plugins.dashboard_auth.basic import BasicAuthProvider, hash_password


def _session(user_id: str) -> Session:
    return Session(
        user_id=user_id,
        email="",
        display_name=user_id,
        org_id="",
        provider="basic",
        expires_at=4_000_000_000,
        access_token="test-access-token",
        refresh_token="test-refresh-token",
    )


def _client(tmp_path, monkeypatch):
    provider = BasicAuthProvider(
        username="operator",
        password_hash=hash_password("operator-password"),
        secret=b"test-basic-auth-secret-is-long-enough",
        database_path=str(tmp_path / "dashboard_users.db"),
    )
    provider.register_user(
        username="alice",
        email="alice@example.test",
        password="alice-password",
    )
    audit_events = []
    monkeypatch.setattr(
        subscriptions,
        "get_provider",
        lambda name, scope=None: provider if name == "basic" and scope is None else None,
    )
    monkeypatch.setattr(
        subscriptions, "get_process_ethos_home", lambda: tmp_path / "process-home"
    )
    monkeypatch.setattr(
        subscriptions,
        "audit_log",
        lambda event, **fields: audit_events.append((event, fields)),
    )

    app = FastAPI()
    app.include_router(subscriptions.router)

    @app.middleware("http")
    async def test_verified_session(request: Request, call_next):
        user_id = request.headers.get("x-test-user")
        if user_id:
            request.state.session = _session(user_id)
        return await call_next(request)

    return TestClient(app), audit_events


def test_only_configured_operator_can_lookup_accounts(tmp_path, monkeypatch):
    client, _audit_events = _client(tmp_path, monkeypatch)

    operator_state = client.get(
        "/api/subscription/state", headers={"x-test-user": "operator"}
    )
    alice_state = client.get("/api/subscription/state", headers={"x-test-user": "alice"})
    assert operator_state.json()["can_manage_subscriptions"] is True
    assert alice_state.json()["can_manage_subscriptions"] is False

    assert client.get(
        "/api/subscription/admin/users/lookup", params={"identifier": "alice"}
    ).status_code == 401
    assert client.get(
        "/api/subscription/admin/users/lookup",
        params={"identifier": "alice"},
        headers={"x-test-user": "alice"},
    ).status_code == 403

    response = client.get(
        "/api/subscription/admin/users/lookup",
        params={"identifier": "ALICE@example.test"},
        headers={"x-test-user": "operator"},
    )
    assert response.status_code == 200
    assert response.json()["user_id"] == "alice"
    assert response.json()["email"] == "alice@example.test"
    assert response.json()["subscription"]["plan"] == "free"


def test_operator_can_grant_pro_by_username_or_email(tmp_path, monkeypatch):
    client, audit_events = _client(tmp_path, monkeypatch)
    headers = {"x-test-user": "operator"}

    response = client.post(
        "/api/subscription/admin/grants",
        headers=headers,
        json={"identifier": "alice@example.test", "duration_days": 90},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["user_id"] == "alice"
    assert body["subscription"]["plan"] == "pro"
    assert body["subscription"]["current_period_end"] is not None
    assert body["notice"].startswith("Pro access was granted")
    assert len(audit_events) == 1
    assert audit_events[0][1]["actor_user_id"] == "operator"
    assert audit_events[0][1]["target_user_id"] == "alice"

    second = client.post(
        "/api/subscription/admin/grants",
        headers=headers,
        json={"identifier": "alice", "duration_days": 30},
    )
    assert second.status_code == 200
    assert second.json()["subscription"]["current_period_end"] > body["subscription"]["current_period_end"]


def test_operator_can_grant_credit_plan_without_checkout(tmp_path, monkeypatch):
    client, audit_events = _client(tmp_path, monkeypatch)
    headers = {"x-test-user": "operator"}

    plans = client.get("/api/subscription/plans")
    assert plans.status_code == 200
    assert plans.json()["payment_available"] is False
    free = next(plan for plan in plans.json()["plans"] if plan["id"] == "free")
    assert free["limits"]["daily_credits"] == 300
    assert free["limits"]["monthly_credits"] is None
    assert free["limits"]["agent_requests_month"] is None
    standard = next(plan for plan in plans.json()["plans"] if plan["id"] == "standard")
    assert standard["limits"]["daily_credits"] == 300
    assert standard["limits"]["monthly_credits"] == 4000
    assert "slide_creation" not in standard["features"]
    extended = next(plan for plan in plans.json()["plans"] if plan["id"] == "extended")
    assert extended["limits"]["daily_credits"] == 1500
    assert extended["limits"]["monthly_credits"] == 40000
    assert standard["payment_required"] is True

    free_state = client.get("/api/subscription/state", headers={"x-test-user": "alice"}).json()
    assert free_state["plan"] == "free"
    assert free_state["limits"]["daily_credits"] == 300
    assert free_state["limits"]["monthly_credits"] is None
    assert free_state["limits"]["agent_requests_month"] is None

    granted = client.post(
        "/api/subscription/admin/grants",
        headers=headers,
        json={"identifier": "alice", "plan": "custom", "duration_days": 45},
    )
    assert granted.status_code == 200
    assert granted.json()["subscription"]["plan"] == "custom"
    assert "not a payment" in granted.json()["notice"]
    assert audit_events[-1][1]["plan"] == "custom"

    state = client.get("/api/subscription/state", headers={"x-test-user": "alice"}).json()
    assert state["plan"] == "custom"
    assert state["credit_usage"]["daily"]["limit_credits"] == 300
    assert state["credit_usage"]["monthly"]["limit_credits"] == 8000
    assert state["usage"]["concurrent_tasks"] == 0
    assert state["payment_configured"] is False


def test_non_operator_cannot_grant_and_unknown_account_is_not_created(tmp_path, monkeypatch):
    client, _audit_events = _client(tmp_path, monkeypatch)
    denied = client.post(
        "/api/subscription/admin/grants",
        headers={"x-test-user": "alice"},
        json={"identifier": "missing-user", "duration_days": 30},
    )
    assert denied.status_code == 403

    missing = client.post(
        "/api/subscription/admin/grants",
        headers={"x-test-user": "operator"},
        json={"identifier": "missing-user", "duration_days": 30},
    )
    assert missing.status_code == 404


def test_loopback_activation_cannot_grant_pro_to_authenticated_user(tmp_path, monkeypatch):
    client, _audit_events = _client(tmp_path, monkeypatch)
    monkeypatch.setattr(subscriptions, "_is_loopback_install", lambda _request: True)

    denied = client.post(
        "/api/subscription/activate",
        headers={"x-test-user": "alice"},
        json={"plan": "pro"},
    )
    assert denied.status_code == 403

    install_grant = client.post(
        "/api/subscription/activate", json={"plan": "pro"}
    )
    assert install_grant.status_code == 200
    assert install_grant.json()["subject_type"] == "install"
    assert install_grant.json()["plan"] == "pro"
