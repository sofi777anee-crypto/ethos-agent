"""Per-account concurrent agent-turn leases for subscription plans."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Any

from ethos_cli.subscription_store import PLANS, QuotaExceeded, _connect as _subscription_connect, db_path_for_home

_DEFAULT_LEASE_TTL_SECONDS = 6 * 60 * 60


def _connect(home: Path) -> sqlite3.Connection:
    conn = _subscription_connect(db_path_for_home(Path(home)))
    conn.execute(
        """CREATE TABLE IF NOT EXISTS concurrent_task_leases (
            subject_id TEXT NOT NULL,
            lease_id TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            PRIMARY KEY(subject_id, lease_id)
        )"""
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_task_leases_subject_expiry "
        "ON concurrent_task_leases(subject_id, expires_at)"
    )
    conn.commit()
    return conn


def reserve_concurrent_task(
    home: Path,
    subject_id: str,
    lease_id: str,
    *,
    now: int | None = None,
    ttl_seconds: int = _DEFAULT_LEASE_TTL_SECONDS,
) -> dict[str, Any] | None:
    """Claim a concurrent turn slot, returning None only when the plan is unlimited."""
    if not lease_id or len(lease_id) > 240:
        raise ValueError("lease_id must contain 1..240 characters")
    timestamp = int(time.time() if now is None else now)
    conn = _connect(home)
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT plan, status, current_period_end FROM subscription_state WHERE subject_id=?",
            (subject_id,),
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO subscription_state(subject_id, plan, status, source, updated_at) "
                "VALUES (?, 'free', 'active', 'default', ?)",
                (subject_id, timestamp),
            )
            plan, status, end = "free", "active", None
        else:
            plan, status, end = str(row["plan"]), str(row["status"]), row["current_period_end"]
        if end is not None and int(end) <= timestamp:
            conn.execute(
                "UPDATE subscription_state SET plan='free', status='active', source='expired', provider=NULL, "
                "current_period_start=NULL, current_period_end=NULL, updated_at=? WHERE subject_id=?",
                (timestamp, subject_id),
            )
            plan, status = "free", "active"
        if status not in {"active", "trialing"}:
            raise QuotaExceeded(subject_id=subject_id, plan=plan, feature="concurrent_tasks", used=0, limit=0)

        config = PLANS.get(plan, PLANS["free"])
        raw_limit = config.get("limits", {}).get("concurrent_tasks")
        if raw_limit is None:
            conn.commit()
            return None
        limit = int(raw_limit)
        conn.execute(
            "DELETE FROM concurrent_task_leases WHERE subject_id=? AND expires_at<=?",
            (subject_id, timestamp),
        )
        exists = conn.execute(
            "SELECT 1 FROM concurrent_task_leases WHERE subject_id=? AND lease_id=?",
            (subject_id, lease_id),
        ).fetchone()
        current = conn.execute(
            "SELECT COUNT(*) FROM concurrent_task_leases WHERE subject_id=?", (subject_id,)
        ).fetchone()
        used = int(current[0]) if current else 0
        if exists:
            conn.execute(
                "UPDATE concurrent_task_leases SET expires_at=? WHERE subject_id=? AND lease_id=?",
                (timestamp + max(60, int(ttl_seconds)), subject_id, lease_id),
            )
            conn.commit()
            return {"subject_id": subject_id, "plan": plan, "lease_id": lease_id, "used": used, "limit": limit}
        if used >= limit:
            raise QuotaExceeded(subject_id=subject_id, plan=plan, feature="concurrent_tasks", used=used, limit=limit)
        conn.execute(
            "INSERT INTO concurrent_task_leases(subject_id, lease_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (subject_id, lease_id, timestamp, timestamp + max(60, int(ttl_seconds))),
        )
        conn.commit()
        return {"subject_id": subject_id, "plan": plan, "lease_id": lease_id, "used": used + 1, "limit": limit}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def release_concurrent_task(home: Path, subject_id: str, lease_id: str) -> None:
    """Release a turn slot once the turn has ended."""
    conn = _connect(home)
    try:
        conn.execute(
            "DELETE FROM concurrent_task_leases WHERE subject_id=? AND lease_id=?",
            (subject_id, lease_id),
        )
        conn.commit()
    finally:
        conn.close()


def active_concurrent_tasks(home: Path, subject_id: str, *, now: int | None = None) -> int:
    """Return non-expired turn leases while pruning abandoned leases."""
    timestamp = int(time.time() if now is None else now)
    conn = _connect(home)
    try:
        conn.execute("DELETE FROM concurrent_task_leases WHERE subject_id=? AND expires_at<=?", (subject_id, timestamp))
        row = conn.execute(
            "SELECT COUNT(*) FROM concurrent_task_leases WHERE subject_id=? AND expires_at>?",
            (subject_id, timestamp),
        ).fetchone()
        conn.commit()
        return int(row[0]) if row else 0
    finally:
        conn.close()
