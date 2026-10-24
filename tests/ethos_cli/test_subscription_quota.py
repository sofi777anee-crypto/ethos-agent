from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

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
