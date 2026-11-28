"""Canonical, provider-neutral subscription state and usage accounting for Ethos.

This module deliberately does not process payments. New paid-tier access is an
administrative grant while checkout is disabled. Usage credits are an auditable
internal allowance: 1 credit represents $0.001 of measured/estimated provider
cost, stored as integer USD micros to avoid floating-point drift.
"""
from __future__ import annotations

import re
import sqlite3
import time
from dataclasses import asdict, dataclass
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

CREDIT_USD = Decimal("0.001")
USD_MICROS = Decimal("1000000")
RESERVATION_TTL_SECONDS = 6 * 60 * 60

PLANS: dict[str, dict[str, Any]] = {
    "free": {
        "name": "Free",
        "description": "Core Ethos workspace features with a daily provider-cost allowance.",
        "features": ["chat", "skills", "projects", "beta_features"],
        "limits": {"agent_requests_month": None, "daily_credits": 300, "monthly_credits": None, "scheduled_jobs": 3, "concurrent_tasks": 1},
    },
    # Keep Pro as a legacy plan; existing grants are not migrated automatically.
    "pro": {
        "name": "Pro",
        "description": "Legacy administrative/test grant retained for existing accounts.",
        "features": ["chat", "skills", "projects", "advanced_tools", "priority_runtime", "beta_features"],
        "limits": {"agent_requests_month": 2000, "scheduled_jobs": 50, "concurrent_tasks": 20},
    },
    "standard": {
        "name": "Standard",
        "description": "Standard monthly usage.",
        "features": ["chat", "skills", "projects", "deep_research", "website_creation", "wide_research", "beta_features"],
        "limits": {"agent_requests_month": None, "daily_credits": 300, "monthly_credits": 4000, "scheduled_jobs": 20, "concurrent_tasks": 20},
    },
    "custom": {
        "name": "Custom",
        "description": "Customizable monthly usage.",
        "features": ["chat", "skills", "projects", "deep_research", "website_creation", "wide_research", "beta_features"],
        "limits": {"agent_requests_month": None, "daily_credits": 300, "monthly_credits": 8000, "scheduled_jobs": 20, "concurrent_tasks": 20},
    },
    "extended": {
        "name": "Extended",
        "description": "Extended usage for productivity.",
        "features": ["chat", "skills", "projects", "deep_research", "website_creation", "wide_research", "beta_features"],
        "limits": {"agent_requests_month": None, "daily_credits": 1500, "monthly_credits": 40000, "scheduled_jobs": 20, "concurrent_tasks": 20},
    },
}

CREDIT_PLANS = frozenset({"standard", "custom", "extended"})
CREDIT_METERED_PLANS = CREDIT_PLANS | frozenset({"free"})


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
    """Raised when an atomic entitlement reservation would exceed a plan limit."""

    def __init__(self, *, subject_id: str, plan: str, feature: str, used: int, limit: int):
        self.subject_id, self.plan, self.feature = subject_id, plan, feature
        self.used, self.limit = used, limit
        super().__init__(f"{feature} quota exceeded for {plan}: {used}/{limit}")


class CreditQuotaExceeded(Exception):
    """Raised when daily or monthly provider-cost allowance would be exceeded."""

    def __init__(self, *, subject_id: str, plan: str, window: str, used_micros: int, reserved_micros: int, limit_micros: int):
        self.subject_id = subject_id
        self.plan = plan
        self.window = window
        self.used_micros = used_micros
        self.reserved_micros = reserved_micros
        self.limit_micros = limit_micros
        super().__init__(f"{window} credit allowance exceeded for {plan}")


