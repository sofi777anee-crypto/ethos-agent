from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3

import pytest

import ethos_cli.subscription_store as subscription_store
from ethos_cli.subscription_store import (
    CreditQuotaExceeded,
    QuotaExceeded,
    credit_usage_summary,
    db_path_for_home,
    get_state,
    reserve_credit_usage,
    reserve_usage,
    set_plan,
    settle_credit_usage,
    usage_window_start,
)


def test_free_has_no_monthly_request_count_limit(tmp_path: Path):
    home = tmp_path / "home"
    subject = "free-user"
    assert get_state(home, subject).plan == "free"
    for _ in range(150):
        result = reserve_usage(home, subject, "agent_requests_month")
        assert result["limit"] is None
        assert result["used"] == 0


def test_free_enforces_300_daily_credits_without_monthly_credit_cap(tmp_path: Path):
    home = tmp_path / "home"
    subject = "free-credit-user"
    set_plan(home, subject, "free")

    reservation = reserve_credit_usage(home, subject, "free-call-1", 250_000)
    assert reservation["daily_limit_micros"] == 300_000
    assert reservation["monthly_limit_micros"] is None
    with pytest.raises(CreditQuotaExceeded) as exc:
        reserve_credit_usage(home, subject, "free-call-2", 60_000)
    assert exc.value.window == "daily"
    assert exc.value.limit_micros == 300_000

    assert settle_credit_usage(
        home, subject, "free-call-1", 250_000, provider="openai", model="gpt-test",
        cost_status="actual", cost_source="provider_cost_api",
    ) is True
    summary = credit_usage_summary(home, subject)
    assert summary["daily"]["used_credits"] == 250
    assert summary["daily"]["remaining_credits"] == 50
    assert summary["monthly"]["limit_credits"] is None
    assert summary["monthly"]["remaining_credits"] is None


def test_pro_has_higher_limit(tmp_path: Path):
    home = tmp_path / "home"
    subject = "pro-user"
    set_plan(home, subject, "pro")
    first = reserve_usage(home, subject, "agent_requests_month")
    assert first["plan"] == "pro"
    assert first["limit"] == 2000


def test_reservation_is_atomic_under_concurrency(tmp_path: Path, monkeypatch):
    home = tmp_path / "home"
    subject = "concurrent-user"
    set_plan(home, subject, "free")
    # Keep the test bounded while exercising the same transaction path.
    monkeypatch.setitem(__import__("ethos_cli.subscription_store", fromlist=["PLANS"]).PLANS["free"]["limits"], "agent_requests_month", 5)

    def reserve():
        try:
            return reserve_usage(home, subject, "agent_requests_month")
        except QuotaExceeded:
            return None

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(lambda _: reserve(), range(30)))
    assert len([result for result in results if result is not None]) == 5
    assert get_state(home, subject).plan == "free"
    assert usage_window_start() > 0


def test_expired_pro_state_falls_back_to_free(tmp_path: Path, monkeypatch):
    home = tmp_path / "home"
    subject = "expired-state-user"
    start = 1_700_000_000
    monkeypatch.setattr(subscription_store.time, "time", lambda: start)
    set_plan(home, subject, "pro", duration_days=1)

    monkeypatch.setattr(subscription_store.time, "time", lambda: start + 86_401)
    state = get_state(home, subject)

    assert state.plan == "free"
    assert state.status == "active"
    assert state.source == "expired"
    assert state.current_period_end is None


def test_expired_pro_quota_is_enforced_and_expiration_persists(tmp_path: Path, monkeypatch):
    home = tmp_path / "home"
    subject = "expired-quota-user"
    start = 1_700_000_000
    monkeypatch.setattr(subscription_store.time, "time", lambda: start)
    set_plan(home, subject, "pro", duration_days=1)

    monkeypatch.setattr(subscription_store.time, "time", lambda: start + 86_401)
    monkeypatch.setitem(subscription_store.PLANS["free"]["limits"], "agent_requests_month", 0)
    with pytest.raises(QuotaExceeded) as exc:
        reserve_usage(home, subject, "agent_requests_month")

    assert exc.value.plan == "free"
    with sqlite3.connect(subscription_store.db_path_for_home(home)) as conn:
        plan = conn.execute(
            "SELECT plan FROM subscription_state WHERE subject_id = ?", (subject,)
        ).fetchone()[0]
    assert plan == "free"


def test_admin_regrant_extends_an_active_pro_period(tmp_path: Path, monkeypatch):
    home = tmp_path / "home"
    subject = "extended-pro-user"
    start = 1_700_000_000
    monkeypatch.setattr(subscription_store.time, "time", lambda: start)
    first = set_plan(home, subject, "pro", duration_days=30)
    extended = set_plan(home, subject, "pro", duration_days=10, extend_existing=True)

    assert extended.current_period_start == first.current_period_start
    assert extended.current_period_end == first.current_period_end + 10 * 86_400


def test_credit_plans_reserve_cost_and_settle_once(tmp_path: Path):
    home = tmp_path / "home"
    subject = "credits-user"
    set_plan(home, subject, "standard")

    reservation = reserve_credit_usage(home, subject, "call-1", 250_000)
    assert reservation["reserved_micros"] == 250_000
    with pytest.raises(CreditQuotaExceeded) as exc:
        reserve_credit_usage(home, subject, "call-2", 60_000)
    assert exc.value.window == "daily"
    assert exc.value.limit_micros == 300_000

    assert settle_credit_usage(
        home, subject, "call-1", 100_000, provider="openai", model="gpt-test",
        cost_status="actual", cost_source="provider_cost_api",
    ) is True
    assert settle_credit_usage(
        home, subject, "call-1", 100_000, provider="openai", model="gpt-test",
        cost_status="actual", cost_source="provider_cost_api",
    ) is False
    summary = credit_usage_summary(home, subject)
    assert summary["daily"]["used_credits"] == 100
    assert summary["daily"]["reserved_credits"] == 0
    assert summary["daily"]["remaining_credits"] == 200
    assert summary["monthly"]["limit_credits"] == 4_000


def test_credit_plan_skips_request_count_quota(tmp_path: Path):
    home = tmp_path / "home"
    subject = "metered-user"
    set_plan(home, subject, "custom")

    result = reserve_usage(home, subject, "agent_requests_month")

    assert result["plan"] == "custom"
    assert result["limit"] is None
    assert get_state(home, subject).plan == "custom"


def test_legacy_subscription_schema_migrates_without_losing_state(tmp_path: Path):
    home = tmp_path / "home"
    db_path = db_path_for_home(home)
    db_path.parent.mkdir(parents=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """CREATE TABLE subscription_state (
                subject_id TEXT PRIMARY KEY,
                plan TEXT NOT NULL CHECK(plan IN ('free', 'pro')),
                status TEXT NOT NULL,
                source TEXT NOT NULL,
                provider TEXT,
                current_period_start INTEGER,
                current_period_end INTEGER,
                updated_at INTEGER NOT NULL
            )"""
        )
        conn.execute(
            "INSERT INTO subscription_state VALUES (?, 'pro', 'active', 'admin_granted', NULL, 10, NULL, 10)",
            ("legacy-user",),
        )

    assert get_state(home, "legacy-user").plan == "pro"
    updated = set_plan(home, "legacy-user", "extended")
    assert updated.plan == "extended"
