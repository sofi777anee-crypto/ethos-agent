from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from hermes_cli.web_routers import browser_adapter
from hermes_cli.web_routers.tool_registry import execute_tool


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        body = b"""<!doctype html><html><head><title>Hermes Test</title></head><body><h1>Browser test</h1><input id='name'><button id='go' onclick=\"document.querySelector('#out').textContent='clicked'\">Go</button><div id='out'>ready</div></body></html>"""
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        return


def test_browser_adapter_supports_interactive_actions_and_evidence(tmp_path, monkeypatch):
    monkeypatch.setattr(browser_adapter, "get_hermes_home", lambda: tmp_path)
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    context = {"task_id": "browser-task", "allow_local": True}
    url = f"http://127.0.0.1:{server.server_port}/"
    try:
        opened = execute_tool("browser.open", {"url": url}, context, approved=False)
        assert opened["title"] == "Hermes Test"
        assert "Browser test" in execute_tool("browser.read", {"url": url, "selector": "h1"}, context, approved=False)["content"]
        with pytest.raises(PermissionError):
            execute_tool("browser.fill", {"url": url, "selector": "#name", "value": "Ada"}, context, approved=False)
        assert execute_tool("browser.fill", {"url": url, "selector": "#name", "value": "Ada"}, context, approved=True)["filled"] == "#name"
        clicked = execute_tool("browser.click", {"url": url, "selector": "#go"}, context, approved=True)
        assert "clicked" in clicked["text"]
        screenshot = execute_tool("browser.screenshot", {"url": url, "path": "browser-artifacts/test.png"}, context, approved=False)
        assert screenshot["bytes"] > 0
    finally:
        server.shutdown()
        thread.join(timeout=2)
