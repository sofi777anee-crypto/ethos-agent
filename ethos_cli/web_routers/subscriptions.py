"""Provider-neutral Free/Pro subscription routes.

Payment is deliberately not claimed here: ``activate`` only creates an explicitly
labelled administrative/test grant while no payment provider is configured.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ethos_constants import get_process_ethos_home
from ethos_cli.subscription_store import PLANS, get_state, set_plan, state_payload

router = APIRouter()


class PlanUpdate(BaseModel):
    plan: str


def _subject(request: Request) -> tuple[str, str]:
    session = getattr(request.state, "session", None)
    if session is not None:
        return str(session.user_id), "user"
    return "local", "install"


def _safe_subject_home(subject_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", subject_id or "")[:80]
    if not safe or safe != subject_id:
        raise HTTPException(status_code=400, detail="invalid authenticated subject")
    return get_process_ethos_home() / "users" / safe


@router.get("/api/subscription/plans")
def subscription_plans() -> dict:
    return {
        "plans": [
            {"id": plan_id, **definition, "payment_required": plan_id == "pro"}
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
    return payload


@router.post("/api/subscription/activate")
def activate_subscription(body: PlanUpdate, request: Request) -> dict:
    subject_id, subject_type = _subject(request)
    if body.plan not in PLANS:
        raise HTTPException(status_code=400, detail="unknown plan")
    # Never present this local switch as a purchase. Deployments can disable it
    # entirely; local loopback remains useful for testing the UI.
    enabled = subject_type == "install" or os.getenv("ETHOS_ALLOW_ADMIN_PLAN_ACTIVATION", "0") == "1"
    if not enabled:
        raise HTTPException(status_code=403, detail="administrative plan activation is disabled")
    source = "admin_granted" if body.plan == "pro" else "user_downgrade"
    updated = set_plan(_safe_subject_home(subject_id), subject_id, body.plan, source=source)
    payload = state_payload(_safe_subject_home(subject_id), subject_id)
    payload["subject_type"] = subject_type
    payload["notice"] = "This is an administrative/test grant, not a payment or purchase."
    return payload
