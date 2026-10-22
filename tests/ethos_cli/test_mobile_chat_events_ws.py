"""End-to-end wire tests for the mobile chat event channel."""

from __future__ import annotations

import json

import pytest


@pytest.fixture
def mobile_ws_client(monkeypatch, _isolate_ethos_home):
    from starlette.testclient import TestClient
    import ethos_cli.web_server as web_server

    monkeypatch.setattr(web_server, "_DASHBOARD_EMBEDDED_CHAT_ENABLED", True)
    monkeypatch.setattr(web_server.app.state, "auth_required", False, raising=False)
    client = TestClient(web_server.app)
    yield client, web_server._SESSION_TOKEN
    client.close()


def test_mobile_channel_sends_prompt_and_receives_agent_events(mobile_ws_client, monkeypatch):
    client, token = mobile_ws_client
    import tui_gateway.server as gateway_server

    seen: list[dict] = []

    def fake_dispatch(request, transport):
        seen.append(request)
        assert request["method"] == "prompt.submit"
        assert request["params"]["session_id"] == "mobile-session"
        assert request["params"]["text"] == "ابدأ الاختبار"
        for event_type, payload in (
            ("message.start", {"session_id": "mobile-session"}),
            ("message.delta", {"session_id": "mobile-session", "text": "تم التنفيذ"}),
            ("message.complete", {"session_id": "mobile-session", "text": "تم التنفيذ"}),
        ):
            assert transport.write({
                "jsonrpc": "2.0",
                "method": "event",
                "params": {"type": event_type, "payload": payload},
            })
        return {"jsonrpc": "2.0", "id": request["id"], "result": {"status": "streaming"}}

    monkeypatch.setattr(gateway_server, "dispatch", fake_dispatch)
    monkeypatch.setattr(gateway_server, "resolve_skin", lambda: {})
    monkeypatch.setattr(gateway_server, "_ensure_skin_watcher", lambda: None)
    monkeypatch.setattr(gateway_server, "register_live_transport", lambda _transport: None)
    monkeypatch.setattr(gateway_server, "unregister_live_transport", lambda _transport: None)
    monkeypatch.setattr(gateway_server, "_start_backend_heartbeat_refresher", lambda: None)
    monkeypatch.setattr(gateway_server, "_schedule_startup_orphan_sweep", lambda: None)
    monkeypatch.setattr(gateway_server, "_release_wake_for_transport", lambda _transport: None)
    monkeypatch.setattr(gateway_server, "_close_sessions_for_transport", lambda *_a, **_k: (0, 0))

    with client.websocket_connect(f"/api/chat/events?token={token}") as ws:
        ready = ws.receive_json()
        assert ready["params"]["type"] == "gateway.ready"

        ws.send_text(json.dumps({
            "jsonrpc": "2.0",
            "id": "mobile-1",
            "method": "sendMessage",
            "params": {"sessionId": "mobile-session", "message": "ابدأ الاختبار"},
        }))

        frames = [ws.receive_json() for _ in range(4)]

    assert [frame["params"]["type"] for frame in frames[:3]] == [
        "assistantTyping", "chatDelta", "sessionNewMessage"
    ]
    assert frames[1]["params"]["payload"]["sessionId"] == "mobile-session"
    assert frames[1]["params"]["payload"]["text"] == "تم التنفيذ"
    assert frames[3]["result"]["status"] == "streaming"
    assert len(seen) == 1


def test_mobile_channel_rejects_invalid_token(mobile_ws_client):
    client, _token = mobile_ws_client
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect("/api/chat/events?token=not-a-valid-token"):
            pass
    assert exc.value.code == 4401
