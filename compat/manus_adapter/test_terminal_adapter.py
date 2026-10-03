from __future__ import annotations

import asyncio

import httpx
import uvicorn
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

from .config import AdapterConfig
from .server import create_app


async def run() -> None:
    async def echo_upstream(socket):
        async for message in socket:
            await socket.send(message)

    upstream = await serve(echo_upstream, "127.0.0.1", 9892)
    cfg = AdapterConfig(
        "http://127.0.0.1:9892", "127.0.0.1", 9893, "", "", 5.0, True, False, True,
        "ws://127.0.0.1:9892",
    )
    server = uvicorn.Server(uvicorn.Config(create_app(cfg), host="127.0.0.1", port=9893, log_level="error"))
    task = asyncio.create_task(server.serve())
    await asyncio.sleep(0.35)
    try:
        async with httpx.AsyncClient(base_url="http://127.0.0.1:9893") as client:
            response = await client.post("/api/terminals/ticket")
            response.raise_for_status()
            payload = response.json()
            assert len(payload["ticket"]) == 48
            assert payload["wsPath"] == "/api/terminals/ws"
        async with connect(
            f"ws://127.0.0.1:9893/api/terminals/ws?ticket={payload['ticket']}",
            subprotocols=["connect-protocol-version"],
        ) as socket:
            await socket.send("terminal-ping")
            assert await socket.recv() == "terminal-ping"
        async with httpx.AsyncClient(base_url="http://127.0.0.1:9893") as client:
            reused = await client.post("/api/terminals/ticket")
            reused.raise_for_status()
            ticket = reused.json()["ticket"]
        async with connect(f"ws://127.0.0.1:9893/api/terminals/ws?ticket={ticket}", subprotocols=["connect-protocol-version"]) as socket:
            await socket.send(b"binary-terminal-ping")
            assert await socket.recv() == b"binary-terminal-ping"
        print("terminal ticket: PASS")
        print("terminal text frames: PASS")
        print("terminal binary frames: PASS")
        print("terminal one-shot ticket: PASS")
    finally:
        server.should_exit = True
        await task
        upstream.close()
        await upstream.wait_closed()


if __name__ == "__main__":
    asyncio.run(run())
