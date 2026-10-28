"""Session-bound request/response bridge for Android device actions.

The bridge never executes Android actions itself. It forwards a validated plan to
an authenticated mobile chat transport and waits for that same session to return
its result. A disconnected client, mismatched session, timeout, or malformed
response fails closed.
"""
from __future__ import annotations

import json
import ipaddress
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

MAX_STEPS = 8
MAX_RESULT_BYTES = 16_384
DEFAULT_TIMEOUT_SECONDS = 150


class MobileActionError(RuntimeError):
    """A device action could not be safely dispatched or completed."""


def _is_public_url_host(host: str | None) -> bool:
    if not host:
        return False
    normalized = host.rstrip(".").casefold()
    try:
        return ipaddress.ip_address(normalized).is_global
    except ValueError:
        pass
    if not normalized or "." not in normalized:
        return False
    if normalized == "localhost" or normalized.endswith((
        ".localhost", ".local", ".internal", ".lan", ".home", ".home.arpa",
    )):
        return False
    return True


@dataclass
class _PendingAction:
    action_id: str
    session_key: str
    runtime_session_id: str
    event: threading.Event = field(default_factory=threading.Event)
    response: dict[str, Any] | None = None


_lock = threading.RLock()
_pending: dict[str, _PendingAction] = {}
_pending_by_session: dict[str, str] = {}


def validate_plan(steps: Any) -> list[dict[str, Any]]:
    """Validate and canonicalize the fixed, non-shell Android action vocabulary."""
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        raise ValueError(f"steps must contain between 1 and {MAX_STEPS} actions")
    normalized: list[dict[str, Any]] = []
    for index, raw in enumerate(steps):
        if not isinstance(raw, dict):
            raise ValueError(f"step {index + 1} must be an object")
        action = raw.get("action")
        if action == "launch_app":
            app = raw.get("app")
            if not isinstance(app, str) or not app.strip() or len(app) > 100:
                raise ValueError(f"step {index + 1}: app must be 1-100 characters")
            normalized.append({"action": action, "app": app.strip()})
        elif action == "tap_text":
            text = raw.get("text")
            if not isinstance(text, str) or not text.strip() or len(text) > 160:
                raise ValueError(f"step {index + 1}: text must be 1-160 characters")
            normalized.append({"action": action, "text": text.strip()})
        elif action == "type_text":
            text = raw.get("text")
            if not isinstance(text, str) or not text or len(text) > 512:
                raise ValueError(f"step {index + 1}: text must be 1-512 characters")
            normalized.append({"action": action, "text": text})
        elif action == "press_back":
            normalized.append({"action": action})
        elif action == "open_url":
            url = raw.get("url")
            if not isinstance(url, str) or len(url) > 2048:
                raise ValueError(f"step {index + 1}: url must be at most 2048 characters")
            from urllib.parse import urlsplit
            parsed = urlsplit(url.strip())
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.username
                or parsed.password
                or not _is_public_url_host(parsed.hostname)
            ):
                raise ValueError(f"step {index + 1}: only public http/https URLs are supported")
            normalized.append({"action": action, "url": url.strip()})
        elif action == "wait":
            milliseconds = raw.get("milliseconds")
            if isinstance(milliseconds, bool) or not isinstance(milliseconds, int) or not 100 <= milliseconds <= 5000:
                raise ValueError(f"step {index + 1}: milliseconds must be an integer from 100 to 5000")
            normalized.append({"action": action, "milliseconds": milliseconds})
        else:
            raise ValueError(f"step {index + 1}: unsupported action")
    return normalized


