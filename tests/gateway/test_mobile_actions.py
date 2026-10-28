import json
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
import tui_gateway

from tui_gateway import mobile_actions


def test_validate_plan_accepts_only_bounded_allowlisted_actions():
    assert mobile_actions.validate_plan([
        {"action": "launch_app", "app": "Settings"},
        {"action": "tap_text", "text": "Network"},
        {"action": "type_text", "text": "hello"},
        {"action": "press_back"},
        {"action": "open_url", "url": "https://example.com/path"},
        {"action": "open_url", "url": "https://[2001:4860:4860::8888]/"},
        {"action": "wait", "milliseconds": 500},
    ]) == [
        {"action": "launch_app", "app": "Settings"},
        {"action": "tap_text", "text": "Network"},
        {"action": "type_text", "text": "hello"},
        {"action": "press_back"},
        {"action": "open_url", "url": "https://example.com/path"},
        {"action": "open_url", "url": "https://[2001:4860:4860::8888]/"},
        {"action": "wait", "milliseconds": 500},
    ]


def test_mobile_tool_is_registered_only_in_mobile_toolset():
    import tools.mobile_action_tool  # noqa: F401
    from tools.registry import _module_registers_tools, registry
    from toolsets import resolve_toolset

    tool_path = Path(__file__).resolve().parents[2] / "tools" / "mobile_action_tool.py"
    assert _module_registers_tools(tool_path)
    assert registry.get_toolset_for_tool("mobile_execute_plan") == "mobile_device"
    assert "mobile_execute_plan" in resolve_toolset("ethos-mobile", include_registry=False)
    assert "mobile_execute_plan" not in resolve_toolset("ethos-cli", include_registry=False)


def test_mobile_gateway_surface_adds_phone_actions_only_for_mobile():
    from tui_gateway.server import _gui_surface_toolsets

    assert "mobile_device" in _gui_surface_toolsets("mobile")
    assert "mobile_device" not in _gui_surface_toolsets("cli")
    assert "mobile_device" not in _gui_surface_toolsets("desktop")


def test_mobile_action_tool_is_not_deferred_when_mobile_surface_is_enabled():
    import tools.mobile_action_tool  # noqa: F401
    from tools.tool_search import is_deferrable_tool_name

    assert not is_deferrable_tool_name("mobile_execute_plan")


def test_mobile_tool_denial_never_dispatches_to_phone(monkeypatch):
    import tools.mobile_action_tool as tool

    monkeypatch.setitem(
        sys.modules,
        "tools.approval_context",
        SimpleNamespace(get_current_session_key=lambda default="": "session-A"),
    )
    monkeypatch.setitem(
        sys.modules,
        "tools.approval_prompt",
        SimpleNamespace(request_elicitation_consent=lambda *args, **kwargs: "deny"),
    )
    monkeypatch.setattr(tool, "ensure_mobile_session", lambda _key: None)
    monkeypatch.setattr(
        tool,
        "request_mobile_plan",
        lambda *_args, **_kwargs: pytest.fail("a denied plan must never be dispatched"),
    )

    result = tool.mobile_execute_plan("افتح الإعدادات", [{"action": "launch_app", "app": "Settings"}])
    assert "لم يوافق المستخدم" in result


@pytest.mark.parametrize(
    ("gateway_choice", "expected_dispatch"), [("allow", True), ("deny", False)]
)
def test_mobile_tool_maps_android_approval_choice_before_dispatch(
    monkeypatch, gateway_choice, expected_dispatch
):
    import tools.mobile_action_tool as tool
    import tools.approval_prompt as approval_prompt
    from tools import approval

    context = SimpleNamespace(
        get_current_session_key=lambda default="": "session-A",
        _is_gateway_approval_context=lambda: True,
    )
    monkeypatch.setitem(sys.modules, "tools.approval_context", context)
    monkeypatch.setattr(approval_prompt, "_ctx", context)
    monkeypatch.setattr(approval, "_gateway_notify_cb", lambda _key: lambda _data: None)
    monkeypatch.setattr(
        approval_prompt._gw,
        "_await_gateway_decision",
        lambda *_args, **_kwargs: {"resolved": True, "choice": gateway_choice},
    )
    monkeypatch.setattr(tool, "ensure_mobile_session", lambda _key: None)
    dispatch_calls = []
    monkeypatch.setattr(
        tool,
        "request_mobile_plan",
        lambda session_key, steps: dispatch_calls.append((session_key, steps))
        or {"status": "succeeded", "steps_completed": 1},
    )

    result = tool.mobile_execute_plan(
        "افتح الإعدادات", [{"action": "launch_app", "app": "Settings"}]
    )

    assert bool(dispatch_calls) is expected_dispatch
    if not expected_dispatch:
        assert "لم يوافق المستخدم" in result


