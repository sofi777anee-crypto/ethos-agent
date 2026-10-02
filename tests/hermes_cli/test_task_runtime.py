

def test_task_graph_for_website_build_is_ordered_and_contract_driven():
    from hermes_cli.web_routers.website_job_queue import _task_graph_for_kind

    graph = _task_graph_for_kind("build")
    assert [step["key"] for step in graph] == ["queued", "running", "building", "browser_verified", "preview_ready", "succeeded"]
    assert graph[2]["depends_on"] == ["running"]
    assert graph[3]["depends_on"] == ["building"]
    assert graph[-1]["depends_on"] == ["preview_ready"]
    assert graph[-1]["contract"] == {"source_status": "succeeded"}
