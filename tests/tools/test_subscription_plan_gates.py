"""Runtime subscription gates must use server-owned account state, not tool/RPC arguments."""
from __future__ import annotations

import json
import threading
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

import ethos_constants
import tools.delegate_tool as delegate_tool
import tools.skills_tool as skills_tool
from ethos_cli.subscription_store import set_plan, subscription_home_for_subject
from tools.registry import registry
from tui_gateway import server
from tui_gateway.transport import bind_transport, reset_transport


def _account(tmp_path: Path, subject: str, plan: str) -> tuple[str, str, str]:
    process_home = tmp_path / "ethos"
    home = subscription_home_for_subject(process_home, subject)
    set_plan(home, subject, plan)
    return subject, str(home), plan


def test_deep_research_list_is_hidden_only_without_feature(tmp_path, monkeypatch):
    skills_dir = tmp_path / "skills"
    for skill_name in ("deep-research", "ordinary-skill"):
        skill_dir = skills_dir / "research" / skill_name
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(
            f"---\nname: {skill_name}\ndescription: {skill_name}\n---\n\nContent.\n",
            encoding="utf-8",
        )
    monkeypatch.setattr(skills_tool, "SKILLS_DIR", skills_dir)
    free_ctx = _account(tmp_path, "research-free", "free")
    standard_ctx = _account(tmp_path, "research-standard", "standard")
    handler = registry.get_entry("skills_list").handler

    free = json.loads(handler({}, subscription_subject_id=free_ctx[0], subscription_home=free_ctx[1],
                             subscription_plan=free_ctx[2]))
    standard = json.loads(handler({}, subscription_subject_id=standard_ctx[0], subscription_home=standard_ctx[1],
                                 subscription_plan=standard_ctx[2]))

    assert "ordinary-skill" in {item["name"] for item in free["skills"]}
    assert "deep-research" not in {item["name"] for item in free["skills"]}
    assert {"ordinary-skill", "deep-research"} <= {item["name"] for item in standard["skills"]}


def test_deep_research_view_denied_for_free_and_allowed_for_entitled_plan(tmp_path, monkeypatch):
    skills_dir = tmp_path / "skills"
    skill_dir = skills_dir / "research" / "deep-research"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: deep-research\ndescription: Research\n---\n\nSensitive skill content.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(skills_tool, "SKILLS_DIR", skills_dir)
    free_ctx = _account(tmp_path, "view-free", "free")
    standard_ctx = _account(tmp_path, "view-standard", "standard")
    handler = registry.get_entry("skill_view").handler

    denied = json.loads(handler({"name": "research/deep-research"}, task_id="free-view",
                                subscription_subject_id=free_ctx[0], subscription_home=free_ctx[1],
                                subscription_plan=free_ctx[2]))
    allowed = json.loads(handler({"name": "research/deep-research"}, task_id="paid-view",
                                 subscription_subject_id=standard_ctx[0], subscription_home=standard_ctx[1],
                                 subscription_plan=standard_ctx[2]))

    assert denied["success"] is False
    assert "not available" in denied["error"]
    assert allowed["success"] is True
    assert "Sensitive skill content" in allowed["content"]


def _patch_delegate_spawn(monkeypatch):
    monkeypatch.setattr(delegate_tool, "is_spawn_paused", lambda: False)
    monkeypatch.setattr(delegate_tool, "_get_max_spawn_depth", lambda: 5)
    monkeypatch.setattr(delegate_tool, "_get_max_concurrent_children", lambda: 4)
    monkeypatch.setattr(delegate_tool, "_load_config", lambda: {"max_iterations": 2})
    monkeypatch.setattr(delegate_tool, "_resolve_delegation_credentials", lambda *_args: {"model": "test-model"})
    monkeypatch.setattr(delegate_tool, "_announce_batch", lambda *_args: None)
    monkeypatch.setattr(delegate_tool, "_capture_origin", lambda: ("", "", None, None))
    monkeypatch.setattr(delegate_tool, "_build_children", lambda tasks, *_args, **_kwargs: (
        [(i, task, object()) for i, task in enumerate(tasks)], None))
    monkeypatch.setattr(delegate_tool, "_run_batch", lambda *_args: json.dumps({"success": True}))
    monkeypatch.setattr(
        "tools.delegation_live_log.create_live_transcripts",
        lambda *_args, **_kwargs: (None, [], []),
    )


