from __future__ import annotations

from hermes_cli.web_routers import real_tools
from hermes_cli.web_routers.tool_registry import execute_tool, list_tools


def test_ops_expansion_reaches_130_and_local_observability_works(tmp_path, monkeypatch):
    monkeypatch.setattr(real_tools, "get_hermes_home", lambda: tmp_path)
    context = {"task_id": "ops-tools"}
    assert len(list_tools()) == 130
    assert execute_tool("ci.pipeline_status", {}, context, approved=False)["status"] == "available"
    health = execute_tool("observability.health", {}, context, approved=False)
    assert health["status"] == "healthy"
    metrics = execute_tool("observability.metrics", {}, context, approved=False)
    assert metrics["file_count"] >= 0
    deployment = execute_tool("ci.run_deploy", {"version": "v1"}, context, approved=True)
    assert deployment["recorded"] is True
    history = execute_tool("ci.deployment_history", {}, context, approved=False)
    assert history["deployments"][-1]["version"] == "v1"


def test_ops_mutations_require_approval():
    by_name = {item["name"]: item for item in list_tools()}
    for name in ["ci.run_pipeline", "ci.run_deploy", "ci.rollback_deploy", "tests.security", "tests.e2e"]:
        assert by_name[name]["requires_approval"] is True
    for name in ["ci.pipeline_status", "observability.health", "observability.errors", "tests.accessibility"]:
        assert by_name[name]["requires_approval"] is False
