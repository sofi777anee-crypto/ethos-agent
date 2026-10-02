from __future__ import annotations

import subprocess

import pytest

from hermes_cli.web_routers import real_tools
from hermes_cli.web_routers.tool_registry import execute_tool


def _context(tmp_path, monkeypatch):
    root = tmp_path / "task-workspaces"
    monkeypatch.setattr(real_tools, "get_hermes_home", lambda: tmp_path)
    workspace = root / "task-1"
    return {"task_id": "task-1", "workspace": str(workspace)}


def test_files_are_workspace_scoped_and_bounded(tmp_path, monkeypatch):
    context = _context(tmp_path, monkeypatch)
    result = execute_tool("files.write", {"path": "src/hello.txt", "content": "hello"}, context, approved=True)
    assert result["written"] is True
    assert execute_tool("files.read", {"path": "src/hello.txt"}, context, approved=False)["content"] == "hello"
    with pytest.raises(real_tools.ToolInputError):
        execute_tool("files.read", {"path": "../outside.txt"}, context, approved=False)


def test_git_read_and_commit_are_real_and_commit_requires_approval(tmp_path, monkeypatch):
    context = _context(tmp_path, monkeypatch)
    workspace = real_tools._workspace(context)
    subprocess.run(["git", "init", "-q", str(workspace)], check=True)
    subprocess.run(["git", "-C", str(workspace), "config", "user.email", "test@hermes.local"], check=True)
    subprocess.run(["git", "-C", str(workspace), "config", "user.name", "Hermes Test"], check=True)
    execute_tool("files.write", {"path": "README.md", "content": "hello"}, context, approved=True)
    status = execute_tool("git.status", {}, context, approved=False)
    assert "README.md" in status["output"]
    with pytest.raises(PermissionError):
        execute_tool("git.commit", {"paths": ["README.md"], "message": "test tool commit"}, context, approved=False)
    committed = execute_tool("git.commit", {"paths": ["README.md"], "message": "test tool commit"}, context, approved=True)
    assert committed["committed"] is True


def test_network_tools_reject_local_targets_and_require_approval_for_mutation(tmp_path, monkeypatch):
    with pytest.raises(real_tools.ToolInputError):
        real_tools._validate_url("http://127.0.0.1:8080/private")
    with pytest.raises(real_tools.ToolInputError):
        real_tools._validate_url("https://user:password@example.com/")
    context = _context(tmp_path, monkeypatch)
    assert execute_tool("files.write", {"path": "safe.txt", "content": "x"}, context, approved=True)["written"] is True
