"""Server-derived subscription context for individual gateway conversations."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ethos_cli.subscription_store import PLANS, get_state, subscription_home_for_subject


def subscription_subject_id_for_transport(transport: Any) -> str:
    """Resolve the account from server-minted WebSocket identity, never RPC parameters."""
    identity = getattr(transport, "auth_identity", None) if transport is not None else None
    candidate = str(identity.get("user_id") or "").strip() if isinstance(identity, dict) else ""
    if not candidate or candidate == "server-internal":
        return "local"
    try:
        subscription_home_for_subject(Path("."), candidate)
    except ValueError:
        return "local"
    return candidate


def subscription_subject_id_for_session(session: dict) -> str:
    """Use the subject pinned when the server created this runtime session."""
    candidate = str(session.get("subscription_subject_id") or "").strip()
    if candidate:
        try:
            subscription_home_for_subject(Path("."), candidate)
        except ValueError:
            return "local"
        return candidate
    return subscription_subject_id_for_transport(session.get("transport"))


def subscription_context_for_subject(subject_id: str, *, process_home: Path | None = None) -> str:
    """Format only the current plan and server-enforced limits for the model prompt."""
    if process_home is None:
        from ethos_constants import get_process_ethos_home

        process_home = get_process_ethos_home()
    try:
        home = subscription_home_for_subject(process_home, subject_id)
        state = get_state(home, subject_id)
        plan = PLANS.get(state.plan)
        if plan is None:
            raise ValueError("unknown subscription plan")
        limits = plan.get("limits") or {}
        request_limit = limits.get("agent_requests_month")
        scheduled_limit = limits.get("scheduled_jobs")
    except Exception:
        return (
            "Verified subscription context is unavailable for this session. Do not infer the user's "
            "plan, limits, or entitlements from conversation history."
        )

    request_text = f"{int(request_limit):,}" if request_limit is not None else "not specified"
    scheduled_text = f"{int(scheduled_limit):,}" if scheduled_limit is not None else "not specified"
    return (
        "Verified Ethos subscription context from the server for this conversation:\n"
        f"- Current plan: {plan['name']} ({state.plan}).\n"
        f"- Status: {state.status}.\n"
        f"- Agent requests: up to {request_text} per 30-day usage window.\n"
        f"- Scheduled jobs: up to {scheduled_text}.\n"
        "Use this only to answer questions about the user's current plan. Do not claim that a payment, "
        "purchase, or plan change occurred, and do not promise access beyond these details. The server "
        "remains authoritative and enforces all entitlements and usage limits."
    )


def apply_subscription_context(agent: Any, subject_id: str, *, process_home: Path | None = None) -> None:
    """Refresh the per-turn prompt context without caching it in conversation history."""
    if not hasattr(agent, "_ethos_subscription_base_prompt"):
        agent._ethos_subscription_base_prompt = getattr(agent, "ephemeral_system_prompt", None)
    base = agent._ethos_subscription_base_prompt
    context = subscription_context_for_subject(subject_id, process_home=process_home)
    agent.ephemeral_system_prompt = "\n\n".join(
        part.strip() for part in (base, context) if isinstance(part, str) and part.strip()
    )
