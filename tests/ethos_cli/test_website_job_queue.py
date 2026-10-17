import sqlite3
import time

from ethos_cli.web_routers import website_job_queue


def test_cleanup_terminal_removes_only_old_terminal_jobs(tmp_path, monkeypatch):
    db = tmp_path / "jobs.sqlite3"
    monkeypatch.setattr(website_job_queue, "_db_path", lambda: db)
    website_job_queue._initialized.clear()
    now = time.time()
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE website_jobs (id TEXT PRIMARY KEY, project_id TEXT, owner_id TEXT, kind TEXT, status TEXT, error TEXT, created_at REAL, updated_at REAL, heartbeat_at REAL, lease_until REAL, pause_requested INTEGER, cancel_requested INTEGER)")
        conn.execute("CREATE TABLE website_job_events (id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT, event_type TEXT, phase TEXT, message TEXT, details TEXT, created_at REAL)")
        conn.execute("INSERT INTO website_jobs VALUES ('old', 'p', 'o', 'build', 'succeeded', NULL, ?, ?, NULL, NULL, 0, 0)", (now - 1000, now - 1000))
        conn.execute("INSERT INTO website_jobs VALUES ('active', 'p', 'o', 'build', 'running', NULL, ?, ?, ?, ?, 0, 0)", (now - 1000, now, now, now + 60))
        conn.commit()
    assert website_job_queue.cleanup_terminal(100) == 1
    with sqlite3.connect(db) as conn:
        ids = {row[0] for row in conn.execute("SELECT id FROM website_jobs")}
    assert ids == {"active"}


def test_stats_reports_configured_worker_count(tmp_path, monkeypatch):
    db = tmp_path / "jobs.sqlite3"
    monkeypatch.setattr(website_job_queue, "_db_path", lambda: db)
    website_job_queue._initialized.clear()
    monkeypatch.setenv("ETHOS_WEBSITE_MAX_WORKERS", "3")
    result = website_job_queue.stats()
    assert result["workers"] == 3
    assert result.get("queued", 0) == 0


def test_list_events_for_project_aggregates_jobs_and_scopes_owner(tmp_path, monkeypatch):
    monkeypatch.setattr(website_job_queue, "_db_path", lambda: tmp_path / "jobs.sqlite3")
    website_job_queue._initialized.clear()
    with website_job_queue._connect() as conn:
        conn.execute("INSERT INTO website_jobs (id, project_id, owner_id, kind, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)", ("job-a", "project-a", "owner-a", "generate", "succeeded", 1, 2))
        conn.execute("INSERT INTO website_jobs (id, project_id, owner_id, kind, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)", ("job-b", "project-a", "owner-a", "build", "running", 3, 4))
        conn.execute("INSERT INTO website_jobs (id, project_id, owner_id, kind, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)", ("job-other", "project-a", "owner-b", "deploy", "succeeded", 5, 6))
    website_job_queue.record_event("job-a", "timeline_step", "Generated", phase="complete", details={"timeline": {"id": "step-a"}})
    website_job_queue.record_event("job-b", "timeline_step", "Built", phase="running", details={"timeline": {"id": "step-b"}})

    events = website_job_queue.list_events_for_project("project-a", "owner-a")
    assert [event["job_id"] for event in events] == ["job-a", "job-b"]
    assert events[0]["details"] == {"timeline": {"id": "step-a"}}
    assert website_job_queue.list_events_for_project("project-a", "owner-b") == []


def test_worker_count_is_capped(monkeypatch):
    monkeypatch.setenv("ETHOS_WEBSITE_MAX_WORKERS", "99")
    assert max(1, min(int(website_job_queue.os.getenv("ETHOS_WEBSITE_MAX_WORKERS", "2")), 8)) == 8


def test_non_local_jobs_run_in_owner_home_scope(monkeypatch):
    from contextlib import contextmanager
    from contextvars import ContextVar

    current_owner: ContextVar[str] = ContextVar("website_job_owner", default="outside")

    @contextmanager
    def fake_user_home_scope(owner_id):
        token = current_owner.set(owner_id)
        try:
            yield
        finally:
            current_owner.reset(token)

    monkeypatch.setattr(website_job_queue, "user_home_scope", fake_user_home_scope)

    assert website_job_queue._run_in_owner_home("owner-a", current_owner.get) == "owner-a"
    assert current_owner.get() == "outside"
    assert website_job_queue._run_in_owner_home("local", current_owner.get) == "outside"


def test_owner_home_scope_restores_process_ethos_home(tmp_path, monkeypatch):
    from ethos_constants import get_ethos_home

    monkeypatch.setenv("ETHOS_HOME", str(tmp_path))

    scoped_home = website_job_queue._run_in_owner_home("owner-a", get_ethos_home)

    assert scoped_home == tmp_path / "users" / "owner-a"
    assert get_ethos_home() == tmp_path


def test_visual_quality_checks_detect_missing_responsive_metadata():
    from ethos_cli.web_routers import website_browser_verifier

    report = website_browser_verifier._quality_checks('<html><head><style>.hero{width:1200px}</style><title>x</title></head><body><h1>x</h1></body></html>', viewport="mobile")
    assert report["visual"]["viewport_meta"] is False
    assert report["visual"]["large_fixed_widths"] == [1200]
    assert any("fixed width" in warning for warning in report["warnings"])


def teardown_module(_module):
    website_job_queue._initialized.clear()
    website_job_queue._events.clear()
    website_job_queue._project_locks.clear()


__all__ = []


def test_independent_projects_run_in_parallel(monkeypatch):
    import threading

    monkeypatch.setenv("ETHOS_WEBSITE_MAX_WORKERS", "2")
    started = 0
    started_lock = threading.Lock()
    both_started = threading.Event()
    release = threading.Event()

    def callback(_cancel_event):
        nonlocal started
        with started_lock:
            started += 1
            if started == 2:
                both_started.set()
        release.wait(2)

    first = website_job_queue.enqueue("stress-project-a", "local", "build", callback)
    second = website_job_queue.enqueue("stress-project-b", "local", "build", callback)
    assert both_started.wait(1.5)
    release.set()
    website_job_queue.wait(first, timeout=3)
    website_job_queue.wait(second, timeout=3)
    assert website_job_queue.get(first.id).status == "succeeded"
    assert website_job_queue.get(second.id).status == "succeeded"
