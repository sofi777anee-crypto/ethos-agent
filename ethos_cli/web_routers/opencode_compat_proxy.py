"""Local OpenAI-compatible streaming adapter for providers without streaming support."""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen

UPSTREAM = os.environ["OPENCODE_UPSTREAM_BASE_URL"].rstrip("/")
API_KEY = os.environ["OPENCODE_UPSTREAM_API_KEY"]


def _sse(payload: dict) -> bytes:
    return ("data: " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n\n").encode()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self) -> None:  # noqa: N802
        if not self.path.endswith("/chat/completions"):
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length))
        body["stream"] = False
        request = Request(
            UPSTREAM + "/chat/completions",
            data=json.dumps(body).encode(),
            method="POST",
            headers={"Authorization": "Bearer " + API_KEY, "Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=120) as response:
                result = json.loads(response.read().decode())
        except Exception as exc:  # pragma: no cover - exercised through the subprocess
            self.send_error(502, str(exc))
            return
        if "error" in result:
            self.send_error(502, json.dumps(result["error"]))
            return
        choice = (result.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        base = {
            "id": result.get("id", "chatcmpl-opencode-proxy"),
            "object": "chat.completion.chunk",
            "created": result.get("created", 0),
            "model": result.get("model", body.get("model", "unknown")),
        }
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(_sse({**base, "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}]}))
        delta = {key: message[key] for key in ("content", "tool_calls") if message.get(key) is not None}
        if delta:
            self.wfile.write(_sse({**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]}))
        self.wfile.write(_sse({**base, "choices": [{"index": 0, "delta": {}, "finish_reason": choice.get("finish_reason", "stop")}], "usage": result.get("usage")}))
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()

    def log_message(self, *_args: object) -> None:
        return


def serve() -> None:
    port = int(os.environ.get("OPENCODE_PROXY_PORT", "8765"))
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    serve()
