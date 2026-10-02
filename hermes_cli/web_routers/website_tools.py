"""Website Builder tools that bridge the task registry to real preview verification."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from hermes_cli.web_routers.tool_registry import ToolSpec, register_tool


def _project_root(context: dict[str, Any]) -> Path:
    project = Path(str(context.get("project_path") or "")).expanduser().resolve()
    if not project.is_dir() or not (project / "source").is_dir():
        raise ValueError("Website project workspace is missing")
    return project


def _inside(base: Path, value: Any) -> Path:
    target = Path(str(value or "")).expanduser().resolve()
    if target != base and base not in target.parents:
        raise ValueError("Website artifact path escapes the project")
    return target


def _verify_preview(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    from hermes_cli.web_routers.website_browser_verifier import verify_preview
    from hermes_cli.web_routers.website_contracts import verify_contract

    project = _project_root(context)
    output = _inside(project, payload.get("output_path") or project / "source")
    artifact_dir = _inside(project, payload.get("artifact_dir") or project / "browser-verification")
    report = verify_preview(output, timeout=max(5, min(int(payload.get("timeout", 30)), 120)), artifact_dir=artifact_dir)
    index = output / "index.html"
    contract = payload.get("contract") if isinstance(payload.get("contract"), dict) else None
    contract_report = verify_contract(index.read_text(encoding="utf-8", errors="replace"), contract)
    report["contract"] = contract_report
    return {"verified": report.get("status") == "passed" and contract_report["status"] != "failed", "report": report, "project_path": str(project)}


def _repair_preview(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    from hermes_cli.web_routers.website_projects import _repair_preview_with_opencode

    project = _project_root(context)
    failure = str(payload.get("failure") or "Unknown browser verification failure")[:4000]
    _repair_preview_with_opencode(project, failure, threading.Event())
    return {"repaired": True, "project_path": str(project), "failure": failure}


def register_website_tools() -> None:
    for spec in [
        ToolSpec("website.verify_preview", "Run Chromium preview verification for a Website Builder project.", "website_verification", False, True, _verify_preview),
        ToolSpec("website.repair_preview", "Run the bounded Website Builder repair adapter after preview failure.", "website_repair", True, False, _repair_preview),
    ]:
        try:
            register_tool(spec)
        except ValueError:
            pass


__all__ = ["register_website_tools"]
