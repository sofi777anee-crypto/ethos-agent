"""Regression tests for the gateway's conversational opening policy."""

from types import SimpleNamespace

from agent.conversation_loop import _two_phase_opening_enabled


def test_tools_enable_two_phase_opening_for_execution_turns():
    agent = SimpleNamespace(tools=[{"type": "function"}])

    assert _two_phase_opening_enabled(agent) is True


def test_gateway_conversation_opt_out_disables_two_phase_opening():
    agent = SimpleNamespace(
        tools=[{"type": "function"}],
        _skip_two_phase_opening=True,
    )

    assert _two_phase_opening_enabled(agent) is False


def test_no_tools_never_enable_two_phase_opening():
    assert _two_phase_opening_enabled(SimpleNamespace(tools=[])) is False
    assert _two_phase_opening_enabled(SimpleNamespace(tools=None)) is False


def test_opt_out_is_scoped_to_the_current_agent_turn():
    agent = SimpleNamespace(tools=[{"type": "function"}], _skip_two_phase_opening=True)

    assert _two_phase_opening_enabled(agent) is False
    agent._skip_two_phase_opening = False
    assert _two_phase_opening_enabled(agent) is True


__all__ = [
    "test_tools_enable_two_phase_opening_for_execution_turns",
    "test_gateway_conversation_opt_out_disables_two_phase_opening",
    "test_no_tools_never_enable_two_phase_opening",
    "test_opt_out_is_scoped_to_the_current_agent_turn",
]


# Keep this module intentionally backend-only; it does not import desktop or Electron code.
_ = __all__
