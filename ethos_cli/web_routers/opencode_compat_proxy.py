"""Local metered OpenAI-compatible streaming adapter used by Website Builder."""
from __future__ import annotations

import json
import os
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.request import Request, urlopen

UPSTREAM = os.environ["OPENCODE_UPSTREAM_BASE_URL"].rstrip("/")
API_KEY = os.environ["OPENCODE_UPSTREAM_API_KEY"]
SUBJECT_ID = str(os.environ.get("OPENCODE_SUBSCRIPTION_SUBJECT_ID", "")).strip()
SUBSCRIPTION_HOME = str(os.environ.get("OPENCODE_SUBSCRIPTION_HOME", "")).strip()
SESSION_ID = str(os.environ.get("OPENCODE_SUBSCRIPTION_SESSION_ID", "website-generation")).strip()
METER_PROVIDER = str(os.environ.get("OPENCODE_METER_PROVIDER", "openai-api")).strip()
METER_FEATURE = str(os.environ.get("OPENCODE_METER_FEATURE", "website_creation")).strip()


def _sse(payload: dict) -> bytes:
    return ("data: " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n\n").encode()


def _estimated_prompt_tokens(body: dict) -> int:
    """Conservative character-based reservation estimate for OpenAI-compatible messages."""
    messages = body.get("messages", body)
    serialized = json.dumps(messages, ensure_ascii=False, separators=(",", ":"), default=str)
    return max(1, (len(serialized) + 1) // 2)


def _prepare_meter_agent(body: dict):
    """Build server-owned credit context, verify current website entitlement, and reserve cost."""
    if not SUBJECT_ID or not SUBSCRIPTION_HOME:
        return None, "Verified subscription context is missing; provider request blocked.", 403
    try:
        from ethos_cli.subscription_store import CREDIT_PLANS, PLANS, get_state
        home = Path(SUBSCRIPTION_HOME).resolve()
        state = get_state(home, SUBJECT_ID)
        plan = PLANS.get(state.plan) or {}
        if state.status not in {"active", "trialing"} or METER_FEATURE not in plan.get("features", ()):
            return None, f"{METER_FEATURE} subscription feature required.", 403
        model = str(body.get("model") or "").strip()
        if not model:
            return None, "Provider request is missing a model identifier.", 400
        output_tokens = body.get("max_completion_tokens") or body.get("max_tokens") or 4096
        agent = SimpleNamespace(
            _ethos_subscription_subject_id=SUBJECT_ID,
            _ethos_subscription_home=str(home),
            _ethos_subscription_plan=state.plan,
            _credential_source="platform",
            provider=METER_PROVIDER,
            model=model,
            base_url=UPSTREAM,
            api_key=API_KEY,
            api_mode="chat_completions",
            max_tokens=output_tokens,
            session_id=SESSION_ID,
        )
        if state.plan in CREDIT_PLANS:
            from agent.subscription_meter import reserve_before_model_call
            block = reserve_before_model_call(agent, _estimated_prompt_tokens(body))
            if block:
                return None, block, 429
        return agent, None, None
    except Exception:
        return None, "Ethos could not verify or reserve website-generation credits; provider request blocked.", 503


def _release_meter_reservation(agent) -> None:
    if agent is None:
        return
    try:
        from agent.subscription_meter import release_pending_reservation
        release_pending_reservation(agent)
    except Exception:
        return


def _settle_meter_response(agent, result: dict) -> bool:
    if agent is None:
        return True
    try:
        from agent.subscription_meter import record_response_cost
        return record_response_cost(
            agent,
            result,
            event_id=f"website:{SESSION_ID}:{uuid.uuid4().hex}",
            turn_id=SESSION_ID,
        )
    except Exception:
        _release_meter_reservation(agent)
        return False


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self) -> None:  # noqa: N802
        if not self.path.endswith("/chat/completions"):
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("request body must be a JSON object")
        except Exception:
            self.send_error(400, "Invalid JSON request")
            return

        meter_agent, meter_error, meter_status = _prepare_meter_agent(body)
        if meter_error:
            self.send_error(meter_status or 503, meter_error)
            return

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
            if not isinstance(result, dict):
                raise ValueError("invalid provider response")
        except Exception:  # pragma: no cover - exercised through the subprocess
            _release_meter_reservation(meter_agent)
            self.send_error(502, "Upstream model request failed")
            return
        if "error" in result:
            _release_meter_reservation(meter_agent)
            self.send_error(502, "Upstream model request failed")
            return
        if not _settle_meter_response(meter_agent, result):
            self.send_error(503, "Ethos could not persist provider usage; response withheld")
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
