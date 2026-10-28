"""JSON-RPC handlers for session-bound mobile action results."""
from __future__ import annotations

from .method_ctx import HandlerRegistry, bind_module

_registry = HandlerRegistry()
method = _registry.method


@method("mobile.capabilities.update")
def _(rid, params: dict) -> dict:
    session, err = _sess(params, rid)
    if err:
        return err
    if session.get("source") != "mobile":
        return _err(rid, 4032, "Mobile capabilities are accepted only from a mobile chat session.")
    enabled = params.get("accessibility_enabled")
    if not isinstance(enabled, bool):
        return _err(rid, 4006, "accessibility_enabled must be a boolean")
    session["mobile_accessibility_enabled"] = enabled
    return _ok(rid, {"updated": True, "accessibility_enabled": enabled})


@method("mobile.action.respond")
def _(rid, params: dict) -> dict:
    session, err = _sess(params, rid)
    if err:
        return err
    if session.get("source") != "mobile":
        return _err(rid, 4032, "Mobile action responses are accepted only from a mobile chat session.")
    action_id = params.get("action_id")
    result = params.get("result")
    if not isinstance(action_id, str) or not action_id:
        return _err(rid, 4006, "action_id required")
    from tui_gateway.mobile_actions import resolve_mobile_plan
    if not resolve_mobile_plan(str(session.get("session_key") or ""), action_id, result):
        return _err(rid, 4009, "No matching pending mobile action for this session.")
    return _ok(rid, {"accepted": True, "action_id": action_id})


def register(server) -> None:
    """Publish handlers onto the gateway server namespace."""
    bind_module(globals(), server, skip=("_",))
