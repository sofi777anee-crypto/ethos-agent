"""Short-lived credentials for browser WebSocket upgrades and project previews.
Browser WebSockets cannot set ``Authorization`` on the upgrade, and preview iframes cannot
send dashboard headers. The stores below keep those credentials short-lived and scoped:
WebSocket tickets are single-use; preview tickets are reusable only until their short TTL
expires and are bound to one user/project pair. All state is process-local.
"""
from __future__ import annotations

import secrets
import threading
import time
from typing import Any, Dict, Optional, Tuple

#: Long enough for a browser request to mint a ticket and open a connection.
TTL_SECONDS = 30
#: Preview pages need to load their HTML plus local assets, but should not expose a session token.
PREVIEW_TTL_SECONDS = 20 * 60

_lock = threading.Lock()
_tickets: Dict[str, Tuple[int, Dict[str, Any]]] = {}  # ticket -> (expires_at, info)
_preview_tickets: Dict[str, Tuple[int, Dict[str, Any]]] = {}
_internal_credential: Optional[str] = None

INTERNAL_USER_ID = "server-internal"
INTERNAL_PROVIDER = "server-internal"


class TicketInvalid(Exception):
    """Ticket missing, expired, or already consumed."""


def mint_ticket(*, user_id: str, provider: str) -> str:
    """Mint a one-shot ticket bound to the authenticated identity."""
    ticket = secrets.token_urlsafe(32)
    info = {"user_id": user_id, "provider": provider, "minted_at": int(time.time())}
    with _lock:
        _tickets[ticket] = (int(time.time()) + TTL_SECONDS, info)
        _gc_expired_locked()
    return ticket


def consume_ticket(ticket: str) -> Dict[str, Any]:
    """Validate and consume a WebSocket ticket."""
    now = int(time.time())
    with _lock:
        entry = _tickets.pop(ticket, None)
        if entry is None:
            truncated = (ticket[:8] + "…") if ticket else "<empty>"
            raise TicketInvalid(f"unknown ticket: {truncated}")
        expires_at, info = entry
        if expires_at < now:
            raise TicketInvalid("expired")
        return info


def mint_preview_ticket(*, user_id: str, provider: str, project_id: str) -> str:
    """Mint a short-lived, reusable ticket for one website project's browser assets."""
    ticket = secrets.token_urlsafe(32)
    info = {
        "user_id": user_id,
        "provider": provider,
        "project_id": project_id,
        "purpose": "website-preview",
        "minted_at": int(time.time()),
    }
    with _lock:
        _preview_tickets[ticket] = (int(time.time()) + PREVIEW_TTL_SECONDS, info)
        _gc_expired_locked()
    return ticket


def mint_agent_preview_ticket(*, user_id: str, provider: str, project_id: str) -> str:
    """Mint a short-lived, reusable ticket for one agent project's output files."""
    ticket = secrets.token_urlsafe(32)
    info = {
        "user_id": user_id,
        "provider": provider,
        "project_id": project_id,
        "purpose": "agent-preview",
        "minted_at": int(time.time()),
    }
    with _lock:
        _preview_tickets[ticket] = (int(time.time()) + PREVIEW_TTL_SECONDS, info)
        _gc_expired_locked()
    return ticket


def mint_agent_run_share_ticket(*, user_id: str, provider: str, project_id: str, run_id: str) -> str:
    """Mint a reusable, read-only ticket for one agent run result."""
    ticket = secrets.token_urlsafe(32)
    info = {"user_id": user_id, "provider": provider, "project_id": project_id, "run_id": run_id, "purpose": "agent-run-share", "minted_at": int(time.time())}
    with _lock:
        _preview_tickets[ticket] = (int(time.time()) + PREVIEW_TTL_SECONDS, info)
        _gc_expired_locked()
    return ticket


def _validate_preview_ticket(ticket: str, *, project_id: str, purpose: str) -> Dict[str, Any]:
    """Validate a preview ticket without consuming it, bound to project and purpose."""
    now = int(time.time())
    with _lock:
        entry = _preview_tickets.get(ticket)
        if entry is None:
            raise TicketInvalid("unknown preview ticket")
        expires_at, info = entry
        if expires_at < now:
            _preview_tickets.pop(ticket, None)
            raise TicketInvalid("expired preview ticket")
        if info.get("project_id") != project_id or info.get("purpose") != purpose:
            raise TicketInvalid("preview ticket scope mismatch")
        return dict(info)


def validate_preview_ticket(ticket: str, *, project_id: str) -> Dict[str, Any]:
    """Validate a website preview ticket without consuming it."""
    return _validate_preview_ticket(ticket, project_id=project_id, purpose="website-preview")


def validate_agent_preview_ticket(ticket: str, *, project_id: str) -> Dict[str, Any]:
    """Validate an agent preview ticket without consuming it."""
    return _validate_preview_ticket(ticket, project_id=project_id, purpose="agent-preview")


def validate_agent_run_share_ticket(ticket: str, *, project_id: str, run_id: str) -> Dict[str, Any]:
    """Validate a read-only run ticket against both project and run."""
    info = _validate_preview_ticket(ticket, project_id=project_id, purpose="agent-run-share")
    if info.get("run_id") != run_id:
        raise TicketInvalid("run share ticket scope mismatch")
    return info


def revoke_agent_run_share_ticket(ticket: str, *, project_id: str, run_id: str, user_id: str) -> None:
    """Revoke a run share ticket only when its owner and scope match."""
    with _lock:
        entry = _preview_tickets.get(ticket)
        if entry is None:
            raise TicketInvalid("unknown run share ticket")
        expires_at, info = entry
        if expires_at < int(time.time()):
            _preview_tickets.pop(ticket, None)
            raise TicketInvalid("expired run share ticket")
        if info.get("project_id") != project_id or info.get("run_id") != run_id or info.get("user_id") != user_id or info.get("purpose") != "agent-run-share":
            raise TicketInvalid("run share ticket scope mismatch")
        _preview_tickets.pop(ticket, None)


def _gc_expired_locked() -> None:
    now = int(time.time())
    for store in (_tickets, _preview_tickets):
        for ticket in [t for t, (exp, _) in store.items() if exp < now]:
            store.pop(ticket, None)


def internal_ws_credential() -> str:
    """Process-lifetime credential for server-spawned WS clients."""
    global _internal_credential
    with _lock:
        if _internal_credential is None:
            _internal_credential = secrets.token_urlsafe(32)
        return _internal_credential


def consume_internal_credential(value: str) -> Dict[str, Any]:
    """Validate the multi-use internal credential."""
    with _lock:
        expected = _internal_credential
    if not value or expected is None:
        raise TicketInvalid("no internal credential")
    if not secrets.compare_digest(value.encode(), expected.encode()):
        raise TicketInvalid("internal credential mismatch")
    return {"user_id": INTERNAL_USER_ID, "provider": INTERNAL_PROVIDER}


def _reset_for_tests() -> None:
    """Test-only: drop all ticket stores and the internal credential."""
    global _internal_credential
    with _lock:
        _tickets.clear()
        _preview_tickets.clear()
        _internal_credential = None
