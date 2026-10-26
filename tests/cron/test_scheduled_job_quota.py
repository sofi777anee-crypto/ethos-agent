import pytest

import ethos_constants
from cron import jobs
from ethos_cli.subscription_store import (
    QuotaExceeded,
    db_path_for_home,
    set_plan,
    subscription_home_for_subject,
)


def _slot_count(home, subject):
    import sqlite3
    with sqlite3.connect(db_path_for_home(home)) as conn:
        row = conn.execute("SELECT COUNT(*) FROM scheduled_job_slots WHERE subject_id=?", (subject,)).fetchone()
    return row[0]


def test_owned_job_quota_releases_on_pause_remove_and_enforces_resume(tmp_path, monkeypatch):
    root = tmp_path / "root"
    monkeypatch.setattr(ethos_constants, "get_process_ethos_home", lambda: root)
    subject = "quota_user"
    account_home = subscription_home_for_subject(root, subject)
    set_plan(account_home, subject, "free")

    with jobs.use_cron_store(tmp_path / "profile-a"):
        created = [jobs.create_job(f"prompt {i}", "30m", owner_subject_id=subject) for i in range(3)]
        assert all(job["owner_subject_id"] == subject for job in created)
        assert _slot_count(account_home, subject) == 3

        with pytest.raises(QuotaExceeded):
            jobs.create_job("one too many", "30m", owner_subject_id=subject)

        with pytest.raises(ValueError, match="cannot be updated"):
            jobs.update_job(created[0]["id"], {"owner_subject_id": "other-user"})

        jobs.pause_job(created[0]["id"])
        assert _slot_count(account_home, subject) == 2
        fourth = jobs.create_job("reuses released slot", "30m", owner_subject_id=subject)
        assert fourth["owner_subject_id"] == subject
        with pytest.raises(QuotaExceeded):
            jobs.resume_job(created[0]["id"])

        jobs.remove_job(created[1]["id"])
        assert _slot_count(account_home, subject) == 2
        resumed = jobs.resume_job(created[0]["id"])
        assert resumed["enabled"] is True
        assert _slot_count(account_home, subject) == 3
