from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3

import pytest

import ethos_cli.subscription_store as subscription_store
from ethos_cli.subscription_store import QuotaExceeded, get_state, reserve_usage, set_plan, usage_window_start


def test_free_defaults_and_enforces_monthly_limit(tmp_path: Path):
    home = tmp_path / "home"
    subject = "free-user"
    assert get_state(home, subject).plan == "free"
    for _ in range(100):
        reserve_usage(home, subject, "agent_requests_month")
    with pytest.raises(QuotaExceeded) as exc:
        reserve_usage(home, subject, "agent_requests_month")
    assert exc.value.used == 100
    assert exc.value.limit == 100
    assert exc.value.plan == "free"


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
