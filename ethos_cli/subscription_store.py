"""Canonical, provider-neutral subscription state for Ethos.

This module intentionally does not process payments.  Pro records created here are
marked as ``admin_granted`` or ``trial`` until a signed payment-provider adapter is
connected.
"""
from __future__ import annotations

import sqlite3
import re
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


class QuotaExceeded(Exception):
    """Raised when an atomic entitlement reservation would exceed the plan limit."""

    def __init__(self, *, subject_id: str, plan: str, feature: str, used: int, limit: int):
        self.subject_id, self.plan, self.feature = subject_id, plan, feature
        self.used, self.limit = used, limit
        super().__init__(f"{feature} quota exceeded for {plan}: {used}/{limit}")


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

def subscription_home_for_subject(process_home: Path, subject_id: str) -> Path:
    """Return the canonical per-account home used by subscription state and quotas."""
    candidate = str(subject_id or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", candidate):
        raise ValueError("invalid subscription subject")
    return Path(process_home) / "users" / candidate

def usage_window_start(now: int | None = None) -> int:
    """Return the fixed 30-day bucket used by both enforcement and UI reporting."""
    value = int(time.time() if now is None else now)
    return value - (value % (30 * 24 * 60 * 60))


def _state_from_row(row: sqlite3.Row) -> SubscriptionState:
    return SubscriptionState(**dict(row))


def _expire_subscription_if_due(conn: sqlite3.Connection, subject_id: str, now: int) -> None:
    """Fall back to Free when a time-bounded plan has ended."""
    conn.execute(
        "UPDATE subscription_state SET plan='free', status='active', source='expired', provider=NULL, "
        "current_period_start=NULL, current_period_end=NULL, updated_at=? "
        "WHERE subject_id=? AND plan <> 'free' AND current_period_end IS NOT NULL AND current_period_end <= ?",
        (now, subject_id, now),
    )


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
                "INSERT OR IGNORE INTO subscription_state(subject_id, plan, status, source, updated_at) "
                "VALUES (?, 'free', 'active', 'default', ?)",
                (subject_id, now),
            )
        _expire_subscription_if_due(conn, subject_id, now)
        conn.commit()
        row = conn.execute(
            "SELECT subject_id, plan, status, source, provider, current_period_start, "
            "current_period_end, updated_at FROM subscription_state WHERE subject_id = ?",
            (subject_id,),
        ).fetchone()
        return _state_from_row(row)
    finally:
        conn.close()


def set_plan(
    home: Path,
    subject_id: str,
    plan: str,
    *,
    source: str = "admin_granted",
    status: str = "active",
    duration_days: int | None = 30,
    extend_existing: bool = False,
) -> SubscriptionState:
    if plan not in PLANS:
        raise ValueError(f"unknown plan: {plan}")
    if plan == "pro" and duration_days is not None and not 1 <= duration_days <= 3650:
        raise ValueError("duration_days must be between 1 and 3650, or None for no expiration")
    now = int(time.time())
    period_start = now if plan == "pro" else None
    period_end = now + duration_days * 24 * 60 * 60 if plan == "pro" and duration_days is not None else None
    conn = _connect(db_path_for_home(home))
    try:
        if plan == "pro" and extend_existing:
            conn.execute("BEGIN IMMEDIATE")
            _expire_subscription_if_due(conn, subject_id, now)
            current = conn.execute(
                "SELECT plan, status, current_period_start, current_period_end "
                "FROM subscription_state WHERE subject_id = ?",
                (subject_id,),
            ).fetchone()
            if (current is not None and current["plan"] == "pro"
                    and current["status"] in {"active", "trialing"}
                    and current["current_period_end"] is not None
                    and int(current["current_period_end"]) > now
                    and duration_days is not None):
                period_start = int(current["current_period_start"] or now)
                period_end = int(current["current_period_end"]) + duration_days * 24 * 60 * 60
        conn.execute(
            "INSERT INTO subscription_state(subject_id, plan, status, source, provider, "
            "current_period_start, current_period_end, updated_at) VALUES (?, ?, ?, ?, NULL, ?, ?, ?) "
            "ON CONFLICT(subject_id) DO UPDATE SET plan=excluded.plan, status=excluded.status, "
            "source=excluded.source, provider=NULL, current_period_start=excluded.current_period_start, "
            "current_period_end=excluded.current_period_end, updated_at=excluded.updated_at",
            (subject_id, plan, status, source, period_start, period_end, now),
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


def reserve_usage(home: Path, subject_id: str, feature: str, units: int = 1) -> dict[str, Any]:
    """Atomically reserve usage before an expensive agent request is started."""
    if units < 1:
        raise ValueError("units must be positive")
    now = int(time.time())
    window_start = usage_window_start(now)
    conn = _connect(db_path_for_home(home))
    expired_during_reservation = False
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT plan, status, current_period_end FROM subscription_state WHERE subject_id = ?",
            (subject_id,),
        ).fetchone()
        if row is None:
            now = int(time.time())
            conn.execute(
                "INSERT INTO subscription_state(subject_id, plan, status, source, updated_at) "
                "VALUES (?, 'free', 'active', 'default', ?)",
                (subject_id, now),
            )
            plan, status = "free", "active"
        else:
            plan, status = str(row["plan"]), str(row["status"])
            if row["current_period_end"] is not None and int(row["current_period_end"]) <= now:
                _expire_subscription_if_due(conn, subject_id, now)
                plan, status = "free", "active"
                expired_during_reservation = True
        if status not in {"active", "trialing"}:
            raise QuotaExceeded(subject_id=subject_id, plan=plan, feature=feature, used=0, limit=0)
        limit = int(PLANS.get(plan, PLANS["free"])["limits"].get(feature, 0))
        current = conn.execute(
            "SELECT units FROM usage_counters WHERE subject_id=? AND feature=? AND window_start=?",
            (subject_id, feature, window_start),
        ).fetchone()
        used = int(current[0]) if current else 0
        if used + units > limit:
            raise QuotaExceeded(subject_id=subject_id, plan=plan, feature=feature, used=used, limit=limit)
        conn.execute(
            "INSERT INTO usage_counters(subject_id, feature, window_start, units) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(subject_id, feature, window_start) DO UPDATE SET units=units+excluded.units",
            (subject_id, feature, window_start, units),
        )
        conn.commit()
        return {"subject_id": subject_id, "plan": plan, "feature": feature, "used": used + units, "limit": limit, "window_start": window_start}
    except QuotaExceeded:
        if expired_during_reservation:
            conn.commit()
        else:
            conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def state_payload(home: Path, subject_id: str) -> dict[str, Any]:
    state = get_state(home, subject_id)
    plan = PLANS[state.plan]
    now = int(time.time())
    month_start = usage_window_start(now)
    return {
        **asdict(state),
        "features": plan["features"],
        "limits": plan["limits"],
        "usage": {"agent_requests_month": usage_for(home, subject_id, "agent_requests_month", month_start)},
        "payment_configured": False,
        "payment_note": "Pro is currently an administrative/test grant; no payment provider is connected.",
    }
