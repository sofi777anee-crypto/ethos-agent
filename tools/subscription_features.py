"""Server-authoritative subscription feature checks for model-facing tool handlers."""
from __future__ import annotations

from pathlib import Path
from typing import Any


def subscription_feature_enabled(
    feature: str,
    *,
    subject_id: Any = None,
    subscription_home: Any = None,
    subscription_plan: Any = None,
) -> bool:
    """Return whether the account's current stored plan grants ``feature``.

    ``subject_id`` and ``subscription_home`` must come from the server-pinned agent
    context. The caller-supplied/model-facing arguments are never used. The current
    plan is re-read from the canonical per-subject store so stale prompt context does
    not grant access; ``subscription_plan`` is accepted for dispatch-contract clarity
    but is not authoritative here.
    """
    del subscription_plan
    subject = str(subject_id or "").strip()
    if not subject or not subscription_home:
        return False
    try:
        from ethos_cli.subscription_store import (
            PLANS,
            get_state,
            subscription_home_for_subject,
        )

        home = Path(str(subscription_home)).resolve()
        process_home = home.parent.parent
        canonical_home = subscription_home_for_subject(process_home, subject).resolve()
        if home != canonical_home:
            return False
        plan_id = get_state(home, subject).plan
        plan = PLANS.get(plan_id)
        features = plan.get("features", ()) if isinstance(plan, dict) else ()
        return feature in features
    except Exception:
        # Entitlement storage/identity errors must not silently grant paid features.
        return False
