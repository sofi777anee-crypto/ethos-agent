"""Canonical, provider-neutral subscription state for Ethos.

This module intentionally does not process payments.  Pro records created here are
marked as ``admin_granted`` or ``trial`` until a signed payment-provider adapter is
connected.
"""
from __future__ import annotations

import sqlite3
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

PLANS: dict[str, dict[str, Any]] = {
    "free": {
        "name": "Free",
        "description": "Core Ethos workspace features.",
        "features": ["chat", "skills", "projects"],
        "limits": {"agent_requests_month": 100, "scheduled_jobs": 3},
    },
    "pro": {
        "name": "Pro",
        "description": "Higher limits and advanced workspace capabilities.",
        "features": ["chat", "skills", "projects", "advanced_tools", "priority_runtime"],
        "limits": {"agent_requests_month": 2000, "scheduled_jobs": 50},
    },
}


@dataclass(frozen=True)
class SubscriptionState:
    subject_id: str
    plan: str
    status: str
    source: str
    provider: str | None
    current_period_start: int | None
    current_period_end: int | None
    updated_at: int


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS subscription_state (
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
        """CREATE TABLE IF NOT EXISTS usage_counters (
            subject_id TEXT NOT NULL,
            feature TEXT NOT NULL,
            window_start INTEGER NOT NULL,
            units INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(subject_id, feature, window_start)
        )"""
    )
    conn.commit()
    return conn


def db_path_for_home(home: Path) -> Path:
    return home / "subscription.sqlite3"


def _state_from_row(row: sqlite3.Row) -> SubscriptionState:
    return SubscriptionState(**dict(row))


def get_state(home: Path, subject_id: str) -> SubscriptionState:
    now = int(time.time())
    conn = _connect(db_path_for_home(home))
    try:
        row = conn.execute(
            "SELECT subject_id, plan, status, source, provider, current_period_start, "
            "current_period_end, updated_at FROM subscription_state WHERE subject_id = ?",
            (subject_id,),
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO subscription_state(subject_id, plan, status, source, updated_at) "
                "VALUES (?, 'free', 'active', 'default', ?)",
                (subject_id, now),
            )
            conn.commit()
            row = conn.execute(
                "SELECT subject_id, plan, status, source, provider, current_period_start, "
                "current_period_end, updated_at FROM subscription_state WHERE subject_id = ?",
                (subject_id,),
            ).fetchone()
        return _state_from_row(row)
    finally:
        conn.close()


def set_plan(home: Path, subject_id: str, plan: str, *, source: str = "admin_granted", status: str = "active") -> SubscriptionState:
    if plan not in PLANS:
        raise ValueError(f"unknown plan: {plan}")
    now = int(time.time())
    period_end = now + 30 * 24 * 60 * 60 if plan == "pro" else None
    conn = _connect(db_path_for_home(home))
    try:
        conn.execute(
            "INSERT INTO subscription_state(subject_id, plan, status, source, provider, "
            "current_period_start, current_period_end, updated_at) VALUES (?, ?, ?, ?, NULL, ?, ?, ?) "
            "ON CONFLICT(subject_id) DO UPDATE SET plan=excluded.plan, status=excluded.status, "
            "source=excluded.source, provider=NULL, current_period_start=excluded.current_period_start, "
            "current_period_end=excluded.current_period_end, updated_at=excluded.updated_at",
            (subject_id, plan, status, source, now if plan == "pro" else None, period_end, now),
        )
        conn.commit()
    finally:
        conn.close()
    return get_state(home, subject_id)


def usage_for(home: Path, subject_id: str, feature: str, window_start: int) -> int:
    conn = _connect(db_path_for_home(home))
    try:
        row = conn.execute(
            "SELECT units FROM usage_counters WHERE subject_id=? AND feature=? AND window_start=?",
            (subject_id, feature, window_start),
        ).fetchone()
        return int(row[0]) if row else 0
    finally:
        conn.close()


def state_payload(home: Path, subject_id: str) -> dict[str, Any]:
    state = get_state(home, subject_id)
    plan = PLANS[state.plan]
    now = int(time.time())
    month_start = now - (now % (30 * 24 * 60 * 60))
    return {
        **asdict(state),
        "features": plan["features"],
        "limits": plan["limits"],
        "usage": {"agent_requests_month": usage_for(home, subject_id, "agent_requests_month", month_start)},
        "payment_configured": False,
        "payment_note": "Pro is currently an administrative/test grant; no payment provider is connected.",
    }