def test_mobile_tool_dispatches_only_after_exact_plan_is_accepted(monkeypatch):
    import tools.mobile_action_tool as tool

    consent_calls = []
    dispatch_calls = []
    monkeypatch.setitem(
        sys.modules,
        "tools.approval_context",
        SimpleNamespace(get_current_session_key=lambda default="": "session-A"),
    )
    monkeypatch.setitem(
        sys.modules,
        "tools.approval_prompt",
        SimpleNamespace(
            request_elicitation_consent=lambda *args, **kwargs: (
                consent_calls.append((args, kwargs)) or "accept"
            )
        ),
    )
    monkeypatch.setattr(tool, "ensure_mobile_session", lambda _key: None)
    monkeypatch.setattr(
        tool,
        "request_mobile_plan",
        lambda session_key, steps: dispatch_calls.append((session_key, steps))
        or {"status": "succeeded", "steps_completed": 1},
    )

    result = tool.mobile_execute_plan(
        "افتح الإعدادات", [{"action": "launch_app", "app": " Settings "}]
    )
    assert dispatch_calls == [("session-A", [{"action": "launch_app", "app": "Settings"}])]
    assert consent_calls and "افتح التطبيق: Settings" in consent_calls[0][0][0]
    assert json.loads(result)["status"] == "succeeded"


def test_oversized_approval_plan_is_rejected_without_truncation(monkeypatch):
    import tools.mobile_action_tool as tool

    monkeypatch.setitem(
        sys.modules,
        "tools.approval_context",
        SimpleNamespace(get_current_session_key=lambda default="": "session-A"),
    )
    monkeypatch.setitem(
        sys.modules,
        "tools.approval_prompt",
        SimpleNamespace(
            request_elicitation_consent=lambda *args, **kwargs: pytest.fail(
                "the agent must not ask for consent to a plan it cannot display completely"
            )
        ),
    )
    monkeypatch.setattr(tool, "ensure_mobile_session", lambda _key: None)
    monkeypatch.setattr(
        tool,
        "request_mobile_plan",
        lambda *_args, **_kwargs: pytest.fail("an oversized plan must never be dispatched"),
    )

    steps = [{"action": "type_text", "text": "x" * 512} for _ in range(6)]
    result = tool.mobile_execute_plan("أدخل نصوصًا", steps)
    assert "قسّم المهمة" in result


@pytest.mark.parametrize("steps", [
    [],
    [{"action": "shell", "command": "id"}],
    [{"action": "launch_app", "app": ""}],
    [{"action": "tap_text", "text": "x" * 161}],
    [{"action": "wait", "milliseconds": True}],
    [{"action": "wait", "milliseconds": 50}],
    [{"action": "open_url", "url": "file:///etc/passwd"}],
    [{"action": "open_url", "url": "https://user:pass@example.com"}],
    [{"action": "open_url", "url": "http://127.0.0.1/admin"}],
    [{"action": "open_url", "url": "http://192.168.1.1/"}],
    [{"action": "open_url", "url": "http://router.local/"}],
    [{"action": "open_url", "url": "http://localhost/"}],
    [{"action": "open_url", "url": "http://[::1]/"}],
    [{"action": "press_back"}] * (mobile_actions.MAX_STEPS + 1),
])
def test_validate_plan_rejects_unsafe_or_unbounded_actions(steps):
    with pytest.raises(ValueError):
        mobile_actions.validate_plan(steps)


def test_resolve_mobile_plan_is_bound_to_exact_session_and_single_use():
    pending = mobile_actions._PendingAction("action-1", "session-A", "runtime-A")
    with mobile_actions._lock:
        mobile_actions._pending[pending.action_id] = pending
        mobile_actions._pending_by_session[pending.session_key] = pending.action_id
    try:
        assert not mobile_actions.resolve_mobile_plan(
            "session-B", "action-1", {"status": "succeeded"})
        assert not mobile_actions.resolve_mobile_plan(
            "session-A", "action-1", {"status": "pending"})
        assert mobile_actions.resolve_mobile_plan(
            "session-A", "action-1", {"status": "succeeded", "steps_completed": 1})
        assert pending.event.is_set()
        assert pending.response == {"status": "succeeded", "steps_completed": 1}
        assert not mobile_actions.resolve_mobile_plan(
            "session-A", "action-1", {"status": "succeeded"})
    finally:
        with mobile_actions._lock:
            mobile_actions._pending.pop(pending.action_id, None)
            mobile_actions._pending_by_session.pop(pending.session_key, None)


