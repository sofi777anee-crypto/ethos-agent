"""Cost-based Ethos subscription metering for gateway agent calls.

Platform-managed credentials are charged against the plan's internal credit
allowance. User-owned API keys and user OAuth subscriptions are exempt because
the provider bills the user directly. Unknown credential sources fail closed on
cost-metered plans rather than silently creating unmetered platform usage.
"""
from __future__ import annotations

import uuid
import logging
from decimal import Decimal
from pathlib import Path
from typing import Any

from agent.usage_pricing import CanonicalUsage, CostResult, estimate_usage_cost
from ethos_cli.subscription_store import (
    CREDIT_METERED_PLANS,
    CreditQuotaExceeded,
    release_credit_reservation,
    reserve_credit_usage,
    settle_credit_usage,
    usd_to_micros,
)

# Resolver sources that mean the account owns/bills the credential, not Ethos.
_USER_BILLED_SOURCES = frozenset({
    "explicit", "pool", "user-config", "plugin-profile", "oauth", "vertex-oauth",
    "azure-explicit", "local-offline",
})
# Shared server credentials are the provider spend covered by the internal plan.
_PLATFORM_BILLED_SOURCES = frozenset({"platform", "platform-managed", "shared"})
_ENV_CONFIG_SOURCES = frozenset({"env", "env/config", "config"})
DEFAULT_OUTPUT_RESERVE_TOKENS = 4096
logger = logging.getLogger(__name__)


def _context(agent: Any) -> tuple[str, Path, str, str]:
    subject = str(getattr(agent, "_ethos_subscription_subject_id", "") or "")
    home = Path(str(getattr(agent, "_ethos_subscription_home", "") or "."))
    plan = str(getattr(agent, "_ethos_subscription_plan", "") or "")
    credential_source = _credential_source(agent)
    return subject, home, plan, credential_source


def _credential_source(agent: Any) -> str:
    """Use the runtime's non-secret source label, or resolve the dispatched pool entry if unknown."""
    source = str(getattr(agent, "_credential_source", "") or "").strip().lower()
    if source and source != "unknown":
        return source

    pool = getattr(agent, "_credential_pool", None)
    if pool is not None:
        entry_id = getattr(agent, "_credential_pool_entry_id", None)
        if not entry_id:
            try:
                entry_id = pool.entry_id_for_api_key(getattr(agent, "api_key", None))
            except Exception:
                entry_id = None
        if entry_id:
            try:
                entry = next((item for item in pool.entries() if getattr(item, "id", None) == entry_id), None)
                source = str(getattr(entry, "source", "") or "").strip().lower()
                if source:
                    return source
            except Exception:
                pass
    return source or "unknown"


def _is_active(agent: Any) -> bool:
    subject, home, plan, _source = _context(agent)
    return bool(subject and home and plan in CREDIT_METERED_PLANS)


def _credential_billing_class(source: str) -> str | None:
    """Resolve ambiguous environment/config keys by install ownership.

    Self-managed Ethos reads these credentials from the user's own environment
    or profile config, so the provider bills that user directly. In managed
    deployments the same sources are server-provided shared credentials and
    must be metered. Unknown managed-state errors remain fail-closed.
    """
    source = str(source or "").strip().lower()
    process_managed: bool | None = None
    try:
        from ethos_cli.config import is_managed, load_config_readonly
        from ethos_constants import (
            get_process_ethos_home,
            reset_ethos_home_override,
            set_ethos_home_override,
        )

        # A dashboard turn runs inside the authenticated user's ETHOS_HOME. Billing
        # provenance is installation policy, so never read it from that user's config.
        home_token = set_ethos_home_override(get_process_ethos_home())
        try:
            config = load_config_readonly()
            billing = config.get("billing", {}) if isinstance(config, dict) else {}
            configured_sources = billing.get("platform_credential_sources", []) if isinstance(billing, dict) else []
            if isinstance(configured_sources, str):
                configured_sources = [configured_sources]
            platform_overrides = {
                str(item).strip().lower()
                for item in configured_sources
                if str(item).strip()
            }
            process_managed = bool(is_managed())
        finally:
            reset_ethos_home_override(home_token)
    except Exception:
        platform_overrides = set()
        process_managed = None
    if source in platform_overrides:
        return "platform"
    # Credential-pool entries retain the environment variable name (e.g.
    # ``env:OPENAI_API_KEY``). Normalize only after explicit platform overrides
    # so a hosted deployment can meter selected shared credentials precisely.
    if source.startswith("env:"):
        source = "env"
    elif source.startswith("config:"):
        source = "config"
    elif source.startswith("pool:"):
        source = "pool"
    if source in _USER_BILLED_SOURCES:
        return "user"
    if source in _PLATFORM_BILLED_SOURCES:
        return "platform"
    if source not in _ENV_CONFIG_SOURCES:
        return None
    if process_managed is None:
        return None
    return "platform" if process_managed else "user"


