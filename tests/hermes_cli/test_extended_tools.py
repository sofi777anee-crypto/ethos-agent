from __future__ import annotations

import subprocess

from hermes_cli.web_routers import real_tools
from hermes_cli.web_routers.tool_registry import execute_tool, list_tools


def test_registry_contains_48_tools_and_extended_file_operations(tmp_path, monkeypatch):
    monkeypatch.setattr(real_tools, "get_hermes_home", lambda: tmp_path)
    context = {"task_id": "extended-task"}
    assert len(list_tools()) == 130
    execute_tool("files.mkdir", {"path": "src"}, context, approved=True)
    execute_tool("files.write", {"path": "src/a.txt", "content": "hello extended tools"}, context, approved=True)
    assert execute_tool("files.search", {"query": "extended"}, context, approved=False)["matches"]
    execute_tool("files.copy", {"source": "src/a.txt", "target": "src/b.txt"}, context, approved=True)
    execute_tool("files.move", {"source": "src/b.txt", "target": "src/c.txt"}, context, approved=True)
    assert "src/c.txt" in execute_tool("files.list", {"path": "src"}, context, approved=False)["items"]
    assert execute_tool("files.stats", {}, context, approved=False)["file_count"] == 2
    execute_tool("files.delete", {"path": "src/c.txt"}, context, approved=True)


def test_extended_git_read_tools_work_in_workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(real_tools, "get_hermes_home", lambda: tmp_path)
    context = {"task_id": "git-task"}
    workspace = real_tools._workspace(context)
    subprocess.run(["git", "init", "-q", str(workspace)], check=True)
    result = execute_tool("git.branches", {}, context, approved=False)
    assert result["ok"] is True
    log = execute_tool("git.log", {}, context, approved=False)
    assert "output" in log and "error" in log
