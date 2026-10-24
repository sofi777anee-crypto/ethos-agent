from pathlib import Path

import pytest

from ethos_cli.subscription_concurrency import reserve_concurrent_task, release_concurrent_task
from ethos_cli.subscription_store import QuotaExceeded, set_plan, state_payload


def test_concurrent_turn_limit_is_enforced_and_released(tmp_path: Path):
    home = tmp_path / "home"
    subject = "free-user"
    set_plan(home, subject, "free")

    first = reserve_concurrent_task(home, subject, "turn-1")
    assert first["used"] == 1
    assert state_payload(home, subject)["usage"]["concurrent_tasks"] == 1
    with pytest.raises(QuotaExceeded) as exc:
        reserve_concurrent_task(home, subject, "turn-2")
    assert exc.value.feature == "concurrent_tasks"
    assert exc.value.limit == 1

    release_concurrent_task(home, subject, "turn-1")
    assert state_payload(home, subject)["usage"]["concurrent_tasks"] == 0
    second = reserve_concurrent_task(home, subject, "turn-2")
    assert second["used"] == 1


def test_expired_concurrent_lease_is_reclaimed(tmp_path: Path):
    home = tmp_path / "home"
    subject = "free-user"

    first = reserve_concurrent_task(home, subject, "turn-old", now=1000, ttl_seconds=60)
    assert first["used"] == 1
    next_turn = reserve_concurrent_task(home, subject, "turn-new", now=1061, ttl_seconds=60)

    assert next_turn["used"] == 1
    assert next_turn["lease_id"] == "turn-new"