def _cost_result(agent: Any, input_tokens: int, output_tokens: int) -> CostResult:
    return estimate_usage_cost(
        getattr(agent, "model", "") or "",
        CanonicalUsage(input_tokens=max(0, int(input_tokens)), output_tokens=max(0, int(output_tokens))),
        provider=getattr(agent, "provider", None),
        base_url=getattr(agent, "base_url", None),
        api_key=getattr(agent, "api_key", None),
    )


def reserve_before_model_call(agent: Any, request_pressure_tokens: Any) -> str | None:
    """Reserve a cost estimate before each model call; return a block message or None.

    The reservation uses the request's rough prompt-token count plus the explicit
    output cap (or a conservative 4,096-token default). Actual response usage later
    replaces this estimate. One in-flight response can still exceed the reservation
    when a provider reports more tokens than the request estimate.
    """
    if not _is_active(agent):
        return None
    subject, home, _plan, source = _context(agent)
    if getattr(agent, "_ethos_credit_metering_error", None):
        return (
            "Ethos could not persist the previous model call's credit usage. Further calls are paused "
            "to prevent unmetered platform usage; an administrator must resolve the billing ledger error."
        )
    if getattr(agent, "_ethos_credit_reservation_id", None):
        return (
            "A prior model call still has an unresolved credit reservation. Further calls are paused "
            "until that provider request can be reconciled."
        )
    billing_class = _credential_billing_class(source)
    if billing_class == "user":
        agent._ethos_credit_reservation_id = None
        agent._ethos_credit_reservation_micros = 0
        agent._ethos_credit_exempt_reason = "provider bills user credential directly"
        return None
    if billing_class != "platform":
        return (
            "This plan uses cost-based credits, but Ethos cannot verify who pays for the configured model credential. "
            "This provider route is blocked until its credential source is classified as user-owned or platform-managed."
        )

    try:
        prompt_tokens = max(0, int(request_pressure_tokens or 0))
    except (TypeError, ValueError):
        prompt_tokens = 0
    output_tokens = getattr(agent, "max_tokens", None)
    try:
        output_tokens = int(output_tokens) if output_tokens is not None else DEFAULT_OUTPUT_RESERVE_TOKENS
    except (TypeError, ValueError):
        output_tokens = DEFAULT_OUTPUT_RESERVE_TOKENS
    output_tokens = max(1, output_tokens)
    estimate = _cost_result(agent, prompt_tokens, output_tokens)
    if estimate.amount_usd is None or estimate.status == "unknown":
        return (
            "This plan's cost-based credit meter cannot price the selected model reliably, so the call was stopped. "
            "Use a supported provider/model or configure a verified model rate before continuing."
        )

    reservation_id = f"credit:{getattr(agent, 'session_id', '')}:{uuid.uuid4().hex}"
    try:
        reserved = reserve_credit_usage(home, subject, reservation_id, usd_to_micros(estimate.amount_usd))
    except CreditQuotaExceeded as exc:
        balance = max(0, exc.limit_micros - exc.used_micros - exc.reserved_micros)
        remaining_credits = balance / 1000
        window_name = "daily" if exc.window == "daily" else "monthly"
        return (
            f"The {window_name} provider-cost credit allowance is exhausted or too small for this model call. "
            f"Estimated remaining: {remaining_credits:.3f} credits. No payment was processed."
        )
    except Exception:
        logger.exception("Could not reserve subscription credits before model call")
        return "Ethos could not reserve this plan's usage credits safely; the model call was stopped. Contact an administrator if this persists."

    if reserved is not None:
        agent._ethos_credit_reservation_id = reservation_id
        agent._ethos_credit_reservation_micros = int(reserved["reserved_micros"])
        agent._ethos_credit_reservation_source = estimate.source
        agent._ethos_credit_reservation_version = estimate.pricing_version
        agent._ethos_credit_exempt_reason = None
    return None