def test_mobile_rpc_requires_mobile_source_and_matching_pending_request():
    from tui_gateway import methods_mobile

    current = {"source": "mobile", "session_key": "session-A"}
    gateway = SimpleNamespace(
        _methods={},
        _sess=lambda params, rid: (current, None),
        _err=lambda rid, code, message: {"id": rid, "error": {"code": code, "message": message}},
        _ok=lambda rid, result: {"id": rid, "result": result},
    )
    methods_mobile.register(gateway)
    handler = gateway._methods["mobile.action.respond"]
    capability_handler = gateway._methods["mobile.capabilities.update"]

    current["source"] = "telegram"
    assert capability_handler("cap-1", {"accessibility_enabled": True})["error"]["code"] == 4032
    assert handler("rpc-1", {
        "action_id": "action-1",
        "result": {"status": "succeeded"},
    })["error"]["code"] == 4032
    current["source"] = "mobile"
    assert capability_handler("cap-2", {"accessibility_enabled": "true"})["error"]["code"] == 4006
    assert capability_handler("cap-3", {"accessibility_enabled": True})["result"]["updated"] is True
    assert current["mobile_accessibility_enabled"] is True
    assert handler("rpc-2", {
        "action_id": "not-pending",
        "result": {"status": "succeeded"},
    })["error"]["code"] == 4009

    pending = mobile_actions._PendingAction("action-1", "session-A", "runtime-A")
    with mobile_actions._lock:
        mobile_actions._pending[pending.action_id] = pending
        mobile_actions._pending_by_session[pending.session_key] = pending.action_id
    try:
        response = handler("rpc-3", {
            "action_id": "action-1",
            "result": {"status": "succeeded", "steps_completed": 1},
        })
        assert response["result"]["accepted"] is True
        assert pending.event.is_set()
    finally:
        with mobile_actions._lock:
            mobile_actions._pending.pop(pending.action_id, None)
            mobile_actions._pending_by_session.pop(pending.session_key, None)


def test_request_mobile_plan_returns_result_from_same_authenticated_session(monkeypatch):
    class FakeTransport:
        closed = False

        def write(self, frame):
            payload = frame["params"]["payload"]
            threading.Thread(
                target=lambda: mobile_actions.resolve_mobile_plan(
                    "session-A", payload["action_id"],
                    {"status": "succeeded", "steps_completed": 1}),
                daemon=True,
            ).start()
            return True

    transport = FakeTransport()
    record = {"source": "mobile", "mobile_accessibility_enabled": True, "transport": transport}
    monkeypatch.setattr(mobile_actions, "_find_mobile_session", lambda key: ("runtime-A", record))
    monkeypatch.setattr(
        tui_gateway,
        "server",
        SimpleNamespace(
            _event_frame=lambda kind, sid, payload: {
                "method": "event",
                "params": {"type": kind, "session_id": sid, "payload": payload},
            }
        ),
        raising=False,
    )

    result = mobile_actions.request_mobile_plan(
        "session-A", [{"action": "press_back"}], timeout_seconds=2)
    assert result == {"status": "succeeded", "steps_completed": 1}
    assert mobile_actions._pending == {}
    assert mobile_actions._pending_by_session == {}


def test_request_mobile_plan_refuses_parallel_actions_for_one_session(monkeypatch):
    record = {
        "source": "mobile",
        "mobile_accessibility_enabled": True,
        "transport": type("T", (), {"closed": False, "write": lambda *_: True})(),
    }
    monkeypatch.setattr(mobile_actions, "_find_mobile_session", lambda key: ("runtime-A", record))
    with mobile_actions._lock:
        mobile_actions._pending_by_session["session-A"] = "existing"
    try:
        with pytest.raises(mobile_actions.MobileActionError, match="already running"):
            mobile_actions.request_mobile_plan("session-A", [{"action": "press_back"}], timeout_seconds=1)
    finally:
        with mobile_actions._lock:
            mobile_actions._pending_by_session.pop("session-A", None)


def test_mobile_session_without_accessibility_is_rejected_before_consent(monkeypatch):
    record = {"source": "mobile", "mobile_accessibility_enabled": False,
              "transport": type("T", (), {"closed": False})()}
    monkeypatch.setattr(
        tui_gateway,
        "server",
        SimpleNamespace(_find_live_session_by_key=lambda key: ("runtime-A", record)),
        raising=False,
    )
    with pytest.raises(mobile_actions.MobileActionError, match="لم تُعرض خطة موافقة") as exc:
        mobile_actions.ensure_mobile_session("session-A")
    assert "التحكم في الهاتف" in str(exc.value)
    assert "لا يستطيع Ethos تفعيل الخدمة من المحادثة" in str(exc.value)
    record["mobile_accessibility_enabled"] = True
    mobile_actions.ensure_mobile_session("session-A")
