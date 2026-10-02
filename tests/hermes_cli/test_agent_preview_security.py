from __future__ import annotations
import base64
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from hermes_cli.dashboard_auth import ws_tickets
from hermes_cli.dashboard_auth.ws_tickets import (
    PREVIEW_TTL_SECONDS,
    _reset_for_tests,
    TicketInvalid,
    mint_agent_run_share_ticket,
    mint_agent_preview_ticket,
    revoke_agent_run_share_ticket,
    validate_agent_run_share_ticket,
    validate_agent_preview_ticket,
)
from hermes_cli.web_routers.agent_projects import AgentAttachment, AgentEvaluationBody, AgentRunBody, _access, _allowed_preview_files, _evaluate_run, _read_run_history, _record_run, _record_session, _run_project, _safe_preview_file, _sandbox_command, _session_context, _stream_project_run, _write_collaborators


@pytest.fixture(autouse=True)
def reset_tickets():
    _reset_for_tests()
    yield
    _reset_for_tests()


def test_agent_preview_ticket_is_accepted_only_before_expiry(monkeypatch):
    clock = {"now": 2_000_000}
    monkeypatch.setattr(ws_tickets.time, "time", lambda: clock["now"])
    ticket = mint_agent_preview_ticket(user_id="user-1", provider="stub", project_id="a" * 24)
    assert validate_agent_preview_ticket(ticket, project_id="a" * 24)["purpose"] == "agent-preview"
    clock["now"] += PREVIEW_TTL_SECONDS + 1
    with pytest.raises(TicketInvalid, match="expired"):
        validate_agent_preview_ticket(ticket, project_id="a" * 24)


def test_run_share_ticket_is_bound_to_project_and_run_and_revocable():
    ticket = mint_agent_run_share_ticket(user_id="user-1", provider="stub", project_id="a" * 24, run_id="run-1")
    assert validate_agent_run_share_ticket(ticket, project_id="a" * 24, run_id="run-1")["purpose"] == "agent-run-share"
    with pytest.raises(TicketInvalid, match="scope"):
        validate_agent_run_share_ticket(ticket, project_id="a" * 24, run_id="run-2")
    revoke_agent_run_share_ticket(ticket, project_id="a" * 24, run_id="run-1", user_id="user-1")
    with pytest.raises(TicketInvalid):
        validate_agent_run_share_ticket(ticket, project_id="a" * 24, run_id="run-1")


def test_collaborator_roles_limit_access(tmp_path: Path):
    project = tmp_path / ("i" * 24)
    project.mkdir()
    (project / "project.json").write_text('{"id":"' + "i" * 24 + '","owner_id":"owner","status":"ready"}', encoding="utf-8")
    _write_collaborators(project, [{"user_id": "runner", "role": "runner"}])
    request = SimpleNamespace(state=SimpleNamespace(session=SimpleNamespace(user_id="runner")))
    assert _access(project, request, "runner")["access_role"] == "runner"
    with pytest.raises(HTTPException):
        _access(project, request, "editor")


def test_sandbox_command_does_not_put_credentials_in_argv(monkeypatch, tmp_path: Path):
    monkeypatch.setattr("hermes_cli.web_routers.agent_projects.shutil.which", lambda _: "/usr/bin/bwrap")
    command = _sandbox_command(["python", "runner.py"], tmp_path, {"OPENAI_API_KEY": "secret-value"})
    assert "secret-value" not in command
    assert "--setenv" not in command


def test_allowed_files_exclude_secrets_and_escape_paths(tmp_path: Path):
    project = tmp_path / ("b" * 24)
    source = project / "source"
    source.mkdir(parents=True)
    (source / "agent.manifest.json").write_text("{}", encoding="utf-8")
    (source / "main.py").write_text("print('ok')", encoding="utf-8")
    (source / ".env").write_text("API_KEY=secret", encoding="utf-8")
    (source / "token.pem").write_text("secret", encoding="utf-8")
    assert [relative for relative, _ in _allowed_preview_files(project)] == ["agent.manifest.json", "main.py"]
    with pytest.raises(HTTPException):
        _safe_preview_file(project, "../project.json")
    with pytest.raises(HTTPException):
        _safe_preview_file(project, ".env")


def test_manual_run_passes_input_and_returns_bounded_result(tmp_path: Path, monkeypatch):
    project = tmp_path / ("c" * 24)
    source = project / "source"
    source.mkdir(parents=True)
    (source / "agent.manifest.json").write_text(
        '{"name":"demo","required_capabilities":["text"],"test_command":"python runner.py","run_command":"python runner.py"}',
        encoding="utf-8",
    )
    (source / "runner.py").write_text("import sys; print(sys.stdin.read())", encoding="utf-8")
    monkeypatch.setattr("hermes_cli.web_routers.agent_projects._discover_credentials", lambda _: [{"provider": "stub", "configured": True}])
    monkeypatch.setattr("hermes_cli.web_routers.agent_projects._credential_values", lambda: {})
    result = _run_project(project, AgentRunBody(input="hello", approved_capabilities=["text"]))
    assert result["status"] == "passed"
    assert result["stdout"].strip() == "hello"