def test_multitask_delegation_requires_wide_research_but_single_task_does_not(tmp_path, monkeypatch):
    _patch_delegate_spawn(monkeypatch)
    parent = MagicMock()
    parent._delegate_depth = 0
    free_ctx = _account(tmp_path, "delegate-free", "free")
    batch = [
        {"goal": "Review the first independent research source."},
        {"goal": "Review the second independent research source."},
    ]

    denied = json.loads(delegate_tool.delegate_task(
        tasks=batch, parent_agent=parent, subscription_subject_id=free_ctx[0],
        subscription_home=free_ctx[1], subscription_plan=free_ctx[2]))
    single = json.loads(delegate_tool.delegate_task(
        goal="Review one independent research source.", parent_agent=parent,
        subscription_subject_id=free_ctx[0], subscription_home=free_ctx[1], subscription_plan=free_ctx[2]))

    assert "wide_research" in denied["error"]
    assert single["success"] is True


def _flex_session(**extra):
    return {
        "agent": types.SimpleNamespace(provider="openrouter"),
        "session_key": "flex-session",
        "history": [],
        "history_lock": threading.Lock(),
        "history_version": 0,
        "running": True,
        "attached_images": [],
        "image_counter": 0,
        "cols": 80,
        "slash_worker": None,
        "show_reasoning": False,
        "tool_progress_mode": "all",
        **extra,
    }


def _authenticated_transport(subject: str):
    return types.SimpleNamespace(auth_identity={"user_id": subject, "provider": "basic"})


def test_flex_beta_config_set_uses_authenticated_account_and_only_gates_flex(tmp_path, monkeypatch):
    process_home = tmp_path / "ethos"
    monkeypatch.setattr(ethos_constants, "get_process_ethos_home", lambda: process_home)
    set_plan(subscription_home_for_subject(process_home, "free-account"), "free-account", "free")
    set_plan(subscription_home_for_subject(process_home, "beta-account"), "beta-account", "standard")
    monkeypatch.setattr(server, "_apply_model_switch", lambda _sid, _session, value, **_kw: {
        "value": value, "warning": "", "confirm_required": False, "scope": "session"})
    server._sessions["flex-gate-test"] = _flex_session()
    try:
        token = bind_transport(_authenticated_transport("free-account"))
        denied = server.handle_request({
            "id": "1", "method": "config.set", "params": {
                "session_id": "flex-gate-test", "key": "model", "value": "openai/gpt-6-astra-flex",
                # Client-supplied claims must not override transport/account state.
                "subscription_subject_id": "beta-account", "subscription_plan": "extended",
            }})
        denied_byo = server.handle_request({
            "id": "1b", "method": "config.set", "params": {
                "session_id": "flex-gate-test", "key": "model", "value": "arbitrary-model --provider openai-api",
            }})
        denied_options = server.handle_request({
            "id": "1c", "method": "model.options", "params": {
                "session_id": "flex-gate-test", "include_unconfigured": True,
            }})
        denied_key = server.handle_request({
            "id": "1d", "method": "model.save_key", "params": {
                "session_id": "flex-gate-test", "slug": "openai", "api_key": "not-a-real-key",
            }})
        reset_transport(token)

        token = bind_transport(_authenticated_transport("beta-account"))
        allowed = server.handle_request({
            "id": "2", "method": "config.set", "params": {
                "session_id": "flex-gate-test", "key": "model", "value": "openai/gpt-6-astra-flex",
            }})
        unrelated = server.handle_request({
            "id": "3", "method": "config.set", "params": {
                "session_id": "flex-gate-test", "key": "model", "value": "custom/my-model-flex",
            }})
        reset_transport(token)
    finally:
        server._sessions.pop("flex-gate-test", None)

    assert denied.get("error")
    assert "beta_features" in denied["error"]["message"]
    assert denied_byo.get("result", {}).get("value") == "arbitrary-model"
    for blocked in (denied_options, denied_key):
        assert blocked.get("error")
        assert "beta_features" in blocked["error"]["message"]
    assert allowed.get("result", {}).get("value") == "openai/gpt-6-astra-flex"
    assert unrelated.get("result", {}).get("value") == "custom/my-model-flex"