def _create_subscription_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS subscription_state (
            subject_id TEXT PRIMARY KEY,
            plan TEXT NOT NULL CHECK(plan IN ('free', 'pro', 'standard', 'custom', 'extended')),
            status TEXT NOT NULL,
            source TEXT NOT NULL,
            provider TEXT,
            current_period_start INTEGER,
            current_period_end INTEGER,
            updated_at INTEGER NOT NULL
        )"""
    )


def _migrate_subscription_table(conn: sqlite3.Connection) -> None:
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='subscription_state'"
    ).fetchone()
    schema = str(row[0] or "") if row else ""
    if "'standard'" in schema and "'extended'" in schema:
        return
    conn.execute("ALTER TABLE subscription_state RENAME TO subscription_state_legacy")
    _create_subscription_table(conn)
    conn.execute(
        """INSERT INTO subscription_state(
            subject_id, plan, status, source, provider, current_period_start, current_period_end, updated_at
        ) SELECT subject_id, plan, status, source, provider, current_period_start, current_period_end, updated_at
          FROM subscription_state_legacy"""
    )
    conn.execute("DROP TABLE subscription_state_legacy")


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    _create_subscription_table(conn)
    _migrate_subscription_table(conn)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS usage_counters (
            subject_id TEXT NOT NULL,
            feature TEXT NOT NULL,
            window_start INTEGER NOT NULL,
            units INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(subject_id, feature, window_start)
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS credit_usage_events (
            subject_id TEXT NOT NULL,
            event_id TEXT NOT NULL,
            session_id TEXT,
            turn_id TEXT,
            provider TEXT,
            model TEXT,
            cost_micros INTEGER NOT NULL CHECK(cost_micros >= 0),
            cost_status TEXT NOT NULL,
            cost_source TEXT NOT NULL,
            pricing_version TEXT,
            created_at INTEGER NOT NULL,
            PRIMARY KEY(subject_id, event_id)
        )"""
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_credit_usage_subject_time ON credit_usage_events(subject_id, created_at)"
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS credit_reservations (
            subject_id TEXT NOT NULL,
            reservation_id TEXT NOT NULL,
            reserved_micros INTEGER NOT NULL CHECK(reserved_micros >= 0),
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            PRIMARY KEY(subject_id, reservation_id)
        )"""
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_credit_reservations_subject_time ON credit_reservations(subject_id, created_at, expires_at)"
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS scheduled_job_slots (
            subject_id TEXT NOT NULL, job_key TEXT NOT NULL, created_at INTEGER NOT NULL,
            PRIMARY KEY(subject_id, job_key)
        )"""
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_scheduled_job_slots_subject ON scheduled_job_slots(subject_id)")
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


def daily_window_start(now: int | None = None) -> int:
    """UTC calendar-day boundary for the daily credit allowance."""
    value = int(time.time() if now is None else now)
    return value - (value % 86_400)


def usd_to_micros(amount_usd: Decimal | str | float | int) -> int:
    """Convert dollars to integer micros, rounding up so fractional micro-cost is not lost."""
    value = Decimal(str(amount_usd))
    if not value.is_finite() or value < 0:
        raise ValueError("provider cost must be a finite non-negative USD amount")
    return int((value * USD_MICROS).to_integral_value(rounding=ROUND_HALF_UP))


