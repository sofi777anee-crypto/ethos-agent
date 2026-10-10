"""Durable local queue primitives for the APK dispatcher.

The queue is intentionally small and dependency-free for the first production
milestone. A later dispatcher may move the same contract to Postgres/Redis
without changing the web router contract.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

from hermes_cli.config import get_hermes_home


_LEASE_SECONDS = 15 * 60


def _db_path() -> Path:
    root = get_hermes_home()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = (root / "apk-jobs.sqlite3").resolve()
    if path.parent != root.resolve():
        raise RuntimeError("Invalid APK queue path")
    return path


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(_db_path(), timeout=10, isolation_level="IMMEDIATE")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout=10000")
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS apk_jobs (
            job_id TEXT PRIMARY KEY,
            idempotency_key TEXT NOT NULL UNIQUE,
            project_id TEXT NOT NULL,
            owner_id TEXT NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('generate', 'debug', 'release')),
            payload TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('queued', 'running', 'succeeded', 'failed', 'expired')),
            attempts INTEGER NOT NULL DEFAULT 0,
            lease_until REAL,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            last_error TEXT
        )
        """
    )
    connection.execute("CREATE INDEX IF NOT EXISTS idx_apk_jobs_claim ON apk_jobs(status, lease_until, created_at)")
    return connection


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    value = dict(row)
    value["payload"] = json.loads(value["payload"])
    return value


def enqueue(*, project_id: str, owner_id: str, kind: str, payload: dict[str, Any], force: bool = False) -> dict[str, Any]:
    if kind not in {"generate", "debug", "release"}:
        raise ValueError("Unsupported APK job kind")
    now = time.time()
    idempotency_key = f"{owner_id}:{project_id}:{kind}:{uuid.uuid4().hex if force else 'latest'}"
    job_id = uuid.uuid4().hex
    connection = _connect()
    try:
        connection.execute(
            """
            INSERT INTO apk_jobs(job_id, idempotency_key, project_id, owner_id, kind, payload, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 'queued', ?, ?)
            ON CONFLICT(idempotency_key) DO UPDATE SET updated_at=excluded.updated_at
            """,
            (job_id, idempotency_key, project_id, owner_id, kind, json.dumps(payload, ensure_ascii=False), now, now),
        )
        row = connection.execute("SELECT * FROM apk_jobs WHERE idempotency_key = ?", (idempotency_key,)).fetchone()
        connection.commit()
        result = _row(row)
        if result is None:
            raise RuntimeError("APK job was not persisted")
        return result
    finally:
        connection.close()


def claim(job_id: str, *, lease_seconds: int = _LEASE_SECONDS) -> dict[str, Any] | None:
    now = time.time()
    connection = _connect()
    try:
        connection.execute(
            """
            UPDATE apk_jobs
            SET status='expired', lease_until=NULL, updated_at=?
            WHERE status='running' AND lease_until IS NOT NULL AND lease_until < ?
            """,
            (now, now),
        )
        connection.execute(
            """
            UPDATE apk_jobs
            SET status='running', attempts=attempts+1, lease_until=?, updated_at=?
            WHERE job_id=? AND (status='queued' OR (status='running' AND lease_until < ?))
            """,
            (now + lease_seconds, now, job_id, now),
        )
        row = connection.execute("SELECT * FROM apk_jobs WHERE job_id = ?", (job_id,)).fetchone()
        connection.commit()
        return _row(row)
    finally:
        connection.close()


def finish(job_id: str, *, success: bool, error: str | None = None) -> dict[str, Any] | None:
    now = time.time()
    connection = _connect()
    try:
        connection.execute(
            "UPDATE apk_jobs SET status=?, lease_until=NULL, updated_at=?, last_error=? WHERE job_id=?",
            ("succeeded" if success else "failed", now, error[:1000] if error else None, job_id),
        )
        row = connection.execute("SELECT * FROM apk_jobs WHERE job_id = ?", (job_id,)).fetchone()
        connection.commit()
        return _row(row)
    finally:
        connection.close()


def get(job_id: str) -> dict[str, Any] | None:
    connection = _connect()
    try:
        return _row(connection.execute("SELECT * FROM apk_jobs WHERE job_id = ?", (job_id,)).fetchone())
    finally:
        connection.close()


def recoverable(limit: int = 50) -> list[dict[str, Any]]:
    now = time.time()
    connection = _connect()
    try:
        rows = connection.execute(
            "SELECT * FROM apk_jobs WHERE status='queued' OR (status='running' AND lease_until < ?) ORDER BY created_at LIMIT ?",
            (now, limit),
        ).fetchall()
        return [_row(row) for row in rows if row is not None]
    finally:
        connection.close()
