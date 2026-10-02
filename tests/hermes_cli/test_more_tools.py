from __future__ import annotations

from hermes_cli.web_routers import real_tools
from hermes_cli.web_routers.tool_registry import execute_tool, list_tools


def test_second_expansion_reaches_98_and_file_tools_work(tmp_path, monkeypatch):
    monkeypatch.setattr(real_tools, "get_hermes_home", lambda: tmp_path)
    context = {"task_id": "more-tools"}
    assert len(list_tools()) == 130
    execute_tool("files.write", {"path": "data.json", "content": "{\"ok\": true}"}, context, approved=True)
    assert execute_tool("files.read_json", {"path": "data.json"}, context, approved=False)["value"]["ok"] is True
    assert len(execute_tool("files.hash", {"path": "data.json"}, context, approved=False)["sha256"]) == 64
    execute_tool("files.append", {"path": "data.json", "content": "\n"}, context, approved=True)
    assert execute_tool("files.compare", {"left": "data.json", "right": "data.json"}, context, approved=False)["equal"] is True


def test_sensitive_new_tools_are_approval_gated():
    by_name = {item["name"]: item for item in list_tools()}
    for name in ["http.patch", "files.extract", "git.fetch", "github.pr_review", "tests.run"]:
        assert by_name[name]["requires_approval"] is True
