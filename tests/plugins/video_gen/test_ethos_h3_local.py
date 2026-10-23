"""Tests for the local Ethos H3 video provider."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import plugins.video_gen.ethos_h3_local as ethos_h3


def test_identity_capabilities_and_local_defaults(monkeypatch):
    monkeypatch.delenv("ETHOS_H3_BASE_URL", raising=False)
    provider = ethos_h3.EthosH3LocalProvider()
    assert provider.name == "ethos_motion_local"
    assert provider.display_name == "Ethos Motion"
    assert provider.list_models()[0]["id"] == "em-v1"
    assert provider.get_setup_schema()["name"] == "Ethos Motion (EM v1)"
    assert provider.capabilities()["supports_audio"] is True
    assert provider.capabilities()["resolutions"] == ["768p"]


def test_generate_text_to_video_polls_and_saves(monkeypatch, tmp_path):
    monkeypatch.setenv("ETHOS_H3_BASE_URL", "http://127.0.0.1:30010/v1")
    monkeypatch.setenv("ETHOS_H3_POLL_INTERVAL", "0.001")
    captured = {}

    class Response:
        def __init__(self, payload=None, content=b""):
            self._payload = payload or {}
            self.content = content
            self.ok = True

        def json(self):
            return self._payload

        def raise_for_status(self):
            return None

    def post(url, **kwargs):
        captured["post_url"] = url
        captured["payload"] = kwargs["json"]
        return Response({"id": "job-1"})

    def get(url, **kwargs):
        captured.setdefault("get_urls", []).append(url)
        if url.endswith("/job-1"):
            return Response({"status": "completed"})
        return Response(content=b"fake-mp4")

    saved = tmp_path / "ethos-h3.mp4"
    with patch.object(ethos_h3.requests, "post", post), patch.object(ethos_h3.requests, "get", get), patch.object(ethos_h3, "save_bytes_video", return_value=Path(saved)):
        result = ethos_h3.EthosH3LocalProvider().generate(
            "a cinematic sunrise", duration=5, aspect_ratio="16:9", resolution="768p", seed=42
        )

    assert result["success"] is True
    assert result["provider"] == "ethos_motion_local"
    assert result["display_name"] == "Ethos Motion v1"
    assert captured["post_url"].endswith("/videos")
    assert captured["payload"]["model"] == "MiniMaxAI/MiniMax-H3"
    assert captured["payload"]["task"] == "t2va"
    assert captured["payload"]["target"]["short_edge"] == 768
    assert captured["payload"]["seed"] == 42


def test_generate_image_to_video_uses_server_readable_file_uri(monkeypatch):
    monkeypatch.setenv("ETHOS_H3_POLL_INTERVAL", "0.001")
    class Response:
        ok = True
        content = b"x"
        def json(self):
            return {"id": "job-2"} if self._create else {"status": "completed"}
        def raise_for_status(self):
            return None
        def __init__(self, create=False):
            self._create = create

    requests = ethos_h3.requests
    with patch.object(requests, "post", return_value=Response(create=True)) as post, \
         patch.object(requests, "get", side_effect=[Response(), Response(), Response()]), \
         patch.object(ethos_h3, "save_bytes_video", return_value=Path("/tmp/eh3.mp4")):
        result = ethos_h3.EthosH3LocalProvider().generate("animate this", image_url="/tmp/frame.png")

    assert result["success"] is True
    payload = post.call_args.kwargs["json"]
    assert payload["task"] == "fl2va"
    assert payload["conditions"][0]["uri"] == "file:///tmp/frame.png"
    assert payload["conditions"][0]["frame_index"] == 0


def test_generate_reports_runtime_required_when_server_is_missing(monkeypatch):
    class Response:
        ok = False

    with patch.object(ethos_h3.requests, "get", return_value=Response()):
        result = ethos_h3.EthosH3LocalProvider().generate("a short motion test")

    assert result["success"] is False
    assert result["error_type"] == "runtime_required"
    assert result["provider"] == "ethos_motion_local"
