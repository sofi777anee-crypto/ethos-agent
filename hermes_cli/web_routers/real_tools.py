"""Bounded real-world tools for the web Tool Registry.

Every handler is deliberately non-shelling, size-bounded, timeout-bounded, and
workspace-scoped where it can mutate files. Mutating tools are marked as
approval-required in the registry.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from hermes_cli.config import get_hermes_home
from hermes_cli.web_routers.tool_registry import ToolSpec, register_tool

_MAX_FILE_BYTES = 1 * 1024 * 1024
_MAX_RESPONSE_BYTES = 2 * 1024 * 1024
_COMMAND_TIMEOUT = 30


class ToolInputError(ValueError):
    pass


class _TitleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_title = False
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "title":
            self.in_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self.in_title = False

    def handle_data(self, data: str) -> None:
        value = " ".join(data.split())
        if not value:
            return
        if self.in_title:
            self.title_parts.append(value)
        self.text_parts.append(value)


def _workspace(context: dict[str, Any]) -> Path:
    candidate = Path(str(context.get("workspace") or get_hermes_home() / "task-workspaces" / str(context.get("task_id") or "unknown"))).expanduser().resolve()
    root = (get_hermes_home() / "task-workspaces").resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root != candidate and root not in candidate.parents:
        raise ToolInputError("Workspace must remain inside the task-workspaces root")
    candidate.mkdir(mode=0o700, parents=True, exist_ok=True)
    return candidate


def _safe_relative_path(value: Any) -> str:
    relative = str(value or "").replace("\\", "/").strip("/")
    if not relative or relative.startswith(".") or ".." in relative.split("/"):
        raise ToolInputError("Path must be a non-hidden relative workspace path")
    if any(char in relative for char in ("\x00", "\n", "\r")):
        raise ToolInputError("Invalid path characters")
    return relative


def _safe_path(context: dict[str, Any], value: Any) -> Path:
    workspace = _workspace(context)
    relative = _safe_relative_path(value)
    target = (workspace / relative).resolve()
    if target != workspace and workspace not in target.parents:
        raise ToolInputError("Path escapes the workspace")
    for parent in target.parents:
        if parent == workspace:
            break
        if parent.is_symlink():
            raise ToolInputError("Symlinked workspace paths are not allowed")
    if target.is_symlink():
        raise ToolInputError("Symlinked files are not allowed")
    return target


def _file_read(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    target = _safe_path(context, payload.get("path"))
    if not target.is_file():
        raise ToolInputError("File does not exist")
    if target.stat().st_size > _MAX_FILE_BYTES:
        raise ToolInputError("File exceeds the 1 MiB read limit")
    return {"path": str(target.relative_to(_workspace(context))), "content": target.read_text(encoding="utf-8"), "bytes": target.stat().st_size}


def _file_write(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    target = _safe_path(context, payload.get("path"))
    content = payload.get("content")
    if not isinstance(content, str):
        raise ToolInputError("File content must be text")
    encoded = content.encode("utf-8")
    if len(encoded) > _MAX_FILE_BYTES:
        raise ToolInputError("File exceeds the 1 MiB write limit")
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    target.write_bytes(encoded)
    return {"path": str(target.relative_to(_workspace(context))), "bytes": len(encoded), "written": True}


def _validate_url(value: Any) -> str:
    url = str(value or "").strip()
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise ToolInputError("Only credential-free http(s) URLs are allowed")
    host = parsed.hostname.lower().rstrip(".")
    if host in {"localhost", "localhost.localdomain"}:
        raise ToolInputError("Localhost requests are not allowed")
    try:
        addresses = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            addresses = [ipaddress.ip_address(item[4][0]) for item in socket.getaddrinfo(host, None)]
        except socket.gaierror as exc:
            raise ToolInputError("Unable to resolve URL host") from exc
    if any(address.is_private or address.is_loopback or address.is_link_local or address.is_reserved for address in addresses):
        raise ToolInputError("Private or local network targets are not allowed")
    return url


def _http_get(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    url = _validate_url(payload.get("url"))
    request = urllib.request.Request(url, headers={"User-Agent": "Hermes-Agent-Tool/1.0", "Accept": "text/html,application/json,text/plain;q=0.9"}, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            data = response.read(_MAX_RESPONSE_BYTES + 1)
            if len(data) > _MAX_RESPONSE_BYTES:
                raise ToolInputError("HTTP response exceeds the 2 MiB limit")
            content_type = response.headers.get_content_type()
            return {"url": response.geturl(), "status": response.status, "content_type": content_type, "body": data.decode("utf-8", errors="replace"), "bytes": len(data)}
    except urllib.error.URLError as exc:
        raise ToolInputError(f"HTTP request failed: {exc.reason}") from exc


def _browser_fetch(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    result = _http_get(payload, context)
    parser = _TitleTextParser()
    parser.feed(result["body"])
    return {**result, "title": " ".join(parser.title_parts)[:300], "text": " ".join(parser.text_parts)[:12000]}


def _run_git(context: dict[str, Any], args: list[str]) -> subprocess.CompletedProcess[str]:
    workspace = _workspace(context)
    return subprocess.run(["git", "-C", str(workspace), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=_COMMAND_TIMEOUT, check=False, env={"PATH": os.environ.get("PATH", ""), "GIT_TERMINAL_PROMPT": "0"})


def _git_status(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    result = _run_git(context, ["status", "--short", "--branch"])
    return {"ok": result.returncode == 0, "exit_code": result.returncode, "output": result.stdout[-20000:], "error": result.stderr[-4000:]}


def _git_diff(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    args = ["diff", "--no-ext-diff", "--binary"]
    if payload.get("path"):
        args.extend(["--", _safe_relative_path(payload["path"])])
    result = _run_git(context, args)
    return {"ok": result.returncode == 0, "exit_code": result.returncode, "diff": result.stdout[-50000:], "error": result.stderr[-4000:]}


def _git_commit(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    paths = [_safe_relative_path(item) for item in (payload.get("paths") or [])]
    if not paths:
        raise ToolInputError("git.commit requires at least one relative path")
    message = str(payload.get("message") or "Hermes task change").strip()
    if not message or len(message) > 200:
        raise ToolInputError("Commit message must contain 1-200 characters")
    add = _run_git(context, ["add", "--", *paths])
    if add.returncode:
        raise ToolInputError(add.stderr[-2000:] or "git add failed")
    commit = _run_git(context, ["commit", "-m", message])
    if commit.returncode:
        raise ToolInputError(commit.stderr[-2000:] or "git commit failed")
    return {"committed": True, "output": commit.stdout[-4000:]}


def _git_push(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    remote = str(payload.get("remote") or "origin")
    branch = str(payload.get("branch") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9._/-]{1,120}", remote):
        raise ToolInputError("Invalid git remote")
    args = ["push", remote]
    if branch:
        if not re.fullmatch(r"[A-Za-z0-9._/-]{1,120}", branch):
            raise ToolInputError("Invalid git branch")
        args.append(branch)
    result = _run_git(context, args)
    if result.returncode:
        raise ToolInputError(result.stderr[-4000:] or "git push failed")
    return {"pushed": True, "output": result.stdout[-4000:]}


def register_real_tools() -> None:
    specs = [
        ToolSpec("files.read", "Read a UTF-8 file inside the task workspace.", "filesystem_read", False, True, _file_read),
        ToolSpec("files.write", "Write a bounded UTF-8 file inside the task workspace.", "filesystem_write", True, True, _file_write),
        ToolSpec("browser.fetch", "Fetch a public web page and extract title/text.", "browser_navigation", False, True, _browser_fetch),
        ToolSpec("http.get", "Fetch a public HTTP(S) resource with bounded response size.", "network_read", False, True, _http_get),
        ToolSpec("git.status", "Inspect Git status inside the task workspace.", "git_read", False, True, _git_status),
        ToolSpec("git.diff", "Inspect a bounded Git diff inside the task workspace.", "git_read", False, True, _git_diff),
        ToolSpec("git.commit", "Stage selected workspace paths and create a Git commit.", "git_write", True, False, _git_commit),
        ToolSpec("git.push", "Push the configured Git remote and branch.", "git_publish", True, False, _git_push),
    ]
    for spec in specs:
        try:
            register_tool(spec)
        except ValueError:
            pass
    from hermes_cli.web_routers.browser_adapter import register_browser_tools
    from hermes_cli.web_routers.website_tools import register_website_tools
    from hermes_cli.web_routers.extended_tools import register_extended_tools
    from hermes_cli.web_routers.more_tools import register_more_tools
    from hermes_cli.web_routers.ops_tools import register_ops_tools

    register_browser_tools()
    register_website_tools()
    register_extended_tools()
    register_more_tools()
    register_ops_tools()


__all__ = ["ToolInputError", "register_real_tools"]