def test_flex_beta_detector_does_not_classify_unrelated_custom_models():
    from tui_gateway.methods_config_set import _is_flex_beta_model_pick

    assert _is_flex_beta_model_pick("custom/my-model-flex", "custom", None) is False
    assert _is_flex_beta_model_pick("openai/gpt-6-astra-flex", "custom", None) is True
    assert _is_flex_beta_model_pick("custom/gpt-6-astra-flex", "custom", None) is True
    assert _is_flex_beta_model_pick("gpt-6-astra-flex", "openrouter", None) is True
    assert _is_flex_beta_model_pick("any-model-name", "openai-api", None) is False
    assert _is_flex_beta_model_pick("claude-sonnet-4.6", "anthropic", None) is False


def test_model_tool_dispatch_forwards_only_server_subscription_context(tmp_path, monkeypatch):
    import model_tools

    captured = {}
    monkeypatch.setattr(model_tools.registry, "dispatch", lambda name, args, **kwargs: (
        captured.update(name=name, args=args, kwargs=kwargs) or "ok"))
    subject, home, plan = _account(tmp_path, "dispatch-free", "free")

    model_tools.handle_function_call(
        "skills_list", {}, task_id="dispatch-task", skip_pre_tool_call_hook=True,
        skip_tool_request_middleware=True, skip_tool_execution_middleware=True,
        server_subscription_context={"subject_id": subject, "home": home, "plan": plan},
    )

    assert captured["name"] == "skills_list"
    assert captured["kwargs"]["subscription_subject_id"] == subject
    assert captured["kwargs"]["subscription_home"] == home
    assert captured["kwargs"]["subscription_plan"] == plan


def test_deep_research_slash_invocation_respects_server_plan(tmp_path, monkeypatch):
    import agent.skill_commands as skill_commands

    skills_dir = tmp_path / "skills"
    skill_dir = skills_dir / "research" / "deep-research"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: deep-research\ndescription: Research\n---\n\nProtected research instructions.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(skills_tool, "SKILLS_DIR", skills_dir)
    monkeypatch.setattr(skill_commands, "_skill_commands", {})
    monkeypatch.setattr(skill_commands, "_skill_commands_platform", None)
    monkeypatch.setattr(skill_commands, "_skill_commands_home", None)
    assert "/deep-research" in skill_commands.scan_skill_commands()
    free = _account(tmp_path, "slash-free", "free")
    standard = _account(tmp_path, "slash-standard", "standard")

    denied = skill_commands.build_skill_invocation_message(
        "/deep-research", task_id="free-skill", subscription_context={
            "subject_id": free[0], "home": free[1], "plan": free[2]})
    allowed = skill_commands.build_skill_invocation_message(
        "/deep-research", task_id="standard-skill", subscription_context={
            "subject_id": standard[0], "home": standard[1], "plan": standard[2]})

    assert denied is None
    assert allowed and "Protected research instructions" in allowed


def test_direct_delegate_dispatch_passes_server_entitlement(tmp_path):
    from run_agent import AIAgent

    subject, home, plan = _account(tmp_path, "direct-delegate-free", "free")
    parent = types.SimpleNamespace(
        _delegate_depth=0, _ethos_subscription_subject_id=subject,
        _ethos_subscription_home=home, _ethos_subscription_plan=plan)
    result = json.loads(AIAgent._dispatch_delegate_task(parent, {"tasks": [
        {"goal": "Independent source one"}, {"goal": "Independent source two"},
    ]}))

    assert "wide_research" in result["error"]
