"""A turn that dies on a transient provider failure resumes in the same session, bounded and with backoff."""

from tui_gateway import server as pt


def _emits(monkeypatch):
    calls = []
    monkeypatch.setattr(pt, "_emit", lambda *a, **k: calls.append(a))
    return calls


def test_transient_failure_schedules_backoff_and_counts(monkeypatch):
    _emits(monkeypatch)
    session = {}
    result = {"failure_reason": "overloaded", "error": "HTTP 503"}
    assert pt._transient_resume_delay("s", session, result, "error") == 20.0
    assert session["_transient_resume_n"] == 1
    assert pt._transient_resume_delay("s", session, result, "error") == 40.0


def test_budget_exhausted_stops_and_resets(monkeypatch):
    calls = _emits(monkeypatch)
    session = {"_transient_resume_n": pt._TRANSIENT_RESUME_MAX}
    result = {"failure_reason": "timeout", "error": "read timeout"}
    assert pt._transient_resume_delay("s", session, result, "error") is None
    assert session["_transient_resume_n"] == 0
    assert any("محاولات" in str(c) for c in calls)


def test_non_transient_or_completed_turns_never_resume(monkeypatch):
    _emits(monkeypatch)
    session = {"_transient_resume_n": 3}
    assert pt._transient_resume_delay("s", session, {"failure_reason": "billing"}, "error") is None
    assert session["_transient_resume_n"] == 0
    session["_transient_resume_n"] = 2
    assert pt._transient_resume_delay("s", session, {}, "complete") is None
    assert session["_transient_resume_n"] == 0


def test_user_message_during_wait_wins(monkeypatch):
    import threading
    monkeypatch.setattr(pt.time, "sleep", lambda s: None, raising=False)
    started = []
    monkeypatch.setattr(pt, "_run_prompt_submit", lambda *a, **k: started.append(a))
    session = {"history_lock": threading.Lock(), "running": True}
    pt._schedule_transient_resume("rid", "s", session, 5.0)
    assert started == []
    session = {"history_lock": threading.Lock(), "running": False, "queued_prompt": {"text": "x"}}
    pt._schedule_transient_resume("rid", "s", session, 5.0)
    assert started == []
