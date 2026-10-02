"""Additional bounded tools exposed by the web Tool Registry."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import urllib.request
from pathlib import Path
from typing import Any

from hermes_cli.web_routers.tool_registry import ToolSpec, register_tool
from hermes_cli.web_routers.real_tools import _MAX_FILE_BYTES, _safe_path, _run_git, _validate_url, _workspace


def _files_list(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    root = _workspace(context)
    relative = str(payload.get("path") or "")
    target = root if not relative else _safe_path(context, relative)
    if not target.is_dir():
        raise ValueError("Directory does not exist")
    items = sorted(str(item.relative_to(root)) for item in target.iterdir() if not item.name.startswith("."))[:1000]
    return {"path": relative or ".", "items": items}


def _files_search(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    query = str(payload.get("query") or "")
    if not query or len(query) > 200:
        raise ValueError("Search query must contain 1-200 characters")
    root = _workspace(context)
    matches: list[dict[str, Any]] = []
    for path in root.rglob("*"):
        if len(matches) >= 200 or not path.is_file() or path.is_symlink() or path.stat().st_size > _MAX_FILE_BYTES:
            continue
        try:
            for line_number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if query.lower() in line.lower():
                    matches.append({"path": str(path.relative_to(root)), "line": line_number, "text": line[:500]})
        except OSError:
            continue
    return {"query": query, "matches": matches}


def _files_mkdir(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    target = _safe_path(context, payload.get("path"))
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    return {"created": True, "path": str(target.relative_to(_workspace(context)))}


def _files_copy(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    source = _safe_path(context, payload.get("source"))
    target = _safe_path(context, payload.get("target"))
    if not source.is_file() or source.stat().st_size > _MAX_FILE_BYTES:
        raise ValueError("Source file is missing or too large")
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return {"copied": True, "source": str(source.relative_to(_workspace(context))), "target": str(target.relative_to(_workspace(context)))}


def _files_move(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    source = _safe_path(context, payload.get("source"))
    target = _safe_path(context, payload.get("target"))
    if not source.exists():
        raise ValueError("Source path does not exist")
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    source.rename(target)
    return {"moved": True, "target": str(target.relative_to(_workspace(context)))}


def _files_delete(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    target = _safe_path(context, payload.get("path"))
    if not target.exists():
        return {"deleted": False, "reason": "not_found"}
    if target.is_dir():
        shutil.rmtree(target)
    else:
        target.unlink()
    return {"deleted": True, "path": str(target.relative_to(_workspace(context)))}


def _files_stats(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    target = _safe_path(context, payload.get("path")) if payload.get("path") else _workspace(context)
    files = [p for p in target.rglob("*") if p.is_file() and not p.is_symlink()]
    return {"path": str(target.relative_to(_workspace(context))) if target != _workspace(context) else ".", "file_count": len(files), "bytes": sum(p.stat().st_size for p in files)}


def _http_method(method: str, payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    url = _validate_url(payload.get("url"))
    body = payload.get("body")
    data = None
    headers = {"User-Agent": "Hermes-Agent-Tool/1.0", "Accept": "application/json,text/plain;q=0.9"}
    if body is not None:
        if isinstance(body, (dict, list)):
            data = json.dumps(body, ensure_ascii=False).encode()
            headers["Content-Type"] = "application/json"
        elif isinstance(body, str) and len(body.encode()) <= _MAX_FILE_BYTES:
            data = body.encode()
        else:
            raise ValueError("HTTP body must be bounded text or JSON")
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=15) as response:
        raw = response.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError("HTTP response exceeds the 2 MiB limit")
        return {"url": response.geturl(), "status": response.status, "content_type": response.headers.get_content_type(), "body": raw.decode("utf-8", errors="replace"), "bytes": len(raw)}


def _http_head(payload, context):
    return _http_method("HEAD", payload, context)


def _http_post(payload, context):
    return _http_method("POST", payload, context)


def _http_put(payload, context):
    return _http_method("PUT", payload, context)


def _http_delete(payload, context):
    return _http_method("DELETE", payload, context)


def _browser_action(action: str):
    from hermes_cli.web_routers.browser_adapter import _run

    def handler(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
        selector = str(payload.get("selector") or "").strip()
        if not selector or len(selector) > 500:
            raise ValueError("A valid selector is required")
        def act(page, data):
            locator = page.locator(selector).first
            if action == "press":
                locator.press(str(data.get("key") or "Enter"), timeout=15_000)
            elif action == "select":
                locator.select_option(str(data.get("value") or ""), timeout=15_000)
            elif action == "wait":
                locator.wait_for(state=str(data.get("state") or "visible"), timeout=15_000)
            elif action == "content":
                return {"content": page.content()[:200_000]}
            return {"action": action, "selector": selector}
        return _run(payload, context, act)
    return handler


def _git_simple(args: list[str], context: dict[str, Any]) -> dict[str, Any]:
    result = _run_git(context, args)
    return {"ok": result.returncode == 0, "exit_code": result.returncode, "output": result.stdout[-20000:], "error": result.stderr[-4000:]}


def _git_log(payload, context): return _git_simple(["log", "-n", str(max(1, min(int(payload.get("limit", 20)), 100))), "--oneline", "--decorate"], context)
def _git_branches(payload, context): return _git_simple(["branch", "--all", "--no-color"], context)
def _git_branch_create(payload, context): return _git_simple(["switch", "-c", str(payload.get("name") or "")], context)
def _git_checkout(payload, context): return _git_simple(["switch", str(payload.get("name") or "")], context)
def _git_pull(payload, context): return _git_simple(["pull", "--ff-only"], context)
def _git_merge(payload, context): return _git_simple(["merge", "--no-edit", str(payload.get("branch") or "")], context)
def _git_tag(payload, context): return _git_simple(["tag", str(payload.get("name") or "")], context)
def _git_reset(payload, context): return _git_simple(["reset", "--hard", str(payload.get("target") or "HEAD")], context)


def _gh(args: list[str], context: dict[str, Any]) -> dict[str, Any]:
    result = subprocess.run(["gh", *args], cwd=str(_workspace(context)), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, check=False, env={"PATH": __import__("os").environ.get("PATH", ""), "GH_PROMPT_DISABLED": "1"})
    if result.returncode:
        raise ValueError(result.stderr[-3000:] or "GitHub command failed")
    return {"ok": True, "output": result.stdout[-8000:]}


def _github_issue(payload, context):
    title = str(payload.get("title") or "").strip()[:200]; body = str(payload.get("body") or "")[:10000]
    if not title: raise ValueError("Issue title is required")
    return _gh(["issue", "create", "--title", title, "--body", body], context)


def _github_pr(payload, context):
    title = str(payload.get("title") or "").strip()[:200]; body = str(payload.get("body") or "")[:10000]
    if not title: raise ValueError("Pull request title is required")
    args = ["pr", "create", "--title", title, "--body", body]
    if payload.get("base"): args.extend(["--base", str(payload["base"])])
    return _gh(args, context)


def _website_list_versions(payload, context):
    from hermes_cli.web_routers.website_projects import _project_dir, _read_meta, _version_info
    project = _project_dir(str(payload.get("project_id") or "")); meta = _read_meta(project)
    return {"project_id": project.name, "versions": [_version_info(meta, str(v)) for v in meta.get("versions", [])]}


def _website_rollback(payload, context):
    from hermes_cli.web_routers.website_projects import _project_dir, _read_meta, _write_meta
    project = _project_dir(str(payload.get("project_id") or "")); meta = _read_meta(project); version = str(payload.get("version") or "")
    if version not in {str(v) for v in meta.get("versions", [])}: raise ValueError("Unknown website version")
    meta.update(active_version=version, last_change={"type": "rollback", "version": version})
    _write_meta(project, meta)
    return {"rolled_back": True, "version": version}


def _website_manifest(payload, context):
    from hermes_cli.web_routers.website_projects import _project_dir, _read_meta
    project = _project_dir(str(payload.get("project_id") or "")); return {"project_id": project.name, "manifest": _read_meta(project).get("project_manifest") or {}}


def _runtime_metadata(payload, context):
    value = payload.get("value")
    if not isinstance(value, (str, int, float, bool, type(None), dict, list)): raise ValueError("Metadata must be JSON serializable")
    return {"key": str(payload.get("key") or "")[:120], "value": value, "stored": True}


def _runtime_validate(payload, context):
    from hermes_cli.web_routers.website_contracts import verify_contract
    return verify_contract(str(payload.get("html") or ""), payload.get("contract") if isinstance(payload.get("contract"), dict) else {})


def register_extended_tools() -> None:
    specs = [
        ("files.list", "List workspace entries", "filesystem_read", False, True, _files_list), ("files.search", "Search workspace text", "filesystem_read", False, True, _files_search), ("files.mkdir", "Create workspace directory", "filesystem_write", True, True, _files_mkdir), ("files.copy", "Copy workspace file", "filesystem_write", True, True, _files_copy), ("files.move", "Move workspace path", "filesystem_write", True, False, _files_move), ("files.delete", "Delete workspace path", "filesystem_delete", True, False, _files_delete), ("files.stats", "Summarize workspace files", "filesystem_read", False, True, _files_stats),
        ("http.head", "Read HTTP headers", "network_read", False, True, _http_head), ("http.post", "Send HTTP POST", "network_write", True, False, _http_post), ("http.put", "Send HTTP PUT", "network_write", True, False, _http_put), ("http.delete", "Send HTTP DELETE", "network_write", True, False, _http_delete),
        ("browser.press", "Press a browser key", "browser_interaction", True, False, _browser_action("press")), ("browser.select_option", "Select a browser option", "browser_interaction", True, False, _browser_action("select")), ("browser.wait_for", "Wait for a browser element", "browser_read", False, True, _browser_action("wait")), ("browser.content", "Read rendered browser HTML", "browser_read", False, True, _browser_action("content")),
        ("git.log", "Read Git history", "git_read", False, True, _git_log), ("git.branches", "List Git branches", "git_read", False, True, _git_branches), ("git.branch_create", "Create Git branch", "git_write", True, False, _git_branch_create), ("git.checkout", "Switch Git branch", "git_write", True, False, _git_checkout), ("git.pull", "Fast-forward Git pull", "git_write", True, False, _git_pull), ("git.merge", "Merge Git branch", "git_write", True, False, _git_merge), ("git.tag", "Create Git tag", "git_write", True, False, _git_tag), ("git.reset", "Reset Git workspace", "git_destructive", True, False, _git_reset),
        ("github.issue_create", "Create GitHub issue", "github_write", True, False, _github_issue), ("github.pr_create", "Create GitHub pull request", "github_write", True, False, _github_pr),
        ("website.list_versions", "List Website Builder versions", "website_read", False, True, _website_list_versions), ("website.rollback", "Rollback Website Builder version", "website_write", True, False, _website_rollback), ("website.manifest", "Read Website Builder manifest", "website_read", False, True, _website_manifest), ("runtime.set_metadata", "Return structured task metadata", "task_state", False, True, _runtime_metadata), ("runtime.validate_contract", "Validate HTML against a contract", "website_verification", False, True, _runtime_validate),
    ]
    for name, description, capability, approval, idempotent, handler in specs:
        try: register_tool(ToolSpec(name, description, capability, approval, idempotent, handler))
        except ValueError: pass


__all__ = ["register_extended_tools"]
