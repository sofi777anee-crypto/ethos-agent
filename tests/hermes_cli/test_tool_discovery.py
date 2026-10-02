from __future__ import annotations

from hermes_cli.web_routers.tool_registry import discover_tools, list_tool_packs, list_tools


def test_tool_packs_and_discovery_filter_mutations():
    packs = list_tool_packs()
    assert {pack["name"] for pack in packs} >= {"browser", "files", "http", "git", "github", "website", "runtime"}
    assert len(list_tools()) == 130
    safe_browser = discover_tools("click fill browser", packs=["browser"], allow_mutations=False)
    assert safe_browser
    assert all(item["packs"] == ["browser"] for item in safe_browser)
    assert all(not item["requires_approval"] for item in safe_browser)
    approved_browser = discover_tools("click fill browser", packs=["browser"], allow_mutations=True)
    names = {item["name"] for item in approved_browser}
    assert {"browser.click", "browser.fill"} <= names
    assert all("risk" in item and "relevance" in item for item in approved_browser)


def test_discovery_can_return_all_safe_tools_without_query():
    result = discover_tools("", allow_mutations=False, limit=100)
    assert result
    assert all(not item["requires_approval"] for item in result)
    assert len(result) < 130
