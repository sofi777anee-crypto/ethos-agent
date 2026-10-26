from concurrent.futures import ThreadPoolExecutor

import pytest

from ethos_cli.subscription_store import (
    QuotaExceeded,
    reserve_scheduled_job,
    release_scheduled_job,
    set_plan,
    state_payload,
    subscription_home_for_subject,
)


def test_scheduled_job_slots_are_idempotent_and_shared_across_profiles(tmp_path):
    root = tmp_path / "account-root"
    subject = "account_1"
    home = subscription_home_for_subject(root, subject)
    set_plan(home, subject, "free")

    reserve_scheduled_job(home, subject, "/profiles/one:job-a")
    assert reserve_scheduled_job(home, subject, "/profiles/one:job-a")["reserved"] is False
    reserve_scheduled_job(home, subject, "/profiles/two:job-b")
    reserve_scheduled_job(home, subject, "/profiles/three:job-c")
    assert state_payload(home, subject)["usage"]["scheduled_jobs"] == 3
    with pytest.raises(QuotaExceeded) as exc:
        reserve_scheduled_job(home, subject, "/profiles/four:job-d")
    assert (exc.value.feature, exc.value.used, exc.value.limit) == ("scheduled_jobs", 3, 3)

    release_scheduled_job(home, subject, "/profiles/one:job-a")
    release_scheduled_job(home, subject, "/profiles/one:job-a")
    assert reserve_scheduled_job(home, subject, "/profiles/four:job-d")["reserved"] is True


def test_scheduled_job_slot_limit_is_atomic_under_concurrency(tmp_path):
    root = tmp_path / "account-root"
    subject = "parallel_account"
    home = subscription_home_for_subject(root, subject)
    set_plan(home, subject, "free")

    def reserve(i):
        try:
            reserve_scheduled_job(home, subject, f"profile-{i}:job-{i}")
            return True
        except QuotaExceeded:
            return False

    with ThreadPoolExecutor(max_workers=12) as pool:
        accepted = list(pool.map(reserve, range(20)))
    assert sum(accepted) == 3