def _find_mobile_session(session_key: str) -> tuple[str, dict[str, Any]]:
    if not session_key:
        raise MobileActionError("No active chat session is available for phone control.")
    from tui_gateway import server
    live = server._find_live_session_by_key(session_key)
    if live is None:
        raise MobileActionError("The mobile chat session is no longer active. Reopen it and try again.")
    runtime_id, record = live
    if record.get("source") != "mobile":
        raise MobileActionError("Phone actions are available only in an active Ethos mobile session.")
    transport = record.get("transport")
    if transport is None or getattr(transport, "closed", False):
        raise MobileActionError("The phone is not connected to this chat session.")
    if record.get("mobile_accessibility_enabled") is not True:
        raise MobileActionError(
            "خدمة Ethos لإمكانية الوصول غير مفعّلة؛ لذلك لم تُعرض خطة موافقة ولم يُرسل أي إجراء. "
            "التفعيل يدوي فقط: في تطبيق Ethos افتح الإعدادات > التحكم في الهاتف > فتح إعدادات Android؛ "
            "ثم في Android افتح إمكانية الوصول (Accessibility)، وابحث عن Ethos أو «Ethos — تنفيذ إجراءات الهاتف بموافقتك» "
            "وفعّل الخدمة يدويًا. قد يختلف اسم القسم بين الأجهزة. ارجع إلى المحادثة لتحديث الحالة؛ "
            "لا يستطيع Ethos تفعيل الخدمة من المحادثة."
        )
    return runtime_id, record


def ensure_mobile_session(session_key: str) -> None:
    """Fail quickly before asking for user consent if no authenticated phone is attached."""
    _find_mobile_session(session_key)


def request_mobile_plan(
    session_key: str,
    steps: list[dict[str, Any]],
    *,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Send one user-approved plan to the phone paired to this exact chat session."""
    canonical = validate_plan(steps)
    runtime_id, record = _find_mobile_session(session_key)
    action_id = uuid.uuid4().hex
    pending = _PendingAction(action_id, session_key, runtime_id)
    with _lock:
        if session_key in _pending_by_session:
            raise MobileActionError("A phone action is already running in this chat. Wait for it to finish first.")
        if len(_pending) >= 64:
            raise MobileActionError("The phone action queue is busy. Try again shortly.")
        _pending[action_id] = pending
        _pending_by_session[session_key] = action_id
    try:
        from tui_gateway import server
        transport = record.get("transport")
        if transport is None or getattr(transport, "closed", False):
            raise MobileActionError("The phone disconnected before the action could start.")
        frame = server._event_frame("mobile.action.request", runtime_id, {
            "action_id": action_id,
            "steps": canonical,
        })
        if not transport.write(frame):
            raise MobileActionError("Could not deliver the approved action to the phone.")
        deadline = time.monotonic() + max(1, min(int(timeout_seconds), 300))
        while not pending.event.wait(timeout=min(0.25, max(0.0, deadline - time.monotonic()))):
            if getattr(transport, "closed", False):
                raise MobileActionError("The phone disconnected before returning the action result.")
            if time.monotonic() >= deadline:
                raise MobileActionError("The phone did not finish the action before the timeout; no retry was attempted.")
        response = pending.response
        if not isinstance(response, dict):
            raise MobileActionError("The phone returned an invalid action result.")
        return response
    finally:
        with _lock:
            _pending.pop(action_id, None)
            if _pending_by_session.get(session_key) == action_id:
                _pending_by_session.pop(session_key, None)


def resolve_mobile_plan(session_key: str, action_id: str, result: Any) -> bool:
    """Resolve only the pending action owned by the authenticated session."""
    if not isinstance(action_id, str) or not action_id:
        return False
    if not isinstance(result, dict):
        return False
    try:
        encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError):
        return False
    if len(encoded) > MAX_RESULT_BYTES:
        return False
    status = result.get("status")
    if status not in {"succeeded", "failed", "cancelled"}:
        return False
    with _lock:
        pending = _pending.get(action_id)
        if pending is None or pending.session_key != session_key or pending.event.is_set():
            return False
        pending.response = json.loads(encoded.decode("utf-8"))
        pending.event.set()
        return True


__all__ = [
    "DEFAULT_TIMEOUT_SECONDS", "MAX_STEPS", "MobileActionError",
    "ensure_mobile_session", "request_mobile_plan", "resolve_mobile_plan", "validate_plan",
]