def micros_to_credits(cost_micros: int) -> float:
    """Convert USD micros to credits (1 credit = $0.001)."""
    return max(0, int(cost_micros)) / 1000.0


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
    if plan != "free" and duration_days is not None and not 1 <= duration_days <= 3650:
        raise ValueError("duration_days must be between 1 and 3650, or None for no expiration")
    now = int(time.time())
    period_start = now if plan != "free" else None
    period_end = now + duration_days * 24 * 60 * 60 if plan != "free" and duration_days is not None else None
    conn = _connect(db_path_for_home(home))
    try:
        if plan != "free" and extend_existing:
            conn.execute("BEGIN IMMEDIATE")
            _expire_subscription_if_due(conn, subject_id, now)
            current = conn.execute(
                "SELECT plan, status, current_period_start, current_period_end "
                "FROM subscription_state WHERE subject_id = ?",
                (subject_id,),
            ).fetchone()
            if (current is not None and current["plan"] == plan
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
    """Atomically reserve count-based usage for legacy Free/Pro plans."""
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
        raw_limit = PLANS.get(plan, PLANS["free"])["limits"].get(feature, 0)
        if raw_limit is None:
            conn.commit()
            return {"subject_id": subject_id, "plan": plan, "feature": feature, "used": 0, "limit": None, "window_start": window_start}
        limit = int(raw_limit)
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


def reserve_scheduled_job(home: Path, subject_id: str, job_key: str) -> dict[str, Any]:
    """Atomically reserve one active scheduled-job slot, idempotent across profiles/retries."""
    if not job_key or len(job_key) > 500:
        raise ValueError("job_key must contain 1..500 characters")
    now = int(time.time())
    conn = _connect(db_path_for_home(home))
    expired = False
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT plan, status, current_period_end FROM subscription_state WHERE subject_id=?", (subject_id,)).fetchone()
        if row is None:
            conn.execute("INSERT INTO subscription_state(subject_id, plan, status, source, updated_at) VALUES (?, 'free', 'active', 'default', ?)", (subject_id, now))
            plan, status = "free", "active"
        else:
            plan, status = str(row["plan"]), str(row["status"])
            if row["current_period_end"] is not None and int(row["current_period_end"]) <= now:
                _expire_subscription_if_due(conn, subject_id, now)
                plan, status, expired = "free", "active", True
        if status not in {"active", "trialing"}:
            raise QuotaExceeded(subject_id=subject_id, plan=plan, feature="scheduled_jobs", used=0, limit=0)
        limit = int(PLANS.get(plan, PLANS["free"])["limits"].get("scheduled_jobs", 0))
        slots = conn.execute(
            "SELECT job_key FROM scheduled_job_slots WHERE subject_id=? ORDER BY created_at, job_key",
            (subject_id,),
        ).fetchall()
        existing_index = next((index for index, row in enumerate(slots) if str(row[0]) == job_key), None)
        used = len(slots)
        if existing_index is not None:
            # A plan downgrade can leave more active reservations than the new
            # limit. Preserve the oldest slots deterministically and prevent
            # excess jobs from firing until the user pauses/removes them or the
            # account receives a higher plan.
            if existing_index >= limit:
                raise QuotaExceeded(
                    subject_id=subject_id, plan=plan, feature="scheduled_jobs", used=used, limit=limit,
                )
            conn.commit()
            return {"subject_id": subject_id, "plan": plan, "feature": "scheduled_jobs", "reserved": False}
        if used >= limit:
            raise QuotaExceeded(subject_id=subject_id, plan=plan, feature="scheduled_jobs", used=used, limit=limit)
        conn.execute("INSERT INTO scheduled_job_slots(subject_id, job_key, created_at) VALUES (?, ?, ?)", (subject_id, job_key, now))
        conn.commit()
        return {"subject_id": subject_id, "plan": plan, "feature": "scheduled_jobs", "used": used + 1, "limit": limit, "reserved": True}
    except QuotaExceeded:
        if expired: conn.commit()
        else: conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def release_scheduled_job(home: Path, subject_id: str, job_key: str) -> None:
    """Release a job slot; repeated release is harmless."""
    conn = _connect(db_path_for_home(home))
    try:
        conn.execute("DELETE FROM scheduled_job_slots WHERE subject_id=? AND job_key=?", (subject_id, job_key))
        conn.commit()
    finally:
        conn.close()


def scheduled_jobs_used(home: Path, subject_id: str) -> int:
    """Return the number of active scheduled jobs reserved by an account."""
    conn = _connect(db_path_for_home(home))
    try:
        row = conn.execute(
            "SELECT COUNT(*) FROM scheduled_job_slots WHERE subject_id=?", (subject_id,)
        ).fetchone()
        return int(row[0]) if row else 0
    finally:
        conn.close()


def _credit_limits(plan: str) -> tuple[int | None, int | None]:
    limits = PLANS.get(plan, PLANS["free"])["limits"]
    daily = limits.get("daily_credits")
    monthly = limits.get("monthly_credits")
    return (int(daily) if daily is not None else None, int(monthly) if monthly is not None else None)


def reserve_credit_usage(home: Path, subject_id: str, reservation_id: str, reserve_micros: int) -> dict[str, Any] | None:
    """Reserve a conservative per-call cost estimate atomically before model execution.

    Returns None for plans that do not use internal cost credits. Existing reservations
    are idempotent; concurrent sessions share the same account-level budget.
    """
    if not reservation_id or len(reservation_id) > 240:
        raise ValueError("reservation_id must contain 1..240 characters")
    if isinstance(reserve_micros, bool) or int(reserve_micros) < 0:
        raise ValueError("reserve_micros must be a non-negative integer")
    reserve_micros = int(reserve_micros)
    now = int(time.time())
    daily_start = daily_window_start(now)
    month_start = usage_window_start(now)
    conn = _connect(db_path_for_home(home))
    expired_during_reservation = False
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
            raise CreditQuotaExceeded(subject_id=subject_id, plan=plan, window="status", used_micros=0, reserved_micros=0, limit_micros=0)
        daily_credits, monthly_credits = _credit_limits(plan)
        if daily_credits is None and monthly_credits is None:
            conn.commit()
            return None
        existing = conn.execute(
            "SELECT reserved_micros FROM credit_reservations WHERE subject_id=? AND reservation_id=?",
            (subject_id, reservation_id),
        ).fetchone()
        if existing is not None:
            conn.commit()
            return {"subject_id": subject_id, "plan": plan, "reservation_id": reservation_id,
                    "reserved_micros": int(existing[0]),
                    "daily_limit_micros": daily_credits * 1000 if daily_credits is not None else None,
                    "monthly_limit_micros": monthly_credits * 1000 if monthly_credits is not None else None}
        conn.execute("DELETE FROM credit_reservations WHERE expires_at <= ?", (now,))
        limits = tuple(
            (window, start, credits * 1000)
            for window, start, credits in (
                ("daily", daily_start, daily_credits),
                ("monthly", month_start, monthly_credits),
            )
            if credits is not None
        )
        for window, start, limit_micros in limits:
            used_row = conn.execute(
                "SELECT COALESCE(SUM(cost_micros), 0) FROM credit_usage_events WHERE subject_id=? AND created_at>=?",
                (subject_id, start),
            ).fetchone()
            reserved_row = conn.execute(
                "SELECT COALESCE(SUM(reserved_micros), 0) FROM credit_reservations "
                "WHERE subject_id=? AND created_at>=? AND expires_at>?",
                (subject_id, start, now),
            ).fetchone()
            used_micros = int(used_row[0] or 0)
            reserved_micros = int(reserved_row[0] or 0)
            if used_micros + reserved_micros + reserve_micros > limit_micros:
                raise CreditQuotaExceeded(subject_id=subject_id, plan=plan, window=window,
                                          used_micros=used_micros, reserved_micros=reserved_micros,
                                          limit_micros=limit_micros)
        conn.execute(
            "INSERT INTO credit_reservations(subject_id, reservation_id, reserved_micros, created_at, expires_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (subject_id, reservation_id, reserve_micros, now, now + RESERVATION_TTL_SECONDS),
        )
        conn.commit()
        return {"subject_id": subject_id, "plan": plan, "reservation_id": reservation_id,
                "reserved_micros": reserve_micros,
                "daily_limit_micros": daily_credits * 1000 if daily_credits is not None else None,
                "monthly_limit_micros": monthly_credits * 1000 if monthly_credits is not None else None}
    except CreditQuotaExceeded:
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


def settle_credit_usage(
    home: Path,
    subject_id: str,
    event_id: str,
    cost_micros: int,
    *,
    session_id: str | None = None,
    turn_id: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    cost_status: str = "estimated",
    cost_source: str = "official_docs_snapshot",
    pricing_version: str | None = None,
) -> bool:
    """Record one cost event and consume its matching reservation exactly once."""
    if not event_id or len(event_id) > 240:
        raise ValueError("event_id must contain 1..240 characters")
    if isinstance(cost_micros, bool) or int(cost_micros) < 0:
        raise ValueError("cost_micros must be a non-negative integer")
    now = int(time.time())
    conn = _connect(db_path_for_home(home))
    try:
        conn.execute("BEGIN IMMEDIATE")
        result = conn.execute(
            """INSERT OR IGNORE INTO credit_usage_events(
                subject_id, event_id, session_id, turn_id, provider, model,
                cost_micros, cost_status, cost_source, pricing_version, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (subject_id, event_id, session_id, turn_id, provider, model, int(cost_micros),
             cost_status, cost_source, pricing_version, now),
        )
        inserted = result.rowcount > 0
        conn.execute(
            "DELETE FROM credit_reservations WHERE subject_id=? AND reservation_id=?",
            (subject_id, event_id),
        )
        conn.commit()
        return inserted
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def release_credit_reservation(home: Path, subject_id: str, reservation_id: str) -> None:
    """Release an unused preflight reservation."""
    conn = _connect(db_path_for_home(home))
    try:
        conn.execute("DELETE FROM credit_reservations WHERE subject_id=? AND reservation_id=?", (subject_id, reservation_id))
        conn.commit()
    finally:
        conn.close()


def credit_usage_summary(home: Path, subject_id: str, *, now: int | None = None) -> dict[str, Any]:
    """Daily and fixed-30-day credit usage, pending estimates, balance, and cost provenance."""
    now = int(time.time() if now is None else now)
    day_start, month_start = daily_window_start(now), usage_window_start(now)
    state = get_state(home, subject_id)
    daily_credits, monthly_credits = _credit_limits(state.plan)
    conn = _connect(db_path_for_home(home))
    try:
        conn.execute("DELETE FROM credit_reservations WHERE expires_at <= ?", (now,))
        def totals(start: int) -> tuple[int, int, int]:
            usage = conn.execute(
                "SELECT COALESCE(SUM(cost_micros), 0), COUNT(*), "
                "COALESCE(SUM(CASE WHEN cost_status='estimated' THEN 1 ELSE 0 END), 0) "
                "FROM credit_usage_events WHERE subject_id=? AND created_at>=?",
                (subject_id, start),
            ).fetchone()
            reserved = conn.execute(
                "SELECT COALESCE(SUM(reserved_micros), 0) FROM credit_reservations "
                "WHERE subject_id=? AND created_at>=? AND expires_at>?",
                (subject_id, start, now),
            ).fetchone()
            return int(usage[0] or 0), int(reserved[0] or 0), int(usage[2] or 0)
        daily_used, daily_reserved, daily_estimated_events = totals(day_start)
        monthly_used, monthly_reserved, monthly_estimated_events = totals(month_start)
    finally:
        conn.close()
    daily_limit_micros = daily_credits * 1000 if daily_credits is not None else None
    monthly_limit_micros = monthly_credits * 1000 if monthly_credits is not None else None
    def meter(used: int, reserved: int, limit: int | None) -> dict[str, Any]:
        consumed = used + reserved
        return {
            "used_credits": round(micros_to_credits(used), 3),
            "reserved_credits": round(micros_to_credits(reserved), 3),
            "limit_credits": limit,
            "remaining_credits": round(max(0, micros_to_credits(limit * 1000 - consumed)), 3) if limit is not None else None,
            "used_usd": round(used / 1_000_000, 6),
            "reserved_usd": round(reserved / 1_000_000, 6),
            "limit_usd": round((limit * 1000) / 1_000_000, 6) if limit is not None else None,
        }
    return {
        "credit_value_usd": float(CREDIT_USD),
        "daily": meter(daily_used, daily_reserved, daily_credits),
        "monthly": meter(monthly_used, monthly_reserved, monthly_credits),
        "estimated_events_daily": daily_estimated_events,
        "estimated_events_monthly": monthly_estimated_events,
        "daily_window_start": day_start,
        "monthly_window_start": month_start,
        "metering_policy": "provider-reported cost when available; otherwise versioned model-rate estimate",
    }


def state_payload(home: Path, subject_id: str) -> dict[str, Any]:
    state = get_state(home, subject_id)
    plan = PLANS[state.plan]
    now = int(time.time())
    month_start = usage_window_start(now)
    from ethos_cli.subscription_concurrency import active_concurrent_tasks

    return {
        **asdict(state),
        "features": plan["features"],
        "limits": plan["limits"],
        "usage": {
            "agent_requests_month": usage_for(home, subject_id, "agent_requests_month", month_start),
            "concurrent_tasks": active_concurrent_tasks(home, subject_id, now=now),
            "scheduled_jobs": scheduled_jobs_used(home, subject_id),
        },
        "credit_usage": credit_usage_summary(home, subject_id, now=now),
        "payment_configured": False,
        "payment_note": "Checkout is disabled. Standard, Custom, and Extended access is granted by an administrator; no payment is processed.",
    }
