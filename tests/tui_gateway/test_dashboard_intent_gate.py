from __future__ import annotations

from types import SimpleNamespace

import pytest

from tui_gateway import server
from tui_gateway.prompt_turn import _dashboard_tool_gate


def test_dashboard_plan_only_turn_exposes_no_toolsets_and_restores_agent():
    agent = SimpleNamespace(enabled_toolsets=["terminal", "file", "browser"])
    original = list(agent.enabled_toolsets)

    with _dashboard_tool_gate(agent, dashboard_turn=True, execution_mode="plan_only"):
        assert agent.enabled_toolsets == []

    assert agent.enabled_toolsets == original


def test_dashboard_execute_turn_keeps_the_configured_toolsets():
    agent = SimpleNamespace(enabled_toolsets=["terminal", "file"])

    with _dashboard_tool_gate(agent, dashboard_turn=True, execution_mode="execute"):
        assert agent.enabled_toolsets == ["terminal", "file"]

    assert agent.enabled_toolsets == ["terminal", "file"]


def test_non_dashboard_plan_only_mode_does_not_change_other_clients():
    agent = SimpleNamespace(enabled_toolsets=["terminal", "file"])

    with _dashboard_tool_gate(agent, dashboard_turn=False, execution_mode="plan_only"):
        assert agent.enabled_toolsets == ["terminal", "file"]


def test_dashboard_gate_fails_closed_if_tool_access_cannot_be_changed():
    class ImmutableAgent:
        __slots__ = ()

    with pytest.raises(RuntimeError, match="Could not enforce dashboard plan-only"):
        with _dashboard_tool_gate(ImmutableAgent(), dashboard_turn=True, execution_mode="plan_only"):
            pytest.fail("the plan-only turn must not start when the tool gate cannot be enforced")


def test_queued_dashboard_turns_keep_their_own_intent_policy(monkeypatch):
    monkeypatch.setattr(server, "_drop_queued_duplicates_of_inflight_user", lambda _session: None)
    session = {"inflight_turn": None}

    server._enqueue_prompt(
        session, "first note", None, dashboard_execution_mode="plan_only", client_surface="dashboard")
    server._enqueue_prompt(
        session, "follow-up note", None, dashboard_execution_mode="plan_only", client_surface="dashboard")
    server._enqueue_prompt(
        session, "perform the requested operation", None,
        dashboard_execution_mode="execute", client_surface="dashboard")

    assert session["queued_prompt"]["text"] == "first note\n\nfollow-up note"
    assert session["queued_prompt"]["dashboard_execution_mode"] == "plan_only"
    assert session["queued_prompt"]["client_surface"] == "dashboard"
    assert session["queued_prompts"] == [{
        "text": "perform the requested operation",
        "transport": None,
        "dashboard_execution_mode": "execute",
        "client_surface": "dashboard",
    }]
