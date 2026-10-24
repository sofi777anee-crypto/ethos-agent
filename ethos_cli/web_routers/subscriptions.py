"""Provider-neutral Free/Pro subscription routes.

Payment is deliberately not claimed here: ``activate`` only creates an explicitly
labelled administrative/test grant while no payment provider is configured. Cross-user
grants are restricted to the process-configured Basic Auth operator account.
"""
from __future__ import annotations

import ipaddress
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from ethos_constants import get_process_ethos_home
from ethos_cli.dashboard_auth import get_provider
from ethos_cli.dashboard_auth.audit import AuditEvent, audit_log
from ethos_cli.subscription_store import PLANS, set_plan, state_payload, subscription_home_for_subject

router = APIRouter()


class PlanUpdate(BaseModel):
    plan: str


class AdminGrantRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=254)
    plan: str = "pro"
    duration_days: int = Field(default=30, ge=1, le=3650)


def _subject(request: Request) -> tuple[str, str]:
    session = getattr(request.state, "session", None)
    if session is not None:
        return str(session.user_id), "user"
    return "local", "install"


def _safe_subject_home(subject_id: str) -> Path:
    try:
        return subscription_home_for_subject(get_process_ethos_home(), subject_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid authenticated subject") from exc


def _is_loopback_install(request: Request) -> bool:
    host = str(getattr(request.app.state, "bound_host", "") or "").strip().lower()
    if host == "localhost":
        return True
    host = host[1:-1] if host.startswith("[") and host.endswith("]") else host
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _basic_provider():
    """Return only the process-global Basic Auth provider, never a user-scoped override."""
    provider = get_provider("basic", scope=None)
    if (provider is None or not callable(getattr(provider, "is_bootstrap_user", None))
            or not callable(getattr(provider, "lookup_account", None))):
        return None
    return provider


def _is_subscription_admin(request: Request) -> bool:
    session = getattr(request.state, "session", None)
    if session is None or str(getattr(session, "provider", "")) != "basic":
        return False
    provider = _basic_provider()
    return bool(provider and provider.is_bootstrap_user(str(session.user_id)))


def _require_subscription_admin(request: Request):
    session = getattr(request.state, "session", None)
    if session is None:
        raise HTTPException(status_code=401, detail="authenticated operator session required")
    if not _is_subscription_admin(request):
        raise HTTPException(status_code=403, detail="subscription management is restricted to the configured operator")
    return session


def _lookup_account(identifier: str) -> dict:
    provider = _basic_provider()
    if provider is None:
        raise HTTPException(status_code=503, detail="Basic Auth account directory is unavailable")
    account = provider.lookup_account(identifier)
    if account is None:
        raise HTTPException(status_code=404, detail="no registered account matches that username or email")
    return account


def _account_payload(account: dict) -> dict:
    user_id = str(account["username"])
    home = _safe_subject_home(user_id)
    subscription = state_payload(home, user_id)
    return {
        "user_id": user_id,
        "username": user_id,
        "email": str(account.get("email") or ""),
        "display_name": str(account.get("display_name") or user_id),
        "subscription": {
            "plan": subscription["plan"],
            "status": subscription["status"],
            "current_period_end": subscription["current_period_end"],
        },
    }


@router.get("/api/subscription/plans")
def subscription_plans() -> dict:
    return {
        "plans": [
            {"id": plan_id, **definition, "payment_required": plan_id != "free"}
            for plan_id, definition in PLANS.items()
        ],
        "payment_provider": None,
        "payment_available": False,
    }


@router.get("/api/subscription/state")
def subscription_state(request: Request) -> dict:
    subject_id, subject_type = _subject(request)
    payload = state_payload(_safe_subject_home(subject_id), subject_id)
    payload["subject_type"] = subject_type
    payload["can_manage_subscriptions"] = _is_subscription_admin(request)
    return payload


@router.post("/api/subscription/activate")
def activate_subscription(body: PlanUpdate, request: Request) -> dict:
    subject_id, subject_type = _subject(request)
    if body.plan not in PLANS:
        raise HTTPException(status_code=400, detail="unknown plan")
    # Never present this local switch as a purchase. Unauthenticated loopback
    # activation is restricted to the install-level subject; authenticated user
    # activation requires both the explicit test flag and configured operator identity.
    enabled = (subject_type == "install" and _is_loopback_install(request)) or (
        _is_subscription_admin(request)
        and os.getenv("ETHOS_ALLOW_ADMIN_PLAN_ACTIVATION", "0") == "1"
    )
    if not enabled:
        raise HTTPException(status_code=403, detail="administrative plan activation is disabled")
    source = "user_downgrade" if body.plan == "free" else "admin_granted"
    set_plan(_safe_subject_home(subject_id), subject_id, body.plan, source=source)
    payload = state_payload(_safe_subject_home(subject_id), subject_id)
    payload["subject_type"] = subject_type
    payload["can_manage_subscriptions"] = _is_subscription_admin(request)
    payload["notice"] = "This is an administrative/test grant, not a payment or purchase."
    return payload


@router.get("/api/subscription/admin/users/lookup")
def lookup_subscription_account(
    request: Request,
    identifier: str = Query(min_length=1, max_length=254),
) -> dict:
    _require_subscription_admin(request)
    identifier = identifier.strip()
    if not identifier:
        raise HTTPException(status_code=400, detail="username or email is required")
    return _account_payload(_lookup_account(identifier))


@router.post("/api/subscription/admin/grants")
def grant_subscription(body: AdminGrantRequest, request: Request) -> dict:
    session = _require_subscription_admin(request)
    identifier = body.identifier.strip()
    if not identifier:
        raise HTTPException(status_code=400, detail="username or email is required")
    if body.plan not in PLANS or body.plan == "free":
        raise HTTPException(status_code=400, detail="grant plan must be Pro, Standard, Custom, or Extended")
    account = _lookup_account(identifier)
    target_id = str(account["username"])
    home = _safe_subject_home(target_id)
    updated = set_plan(
        home, target_id, body.plan, source="admin_granted", duration_days=body.duration_days,
        extend_existing=True)
    audit_log(
        AuditEvent.SUBSCRIPTION_ADMIN_GRANT,
        actor_provider=str(session.provider),
        actor_user_id=str(session.user_id),
        target_user_id=target_id,
        plan=body.plan,
        duration_days=body.duration_days,
        current_period_end=updated.current_period_end,
    )
    payload = _account_payload(account)
    plan_name = "Pro" if body.plan == "pro" else PLANS[body.plan]["name"]
    payload["notice"] = f"{plan_name} access was granted by the configured operator; this is not a payment."
    return payload
