from types import SimpleNamespace


def test_cron_owner_context_is_server_side_and_not_taken_from_tool_args(monkeypatch):
    import model_tools
    from agent.agent_runtime_helpers import invoke_tool

    observed = {}

    def fake_handle(name, args, task_id=None, **kwargs):
        observed.update(name=name, args=args, kwargs=kwargs)
        return "{}"

    monkeypatch.setattr(model_tools, "handle_function_call", fake_handle)
    agent = SimpleNamespace(
        session_id="session-1", _current_turn_id="turn-1", _current_api_request_id="request-1",
        _memory_manager=None,
        valid_tool_names=["cronjob_manage"], enabled_toolsets=["cronjob"], disabled_toolsets=[],
        _ethos_subscription_subject_id="verified_user",
        _ethos_subscription_home="/accounts/users/verified_user",
        _ethos_subscription_plan="standard",
    )
    args = {"action": "create", "owner_subject_id": "attacker_selected"}

    invoke_tool(agent, "cronjob_manage", args, "task-1", pre_tool_block_checked=True,
                skip_tool_request_middleware=True, skip_tool_execution_middleware=True)

    assert observed["kwargs"]["server_subscription_context"] == {
        "subject_id": "verified_user",
        "home": "/accounts/users/verified_user",
        "plan": "standard",
    }
    assert observed["args"]["owner_subject_id"] == "attacker_selected"
