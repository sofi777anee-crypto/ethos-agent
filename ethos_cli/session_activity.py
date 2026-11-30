"""Live task activity for one chat session: the numbers behind the top-bar chart sheet.

Every figure is read from the owner's own store at call time:

- ``sessions`` row: model calls (``api_call_count``), token totals, start/last activity.
- ``messages`` tool rows: counts per tool name (pages, commands, files).
- ``async_delegations``: background tasks started from this session.
- ``session_turn_leases``: whether a turn is currently holding the session.
- ``subscription.sqlite3`` next to the state DB: settled credit events for the session.

Ratings are the only thing written here; they live in ``session_ratings.json`` beside the DB.
"""

import json
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

# Tool-name mapping for the sheet's counters.
PAGE_TOOLS = ("browser_exec",)
COMMAND_TOOLS = ("terminal",)
FILE_TOOLS = ("write_file", "patch")
# async_delegations.state values that mean the background task has not finished yet.
RUNNING_DELEGATION_STATES = ("running", "finalizing")

RATINGS_FILE = "session_ratings.json"
_ratings_lock = threading.Lock()


def _count_for(tools: Dict[str, int], names: tuple) -> int:
    return sum(tools.get(name, 0) for name in names)


def _read_ratings(home: Path) -> Dict[str, Any]:
    path = home / RATINGS_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_rating(home: Path, session_id: str, stars: int) -> Dict[str, Any]:
    """Store the latest rating for a session (one value per session, overwritten)."""
    record = {"stars": int(stars), "updated_at": time.time()}
    with _ratings_lock:
        data = _read_ratings(home)
        data[session_id] = record
        home.mkdir(parents=True, exist_ok=True)
        tmp = home / f"{RATINGS_FILE}.tmp"
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, home / RATINGS_FILE)
    return record


def build_activity(db_path: Path, session_id: str) -> Optional[Dict[str, Any]]:
    """Return the activity snapshot for ``session_id``, or None if the session is not in ``db_path``."""
    if not db_path.exists():
        return None
    home = db_path.parent
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT id, title, model, started_at, ended_at, last_activity_at, api_call_count, "
            "tool_call_count, input_tokens, output_tokens, message_count "
            "FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        if row is None:
            return None
        now = time.time()

        tools = {
            r["tool_name"]: r["n"]
            for r in conn.execute(
                "SELECT tool_name, COUNT(*) AS n FROM messages "
                "WHERE session_id = ? AND role = 'tool' AND tool_name IS NOT NULL GROUP BY tool_name",
                (session_id,),
            )
        }

        bg_rows = conn.execute(
            "SELECT state, COUNT(*) AS n FROM async_delegations "
            "WHERE origin_session_id = ? OR origin_session = ? GROUP BY state",
            (session_id, session_id),
        ).fetchall()
        bg_total = sum(r["n"] for r in bg_rows)
        bg_running = sum(r["n"] for r in bg_rows if r["state"] in RUNNING_DELEGATION_STATES)

        try:
            lease = conn.execute(
                "SELECT 1 FROM session_turn_leases WHERE conversation_id = ? AND expires_at > ?",
                (session_id, now),
            ).fetchone()
            running = lease is not None or bg_running > 0
        except sqlite3.OperationalError:
            running = bg_running > 0
    finally:
        conn.close()

    credits_micros = 0
    sub_path = home / "subscription.sqlite3"
    if sub_path.exists():
        sub = sqlite3.connect(f"file:{sub_path}?mode=ro", uri=True, timeout=5)
        try:
            credits_micros = sub.execute(
                "SELECT COALESCE(SUM(cost_micros), 0) FROM credit_usage_events WHERE session_id = ?",
                (session_id,),
            ).fetchone()[0]
        except sqlite3.OperationalError:
            credits_micros = 0
        finally:
            sub.close()

    started = float(row["started_at"] or now)
    if running:
        end = now
    else:
        end = float(row["ended_at"] or row["last_activity_at"] or started)
    time_worked = max(0.0, end - started)

    rating = _read_ratings(home).get(session_id)
    return {
        "session_id": session_id,
        "title": row["title"] or "",
        "model": row["model"] or "",
        "created_at": started,
        "running": bool(running),
        "time_worked_seconds": round(time_worked, 1),
        "background": {
            "total": bg_total,
            "running": bg_running,
            "finished": bg_total - bg_running,
        },
        "pages_viewed": _count_for(tools, PAGE_TOOLS),
        "commands_run": _count_for(tools, COMMAND_TOOLS),
        "files_created": _count_for(tools, FILE_TOOLS),
        "api_calls": int(row["api_call_count"] or 0),
        "tool_calls": sum(tools.values()),
        "credits_used": round(credits_micros / 1000.0, 3),
        "tokens": {"input": int(row["input_tokens"] or 0), "output": int(row["output_tokens"] or 0)},
        "rating": rating,
        "server_time": now,
    }
