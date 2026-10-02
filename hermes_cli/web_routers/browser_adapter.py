"""Interactive Chromium adapter for approved web tasks.

Each action uses a short-lived Playwright context and persists only the browser
storage state for the task. This keeps the adapter restart-safe while avoiding
a permanently running browser process in the web server.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Callable

from hermes_cli.config import get_hermes_home
from hermes_cli.web_routers.tool_registry import ToolSpec, register_tool

_MAX_TEXT = 20_000
_MAX_INPUT = 10_000
_TIMEOUT_MS = 15_000


class BrowserInputError(ValueError):
    pass


def _workspace(context: dict[str, Any]) -> Path:
    root = (get_hermes_home() / "task-workspaces").resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    task_id = str(context.get("task_id") or "unknown")
    target = (root / task_id).resolve()
    if target != root and root not in target.parents:
        raise BrowserInputError("Invalid task workspace")
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    return target


def _state_path(context: dict[str, Any]) -> Path:
    path = _workspace(context) / "browser-artifacts" / "storage-state.json"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def _url(value: Any, context: dict[str, Any]) -> str:
    url = str(value or "").strip()
    if not re.match(r"^https?://", url, flags=re.IGNORECASE):
        raise BrowserInputError("Browser adapter accepts only http(s) URLs")
    parsed_host = url.split("/", 3)[2].split(":", 1)[0].lower().rstrip(".")
    local = parsed_host in {"localhost", "127.0.0.1", "::1"}
    if local and not bool(context.get("allow_local")):
        raise BrowserInputError("Local browser targets require allow_local")
    if not local:
        from hermes_cli.web_routers.real_tools import _validate_url
        _validate_url(url)
    return url


def _result(page: Any) -> dict[str, Any]:
    text = page.locator("body").inner_text(timeout=_TIMEOUT_MS)[:_MAX_TEXT]
    return {"url": page.url, "title": page.title()[:300], "text": text, "text_bytes": len(text.encode("utf-8"))}


def _run(payload: dict[str, Any], context: dict[str, Any], action: Callable[[Any, Any], dict[str, Any]]) -> dict[str, Any]:
    url = _url(payload.get("url"), context)
    try:
        from playwright.sync_api import sync_playwright
        from hermes_cli.web_routers.website_browser_verifier import _chromium_binary
    except ImportError as exc:
        raise BrowserInputError("Playwright is not installed") from exc
    executable = os.getenv("HERMES_CHROMIUM_BIN") or _chromium_binary()
    if not executable:
        raise BrowserInputError("Chromium is not available")
    state = _state_path(context)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, executable_path=executable, args=["--no-sandbox", "--disable-dev-shm-usage"])
        browser_context = browser.new_context(storage_state=str(state) if state.is_file() else None, viewport={"width": 1440, "height": 900})
        page = browser_context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=_TIMEOUT_MS)
            result = action(page, {**payload, "_task_id": context.get("task_id")})
            browser_context.storage_state(path=str(state))
            return {**_result(page), **result, "session_state": str(state.relative_to(_workspace(context)))}
        finally:
            browser_context.close()
            browser.close()


def _open(page: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return {"opened": True}


def _read(page: Any, payload: dict[str, Any]) -> dict[str, Any]:
    selector = str(payload.get("selector") or "body").strip()
    if len(selector) > 500 or "\x00" in selector:
        raise BrowserInputError("Invalid selector")
    locator = page.locator(selector).first
    return {"selector": selector, "content": locator.inner_text(timeout=_TIMEOUT_MS)[:_MAX_TEXT]}


def _click(page: Any, payload: dict[str, Any]) -> dict[str, Any]:
    selector = str(payload.get("selector") or "").strip()
    if not selector or len(selector) > 500 or "\x00" in selector:
        raise BrowserInputError("A valid selector is required")
    page.locator(selector).first.click(timeout=_TIMEOUT_MS)
    page.wait_for_load_state("domcontentloaded", timeout=3000)
    return {"clicked": selector}


def _fill(page: Any, payload: dict[str, Any]) -> dict[str, Any]:
    selector = str(payload.get("selector") or "").strip()
    value = payload.get("value")
    if not selector or len(selector) > 500 or "\x00" in selector:
        raise BrowserInputError("A valid selector is required")
    if not isinstance(value, str) or len(value) > _MAX_INPUT:
        raise BrowserInputError("Input value must be text up to 10,000 characters")
    page.locator(selector).first.fill(value, timeout=_TIMEOUT_MS)
    return {"filled": selector, "value_length": len(value)}


def _screenshot(page: Any, payload: dict[str, Any]) -> dict[str, Any]:
    target = str(payload.get("path") or "browser-artifacts/page.png").replace("\\", "/").strip("/")
    if not target.endswith((".png", ".jpg", ".jpeg")) or ".." in target.split("/"):
        raise BrowserInputError("Screenshot path must remain inside the workspace")
    workspace = _workspace({"task_id": payload.get("_task_id") or "unknown"})
    output = (workspace / target).resolve()
    if workspace not in output.parents:
        raise BrowserInputError("Screenshot path escapes workspace")
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    page.screenshot(path=str(output), full_page=bool(payload.get("full_page")))
    return {"screenshot": str(output.relative_to(workspace)), "bytes": output.stat().st_size}


def _open_tool(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    return _run(payload, context, _open)


def _read_tool(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    return _run(payload, context, _read)


def _click_tool(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    return _run(payload, context, _click)


def _fill_tool(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    return _run(payload, context, _fill)


def _screenshot_tool(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    return _run(payload, context, _screenshot)


def register_browser_tools() -> None:
    specs = [
        ToolSpec("browser.open", "Open a page in an isolated Chromium task session.", "browser_navigation", False, True, _open_tool),
        ToolSpec("browser.read", "Read rendered DOM text after JavaScript execution.", "browser_read", False, True, _read_tool),
        ToolSpec("browser.screenshot", "Capture a rendered page screenshot as task evidence.", "browser_evidence", False, True, _screenshot_tool),
        ToolSpec("browser.fill", "Fill a form control in the task browser session.", "browser_interaction", True, False, _fill_tool),
        ToolSpec("browser.click", "Click a selector in the task browser session.", "browser_interaction", True, False, _click_tool),
    ]
    for spec in specs:
        try:
            register_tool(spec)
        except ValueError:
            pass


__all__ = ["BrowserInputError", "register_browser_tools"]
