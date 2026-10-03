from __future__ import annotations

import asyncio
import os

import httpx
import uvicorn
from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse, StreamingResponse

from .config import AdapterConfig
from .mappings import rewrite_path
from .observed_routes import OBSERVED_MANUS_ROUTES
from .server import create_app


async def _start(app: FastAPI, port: int) -> tuple[uvicorn.Server, asyncio.Task]:
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    task = asyncio.create_task(server.serve())
    await asyncio.sleep(0.35)
    return server, task


def _fake_hermes() -> FastAPI:
    app = FastAPI()

    @app.post("/echo")
    async def echo(payload: dict) -> JSONResponse:
        return JSONResponse({"received": payload, "source": "fake-hermes"})

    @app.post("/v1/runs")
    async def runs(payload: dict) -> JSONResponse:
        return JSONResponse({"mapped": True, "received": payload})

    @app.post("/v1/artifacts/upload")
    async def upload(request: Request, x_artifact_filename: str | None = Header(default=None)) -> JSONResponse:
        return JSONResponse({"artifact_id": "artifact-1", "download_path": "/v1/artifacts/download/artifact-1", "filename": x_artifact_filename, "bytes": len(await request.body())})

    @app.get("/api/sessions/{session_id}/messages")
    async def messages(session_id: str) -> JSONResponse:
        return JSONResponse({"object": "list", "session_id": session_id, "data": [{"id": "m-1", "role": "assistant", "content": "hello"}]})

    @app.delete("/api/sessions/{session_id}")
    async def delete(session_id: str) -> JSONResponse:
        return JSONResponse({"deleted": True, "id": session_id})

    @app.get("/events")
    async def events() -> StreamingResponse:
        async def stream():
            yield b"event: message.delta\ndata: {\"delta\":\"hello\"}\n\n"
            yield b"event: response.completed\ndata: {}\n\n"
        return StreamingResponse(stream(), media_type="text/event-stream")

    return app


async def run() -> None:
    os.environ["ETHOS_HERMES_URL"] = "http://127.0.0.1:9886"
    os.environ["ETHOS_ENABLE_CANDIDATE_MAPPINGS"] = "1"
    os.environ["ETHOS_ENABLE_CONTRACT_ADAPTERS"] = "0"
    os.environ.pop("ETHOS_ACCESS_TOKEN", None)
    cfg = AdapterConfig.from_env()
    fake_server, fake_task = await _start(_fake_hermes(), 9886)
    proxy_server, proxy_task = await _start(create_app(cfg), 9887)
    os.environ["ETHOS_ENABLE_CONTRACT_ADAPTERS"] = "1"
    upload_server, upload_task = await _start(create_app(AdapterConfig.from_env()), 9889)
    os.environ["ETHOS_ACCESS_TOKEN"] = "secret"
    auth_server, auth_task = await _start(create_app(AdapterConfig.from_env()), 9888)
    os.environ["ETHOS_HERMES_URL"] = "http://127.0.0.1:9999"
    os.environ["ETHOS_ENABLE_CONTRACT_ADAPTERS"] = "0"
    os.environ.pop("ETHOS_ACCESS_TOKEN", None)
    failure_server, failure_task = await _start(create_app(AdapterConfig.from_env()), 9891)
    try:
        async with httpx.AsyncClient(base_url="http://127.0.0.1:9887", timeout=5) as client:
            response = await client.post("/echo", json={"message": "hello"})
            response.raise_for_status()
            assert response.json() == {"received": {"message": "hello"}, "source": "fake-hermes"}

            mapped = await client.post("/api/runs", json={"input": "hello"})
            mapped.raise_for_status()
            assert mapped.json() == {"mapped": True, "received": {"input": "hello"}}

            task = await client.post("/api/tasks", json={"input": "task"}, headers={"X-Manus-Session-Id": "session-1"})
            task.raise_for_status()
            assert task.json() == {"mapped": True, "received": {"input": "task"}}

            upload = await client.post("/api/upload", json={"name": "a.txt"}, headers={"X-Manus-Session-Id": "session-1"})
            upload.raise_for_status()
            assert upload.json()["artifact_id"] == "artifact-1"
            assert upload.json()["bytes"] > 0

            events = await client.get("/events")
            events.raise_for_status()
            assert events.headers["content-type"].startswith("text/event-stream")
            assert "message.delta" in events.text and "response.completed" in events.text

        async with httpx.AsyncClient(base_url="http://127.0.0.1:9889", timeout=5) as client:
            init = await client.post("/api/chat/getPresignedUploadUrl", json={"fileName": "a.txt", "contentType": "text/plain", "size": 5})
            init.raise_for_status()
            init_payload = init.json()
            uploaded = await client.put(init_payload["uploadUrl"], content=b"hello")
            uploaded.raise_for_status()
            completed = await client.post("/api/chat/uploadComplete", json={"uploadId": init_payload["uploadId"], "fileUrl": "https://cdn.example/a.txt"})
            completed.raise_for_status()
            assert completed.json()["artifact"]["artifact_id"] == "artifact-1"

            history = await client.get("/api/chat/getSessionV2", params={"sessionId": "session-1"})
            history.raise_for_status()
            assert history.json()["segmentEndpoints"][0]["event"] == {"type": "chatDelta", "id": "m-1", "seq": 0, "finished": True, "delta": "hello"}
            files = await client.post("/api/chat/getSessionFilesV2", json={"sessionId": "session-1"})
            files.raise_for_status()
            assert files.json()["files"][0]["displayFilename"] == ""
            deleted = await client.post("/api/chat/deleteSession", json={"sessionId": "session-1"})
            deleted.raise_for_status()
            assert deleted.json() == {"success": True, "sessionId": "session-1"}

            # The AOT-observed Manus routes must remain transparent until a
            # verified request/response schema mapping exists.
            for route in OBSERVED_MANUS_ROUTES:
                assert rewrite_path(route, enabled=True) == route

        async with httpx.AsyncClient(base_url="http://127.0.0.1:9888", timeout=5) as client:
            unauthorized = await client.get("/echo")
            assert unauthorized.status_code == 401
            authorized = await client.post("/echo", json={"auth": True}, headers={"Authorization": "Bearer secret"})
            authorized.raise_for_status()
            assert authorized.json()["received"] == {"auth": True}

        async with httpx.AsyncClient(base_url="http://127.0.0.1:9891", timeout=5) as client:
            unavailable = await client.get("/echo")
            assert unavailable.status_code == 502
        print("http proxy integration: PASS")
        print("candidate route mapping: PASS")
        print("session/file mapping: PASS")
        print("sse proxy integration: PASS")
        print("upload contract bridge: PASS")
        print("session/files/delete contract bridge: PASS")
        print("observed Manus routes remain transparent: PASS")
        print("auth boundary: PASS")
        print("upstream failure boundary: PASS")
    finally:
        proxy_server.should_exit = True
        upload_server.should_exit = True
        auth_server.should_exit = True
        failure_server.should_exit = True
        fake_server.should_exit = True
        await proxy_task
        await upload_task
        await auth_task
        await failure_task
        await fake_task


if __name__ == "__main__":
    asyncio.run(run())