def _provider_cost(agent: Any, response: Any) -> tuple[Decimal | None, CostResult | None]:
    usage = getattr(response, "usage", None)
    if isinstance(response, dict):
        usage = response.get("usage")
    if not usage:
        return None, None
    from agent.usage_pricing import normalize_usage

    canonical = normalize_usage(
        usage,
        provider=getattr(agent, "provider", None),
        api_mode=getattr(agent, "api_mode", None),
    )
    result = estimate_usage_cost(
        getattr(agent, "model", "") or "",
        canonical,
        provider=getattr(agent, "provider", None),
        base_url=getattr(agent, "base_url", None),
        api_key=getattr(agent, "api_key", None),
    )
    return result.amount_usd, result


def record_response_cost(
    agent: Any,
    response: Any,
    *,
    event_id: str | None = None,
    turn_id: str | None = None,
) -> bool:
    """Settle one metered response exactly once; actual provider cost wins over estimates."""
    if not _is_active(agent):
        return False
    subject, home, _plan, source = _context(agent)
    reservation_id = getattr(agent, "_ethos_credit_reservation_id", None)
    billing_class = _credential_billing_class(source)
    if billing_class == "user":
        if reservation_id:
            release_credit_reservation(home, subject, reservation_id)
        agent._ethos_credit_reservation_id = None
        return False
    if billing_class != "platform":
        return False

    amount_usd, cost = _provider_cost(agent, response)
    reserved_micros = int(getattr(agent, "_ethos_credit_reservation_micros", 0) or 0)
    if amount_usd is None or cost is None or cost.status == "unknown":
        if not reserved_micros:
            return False
        # The provider omitted usable usage. Settle the preflight's versioned estimate
        # instead of inventing an arbitrary per-request charge.
        amount_micros = reserved_micros
        cost_status = "estimated"
        cost_source = "preflight_estimate_fallback"
        pricing_version = getattr(agent, "_ethos_credit_reservation_version", None)
    else:
        amount_micros = usd_to_micros(amount_usd)
        cost_status = cost.status
        cost_source = cost.source
        pricing_version = cost.pricing_version

    response_event_id = reservation_id or event_id or f"credit:{getattr(agent, 'session_id', '')}:{uuid.uuid4().hex}"
    inserted = settle_credit_usage(
        home,
        subject,
        response_event_id,
        amount_micros,
        session_id=str(getattr(agent, "session_id", "") or "") or None,
        turn_id=turn_id,
        provider=str(getattr(agent, "provider", "") or "") or None,
        model=str(getattr(agent, "model", "") or "") or None,
        cost_status=cost_status,
        cost_source=cost_source,
        pricing_version=pricing_version,
    )
    agent._ethos_credit_reservation_id = None
    agent._ethos_credit_reservation_micros = 0
    return inserted


def release_pending_reservation(agent: Any) -> None:
    """Release an outstanding estimate when a turn ends without a provider response."""
    if not _is_active(agent):
        return
    subject, home, _plan, source = _context(agent)
    reservation_id = getattr(agent, "_ethos_credit_reservation_id", None)
    if reservation_id and _credential_billing_class(source) == "platform":
        try:
            release_credit_reservation(home, subject, reservation_id)
        finally:
            agent._ethos_credit_reservation_id = None
            agent._ethos_credit_reservation_micros = 0