def test_stream_run_emits_output_and_terminal_event(tmp_path: Path, monkeypatch):
    project = tmp_path / ("d" * 24)
    source = project / "source"
    source.mkdir(parents=True)
    (source / "agent.manifest.json").write_text(
        '{"name":"demo","required_capabilities":["text"],"test_command":"python runner.py","run_command":"python runner.py"}',
        encoding="utf-8",
    )
    (source / "runner.py").write_text("import sys; print('live:' + sys.stdin.read())", encoding="utf-8")
    monkeypatch.setattr("hermes_cli.web_routers.agent_projects._discover_credentials", lambda _: [{"provider": "stub", "configured": True}])
    monkeypatch.setattr("hermes_cli.web_routers.agent_projects._credential_values", lambda: {})
    events = list(_stream_project_run(project, AgentRunBody(input="stream", approved_capabilities=["text"]), "user-1"))
    assert any('event: output' in event and 'live:stream' in event for event in events)
    assert any('event: done' in event and '"status": "passed"' in event for event in events)


def test_agent_session_is_scoped_and_reuses_prior_turn():
    session_id = "session-test-123"
    assert _session_context(session_id, "project-a", "user-a") == ""
    _record_session(session_id, "project-a", "user-a", "first", "answer")
    assert "User: first" in _session_context(session_id, "project-a", "user-a")
    with pytest.raises(HTTPException, match="scope"):
        _session_context(session_id, "project-b", "user-a")
    with pytest.raises(HTTPException, match="scope"):
        _session_context(session_id, "project-a", "user-b")


def test_stream_requires_capability_approval(tmp_path: Path, monkeypatch):
    project = tmp_path / ("e" * 24)
    source = project / "source"
    source.mkdir(parents=True)
    (source / "agent.manifest.json").write_text(
        '{"name":"demo","required_capabilities":["coding"],"test_command":"python runner.py"}',
        encoding="utf-8",
    )
    events = list(_stream_project_run(project, AgentRunBody(input="run"), "user-a"))
    assert any('"status": "approval_required"' in event and 'coding' in event for event in events)


def test_run_writes_only_to_disposable_sandbox_copy(tmp_path: Path, monkeypatch):
    project = tmp_path / ("f" * 24)
    source = project / "source"
    source.mkdir(parents=True)
    (source / "agent.manifest.json").write_text(
        '{"name":"demo","required_capabilities":["text"],"test_command":"python runner.py","run_command":"python runner.py"}',
        encoding="utf-8",
    )
    (source / "runner.py").write_text("from pathlib import Path; Path('sandbox-only.txt').write_text('ok'); print('isolated')", encoding="utf-8")
    monkeypatch.setattr("hermes_cli.web_routers.agent_projects._discover_credentials", lambda _: [{"provider": "stub", "configured": True}])
    monkeypatch.setattr("hermes_cli.web_routers.agent_projects._credential_values", lambda: {})
    result = _run_project(project, AgentRunBody(input="run", approved_capabilities=["text"]))
    assert result["status"] == "passed"
    assert not (source / "sandbox-only.txt").exists()


def test_attachment_is_available_only_inside_sandbox(tmp_path: Path, monkeypatch):
    project = tmp_path / ("g" * 24)
    source = project / "source"
    source.mkdir(parents=True)
    (source / "agent.manifest.json").write_text(
        '{"name":"demo","required_capabilities":["text"],"test_command":"python runner.py","run_command":"python runner.py"}',
        encoding="utf-8",
    )
    (source / "runner.py").write_text("from pathlib import Path; print(Path('attachments/input.txt').read_text())", encoding="utf-8")
    monkeypatch.setattr("hermes_cli.web_routers.agent_projects._discover_credentials", lambda _: [{"provider": "stub", "configured": True}])
    monkeypatch.setattr("hermes_cli.web_routers.agent_projects._credential_values", lambda: {})
    attachment = AgentAttachment(name="input.txt", content_base64=base64.b64encode(b"attached").decode(), mime_type="text/plain")
    result = _run_project(project, AgentRunBody(input="run", approved_capabilities=["text"], attachments=[attachment]))
    assert result["status"] == "passed"
    assert result["stdout"].strip() == "attached"
    unsafe = AgentAttachment(name="secret.exe", content_base64=base64.b64encode(b"x").decode())
    with pytest.raises(HTTPException):
        _run_project(project, AgentRunBody(input="run", approved_capabilities=["text"], attachments=[unsafe]))


def test_run_history_persists_and_accepts_bounded_evaluation(tmp_path: Path):
    project = tmp_path / ("h" * 24)
    project.mkdir()
    _record_run(project, {"run_id": "run-1", "status": "passed", "input": "hello", "created_at": 1})
    assert _read_run_history(project)[0]["status"] == "passed"
    updated = _evaluate_run(project, "run-1", AgentEvaluationBody(rating=5, note="واضح"))
    assert updated["rating"] == 5
    assert _read_run_history(project)[0]["evaluation_note"] == "واضح"
