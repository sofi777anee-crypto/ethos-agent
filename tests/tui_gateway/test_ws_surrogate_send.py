"""Lone UTF-16 surrogates must not tear down the Desktop WebSocket (#97288)."""

from __future__ import annotations

import asyncio

from tui_gateway.ws import (
    WSTransport,
    _adapt_inbound_request,
    _adapt_outbound_frame,
    _sanitize_ws_text,
)


LONE_SURROGATE = "\ud83d"


def test_sanitize_ws_text_makes_utf8_encodable() -> None:
    dirty = f"gateway.ready {LONE_SURROGATE} payload"
    out = _sanitize_ws_text(dirty)
    out.encode("utf-8")
    assert LONE_SURROGATE not in out


def test_sanitize_ws_text_leaves_valid_text_unchanged() -> None:
    clean = '{"type":"gateway.ready","ok":true}'
    assert _sanitize_ws_text(clean) is clean or _sanitize_ws_text(clean) == clean


class _FakeWS:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.raise_on: str | None = None

    async def send_text(self, line: str) -> None:
        line.encode("utf-8")
        if self.raise_on is not None and self.raise_on in line:
            raise UnicodeEncodeError("utf-8", line, 0, 1, "surrogates not allowed")
        self.sent.append(line)


def test_safe_send_sanitizes_surrogate_and_keeps_connection() -> None:
    async def _run() -> None:
        loop = asyncio.get_running_loop()
        ws = _FakeWS()
        transport = WSTransport(ws, loop, peer="127.0.0.1:1")
        dirty = f'{{"type":"gateway.ready","x":"{LONE_SURROGATE}"}}'
        await transport._safe_send_many(["first", dirty, "third"])
        assert transport.closed is False
        assert ws.sent[0] == "first"
        assert ws.sent[-1] == "third"
        assert LONE_SURROGATE not in "".join(ws.sent)
        assert len(ws.sent) == 3

    asyncio.run(_run())


def test_unicode_encode_error_does_not_close_socket() -> None:
    async def _run() -> None:
        loop = asyncio.get_running_loop()
        ws = _FakeWS()
        ws.raise_on = "BOOM"
        transport = WSTransport(ws, loop, peer="127.0.0.1:1")
        await transport._safe_send_many(["ok-a", "BOOM-frame", "ok-b"])
        assert transport.closed is False
        assert ws.sent == ["ok-a", "ok-b"]

    asyncio.run(_run())


def test_manus_wire_mode_maps_streaming_chat_event() -> None:
    frame = {
        "jsonrpc": "2.0",
        "method": "event",
        "params": {"type": "message.delta", "payload": {"session_id": "s1", "text": "hi"}},
    }
    mapped = _adapt_outbound_frame(frame, "ethos-manus-v1")
    assert mapped["params"]["type"] == "chatDelta"
    assert mapped["params"]["sourceType"] == "message.delta"
    assert mapped["params"]["payload"]["sessionId"] == "s1"
    assert mapped["params"]["payload"]["text"] == "hi"


def test_manus_wire_mode_preserves_interim_assistant_opening() -> None:
    frame = {
        "jsonrpc": "2.0",
        "method": "event",
        "params": {
            "type": "message.interim",
            "payload": {"text": "سأراجع الملف الآن.", "already_streamed": True},
        },
    }
    mapped = _adapt_outbound_frame(frame, "ethos-manus-v1")

    assert mapped["params"]["type"] == "assistantOpening"
    assert mapped["params"]["sourceType"] == "message.interim"
    assert mapped["params"]["payload"]["text"] == "سأراجع الملف الآن."
    assert mapped["params"]["payload"]["already_streamed"] is True


def test_manus_wire_mode_does_not_change_rpc_responses_or_default_events() -> None:
    response = {"jsonrpc": "2.0", "result": {"ok": True}, "id": 7}
    event = {"jsonrpc": "2.0", "method": "event", "params": {"type": "gateway.ready"}}
    assert _adapt_outbound_frame(response, "ethos-manus-v1") is response
    assert _adapt_outbound_frame(event, "ethos-manus-v1") is event
    assert _adapt_outbound_frame(event, None) is event


def test_manus_wire_mode_routes_send_message_to_prompt_submit() -> None:
    request = {
        "jsonrpc": "2.0",
        "id": "mobile-1",
        "method": "sendMessage",
        "params": {"sessionId": "s1", "message": "hello Ethos"},
    }
    mapped = _adapt_inbound_request(request, "ethos-manus-v1")
    assert mapped["method"] == "prompt.submit"
    assert mapped["params"] == {
        "sessionId": "s1",
        "message": "hello Ethos",
        "session_id": "s1",
        "text": "hello Ethos",
        "surface": "mobile",
    }


def test_default_wire_does_not_rewrite_mobile_aliases() -> None:
    request = {"id": 1, "method": "sendMessage", "params": {"message": "hi"}}
    assert _adapt_inbound_request(request, None) is request
