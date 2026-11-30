"""Tests for the chat task-activity snapshot and saved ratings."""

import json
import sqlite3
import time
from pathlib import Path

import pytest

from ethos_cli import session_activity as activity


def _make_state_db(home: Path) -> Path:
    home.mkdir(parents=True, exist_ok=True)
    db = home / "state.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        """
        CREATE TABLE sessions (
            id TEXT PRIMARY KEY, title TEXT, model TEXT, started_at REAL, ended_at REAL,
            last_activity_at REAL, api_call_count INTEGER, tool_call_count INTEGER,
            input_tokens INTEGER, output_tokens INTEGER, message_count INTEGER
        );
        CREATE TABLE messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL,
            role TEXT NOT NULL, tool_name TEXT
        );
        CREATE TABLE async_delegations (
            delegation_id TEXT PRIMARY KEY, origin_session TEXT, origin_session_id TEXT,
            origin_ui_session_id TEXT, state TEXT
        );
        CREATE TABLE session_turn_leases (
            conversation_id TEXT PRIMARY KEY, holder TEXT, acquired_at REAL, expires_at REAL
        );
        """
    )
    conn.commit()
    conn.close()
    return db


def _seed(db: Path, session_id: str = "s1") -> None:
    now = time.time()
    conn = sqlite3.connect(db)
    conn.execute(
        "INSERT INTO sessions VALUES (?, 'Demo', 'm', ?, ?, ?, 4, 9, 100, 20, 6)",
        (session_id, now - 120, now - 60, now - 60),
    )
    tools = ["terminal", "terminal", "write_file", "patch", "browser_exec", None, "read_file"]
    for name in tools:
        conn.execute(
            "INSERT INTO messages (session_id, role, tool_name) VALUES (?, 'tool', ?)",
            (session_id, name),
        )
    conn.execute(
        "INSERT INTO messages (session_id, role, tool_name) VALUES (?, 'user', 'terminal')",
        (session_id,),
    )
    conn.execute("INSERT INTO async_delegations VALUES ('d1', ?, '', '', 'running')", (session_id,))
    conn.execute("INSERT INTO async_delegations VALUES ('d2', ?, '', '', 'done')", (session_id,))
    conn.execute("INSERT INTO async_delegations VALUES ('d3', 'other', '', '', 'running')")
    conn.commit()
    conn.close()


def test_build_activity_counts_follow_tool_mapping(tmp_path: Path) -> None:
    db = _make_state_db(tmp_path / "home")
    _seed(db)

    snap = activity.build_activity(db, "s1")

    assert snap is not None
    assert snap["commands_run"] == 2  # terminal rows only, not the user row
    assert snap["files_created"] == 2  # write_file + patch
    assert snap["pages_viewed"] == 1  # browser_exec
    assert snap["tool_calls"] == 6
    assert snap["api_calls"] == 4
    assert snap["background"] == {"total": 2, "running": 1, "finished": 1}
    assert snap["running"] is True  # a background task is still running
    assert snap["tokens"] == {"input": 100, "output": 20}
    assert snap["credits_used"] == 0.0
    assert snap["rating"] is None


def test_build_activity_unknown_session_returns_none(tmp_path: Path) -> None:
    db = _make_state_db(tmp_path / "home")
    assert activity.build_activity(db, "missing") is None


def test_build_activity_missing_db_returns_none(tmp_path: Path) -> None:
    assert activity.build_activity(tmp_path / "nope.db", "s1") is None


def test_credits_come_from_subscription_store(tmp_path: Path) -> None:
    home = tmp_path / "home"
    db = _make_state_db(home)
    _seed(db)
    sub = sqlite3.connect(home / "subscription.sqlite3")
    sub.execute("CREATE TABLE credit_usage_events (session_id TEXT, cost_micros INTEGER)")
    sub.executemany(
        "INSERT INTO credit_usage_events VALUES (?, ?)",
        [("s1", 1500), ("s1", 500), ("other", 99000)],
    )
    sub.commit()
    sub.close()

    snap = activity.build_activity(db, "s1")

    assert snap is not None
    assert snap["credits_used"] == 2.0


def test_running_false_when_nothing_in_flight(tmp_path: Path) -> None:
    db = _make_state_db(tmp_path / "home")
    _seed(db)
    conn = sqlite3.connect(db)
    conn.execute("UPDATE async_delegations SET state = 'done' WHERE origin_session = 's1'")
    conn.commit()
    conn.close()

    snap = activity.build_activity(db, "s1")

    assert snap is not None
    assert snap["running"] is False


def test_save_rating_overwrites_per_session(tmp_path: Path) -> None:
    home = tmp_path / "home"
    activity.save_rating(home, "s1", 3)
    record = activity.save_rating(home, "s1", 5)
    activity.save_rating(home, "s2", 1)

    data = json.loads((home / activity.RATINGS_FILE).read_text(encoding="utf-8"))
    assert data["s1"]["stars"] == 5
    assert data["s2"]["stars"] == 1
    assert record["stars"] == 5
    assert set(data) == {"s1", "s2"}


def test_rating_appears_in_snapshot(tmp_path: Path) -> None:
    home = tmp_path / "home"
    db = _make_state_db(home)
    _seed(db)
    activity.save_rating(home, "s1", 4)

    snap = activity.build_activity(db, "s1")

    assert snap is not None
    assert snap["rating"]["stars"] == 4


@pytest.mark.parametrize("bad", [0, 6])
def test_rating_route_rejects_out_of_range(bad: int) -> None:
    from pydantic import ValidationError

    from ethos_cli.web_routers.session_activity import RatingUpdate

    with pytest.raises(ValidationError):
        RatingUpdate(stars=bad)
