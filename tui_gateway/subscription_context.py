"""Server-derived subscription context for individual gateway conversations."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ethos_cli.subscription_store import (
    CREDIT_METERED_PLANS,
    PLANS,
    credit_usage_summary,
    get_state,
    subscription_home_for_subject,
)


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
    """Format the current server-owned plan, limits, and credit balance for the model prompt."""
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
        concurrent_limit = limits.get("concurrent_tasks")
        daily_credits = limits.get("daily_credits")
        monthly_credits = limits.get("monthly_credits")
        credits = credit_usage_summary(home, subject_id)
    except Exception:
        return (
            "Verified subscription context is unavailable for this session. Do not infer the user's "
            "plan, limits, or entitlements from conversation history."
        )

    request_text = (
        f"up to {int(request_limit):,} per 30-day window" if request_limit is not None
        else "no fixed request-count cap; platform-managed model calls are limited by cost credits"
    )
    scheduled_text = f"{int(scheduled_limit):,}" if scheduled_limit is not None else "not specified"
    concurrent_text = f"{int(concurrent_limit):,}" if concurrent_limit is not None else "not specified"
    if daily_credits is not None and monthly_credits is not None:
        credit_text = (
            f"{int(daily_credits):,} daily credits and {int(monthly_credits):,} monthly credits; "
            "1 credit = $0.001 of platform-managed provider cost, and the daily allowance counts within the monthly allowance"
        )
    elif daily_credits is not None:
        credit_text = (
            f"{int(daily_credits):,} daily credits with no separate monthly credit cap; "
            "1 credit = $0.001 of platform-managed provider cost"
        )
    elif monthly_credits is not None:
        credit_text = (
            f"{int(monthly_credits):,} monthly credits with no separate daily cap; "
            "1 credit = $0.001 of platform-managed provider cost"
        )
    else:
        credit_text = "not enabled for this plan"
    if state.plan in CREDIT_METERED_PLANS:
        def fmt_credits(value: Any) -> str:
            return f"{float(value):,.3f}".rstrip("0").rstrip(".")

        daily = credits["daily"]
        monthly = credits["monthly"]
        balance_lines = []
        if daily["limit_credits"] is not None:
            balance_lines.append(
                f"- Daily: {fmt_credits(daily['remaining_credits'])} remaining of {fmt_credits(daily['limit_credits'])}; "
                f"{fmt_credits(daily['used_credits'])} used and {fmt_credits(daily['reserved_credits'])} reserved."
            )
        if monthly["limit_credits"] is not None:
            balance_lines.append(
                f"- 30-day cycle: {fmt_credits(monthly['remaining_credits'])} remaining of {fmt_credits(monthly['limit_credits'])}; "
                f"{fmt_credits(monthly['used_credits'])} used and {fmt_credits(monthly['reserved_credits'])} reserved."
            )
        else:
            balance_lines.append("- 30-day cycle: no separate credit cap.")
        balance_text = (
            "Current recorded credit snapshot at the start of this turn:\n"
            + "\n".join(balance_lines) + "\n"
            "These figures are refreshed from the server ledger before each turn. They exclude any cost "
            "not yet recorded for the in-flight turn, so describe them as the latest recorded balance if asked."
        )
    else:
        balance_text = "This plan uses a request-count limit rather than a credit balance."
    feature_text = ", ".join(str(feature) for feature in plan.get("features", [])) or "none listed"
    return (
        "Verified Ethos subscription context from the server for this conversation:\n"
        f"- Current plan: {plan['name']} ({state.plan}).\n"
        f"- Status: {state.status}.\n"
        f"- Agent usage: {request_text}.\n"
        f"- Cost credits: {credit_text}.\n"
        f"- Current credit balance: {balance_text}\n"
        f"- Scheduled jobs: up to {scheduled_text}; active-job quota is enforced by the server.\n"
        f"- Concurrent tasks: up to {concurrent_text}.\n"
        f"- Listed features: {feature_text}.\n"
        "For cost-metered plans, interactive model calls and delegated subagents use actual provider-reported cost where available; otherwise the server uses a versioned model-rate estimate. "
        "Scheduled job slots are quota-enforced, but scheduled cron run inference costs are not included in this credit meter. "
        "User-owned API keys and provider subscriptions are not deducted from Ethos credits.\n"
        "Use this only to answer questions about the user's current plan. Do not claim that a payment, "
        "purchase, or plan change occurred, and do not promise access beyond these details. The server "
        "is authoritative; only state that a limit or feature is enforced when the active server implementation confirms it."
    )


def apply_subscription_context(agent: Any, subject_id: str, *, process_home: Path | None = None) -> None:
    """Refresh the per-turn prompt context without caching it in conversation history."""
    if process_home is None:
        from ethos_constants import get_process_ethos_home

        process_home = get_process_ethos_home()
    subject_home = subscription_home_for_subject(process_home, subject_id)
    state = get_state(subject_home, subject_id)
    agent._ethos_subscription_subject_id = subject_id
    agent._ethos_subscription_home = str(subject_home)
    agent._ethos_subscription_plan = state.plan
    agent._ethos_subscription_credit_metering = state.plan in CREDIT_METERED_PLANS
    if not hasattr(agent, "_ethos_subscription_base_prompt"):
        agent._ethos_subscription_base_prompt = getattr(agent, "ephemeral_system_prompt", None)
    base = agent._ethos_subscription_base_prompt
    context = subscription_context_for_subject(subject_id, process_home=process_home)
    agent.ephemeral_system_prompt = "\n\n".join(
        part.strip() for part in (base, context) if isinstance(part, str) and part.strip()
    )
