"""External provider boundary for the Ethos Portal integration.

The rest of Ethos uses the neutral adapter constants below.  The values are
intentionally kept in one small module because they are wire-level identifiers
owned by an external service: changing them casually would invalidate existing
sessions, model selections, and OAuth callbacks.
"""

from __future__ import annotations

# Wire-level values.  Do not rename or change without a migration plan.
EXTERNAL_PROVIDER_ID = "nous"
EXTERNAL_PROVIDER_ALIASES = ("nous", "nous-portal", "nousresearch")
PORTAL_BASE_URL = "https://portal.nousresearch.com"
INFERENCE_BASE_URL = "https://inference-api.nousresearch.com/v1"
CLIENT_ID = "ethos-cli"
INFERENCE_SCOPE = "inference:invoke"
BILLING_SCOPE = "billing:manage"
DEVICE_CODE_SOURCE = "device_code"
AUTH_PATH_INVOKE_JWT = "invoke_jwt"

# Public/internal Ethos labels used by the application UI and diagnostics.
DISPLAY_NAME = "Ethos Portal"


def is_external_provider(value: str | None) -> bool:
    """Return whether *value* is an accepted external provider identifier."""
    return str(value or "").strip().lower() in EXTERNAL_PROVIDER_ALIASES
