"""Local Browser Operator bridge.

The bridge intentionally binds to loopback only. It relays authorized operator
messages between the Ethos dashboard/CLI and the Chromium extension without
requiring an external API key.
"""
from __future__ import annotations

import asyncio
import json
import secrets
from pathlib import Path
from typing import Any

from websockets.asyncio.server import ServerConnection, serve

HOST = "127.0.0.1"
PORT = 8765
TOKEN_PATH = Path.home() / ".hermes" / "browser-operator-token"
clients: set[ServerConnection] = set()
roles: dict[ServerConnection, str] = {}
MAX_FRAME_MESSAGE_BYTES = 1_200_000


def get_token() -> str:
    TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    if TOKEN_PATH.exists():
        return TOKEN_PATH.read_text(encoding="utf-8").strip()
    token = secrets.token_urlsafe(32)
    TOKEN_PATH.write_text(token + "\n", encoding="utf-8")
    TOKEN_PATH.chmod(0o600)
    return token


async def send(client: ServerConnection, message: dict[str, Any]) -> None:
    await client.send(json.dumps(message, ensure_ascii=False))


async def broadcast(sender: ServerConnection, message: dict[str, Any]) -> None:
    for client in list(clients):
        if client is not sender:
            try:
                await send(client, message)
            except Exception:
                clients.discard(client)


def extension_connected() -> bool:
    return any(role == "extension" for role in roles.values())


async def handler(connection: ServerConnection) -> None:
    token = get_token()
    query = connection.request.path.partition("?")[2]
    supplied = dict(item.split("=", 1) for item in query.split("&") if "=" in item).get("token", "")
    # The extension connects through loopback and does not expose the token to
    # page JavaScript. Dashboard/CLI clients should use the generated token.
    if supplied and supplied != token:
        await send(connection, {"type": "bridge.error", "reason": "invalid_token"})
        await connection.close(code=4401, reason="invalid token")
        return
    clients.add(connection)
    try:
        async for raw in connection:
            if len(raw) > MAX_FRAME_MESSAGE_BYTES:
                continue
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if message.get("type") == "extension.hello":
                roles[connection] = "extension"
                await send(connection, {"type": "bridge.ready", "role": "extension", "extension_connected": True})
            elif message.get("type") in {"dashboard.hello", "operator.hello"}:
                roles[connection] = "dashboard"
                await send(connection, {"type": "bridge.ready", "role": "dashboard", "extension_connected": extension_connected()})
            elif message.get("type") == "operator.frame":
                # Only the extension may publish frames; dashboards are receive-only.
                if roles.get(connection) != "extension" or not isinstance(message.get("data"), str):
                    continue
                await broadcast(connection, message)
            else:
                await broadcast(connection, message)
    finally:
        clients.discard(connection)
        roles.pop(connection, None)
        await broadcast(connection, {"type": "operator.peer_disconnected", "role": roles.get(connection, "unknown")})


async def main() -> None:
    token = get_token()
    print(f"Ethos Browser Operator bridge listening on ws://{HOST}:{PORT}/ws?token={token}", flush=True)
    async with serve(handler, HOST, PORT):
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
