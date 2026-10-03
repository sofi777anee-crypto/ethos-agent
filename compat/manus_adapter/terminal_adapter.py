from __future__ import annotations

import asyncio
import secrets
import time
from dataclasses import dataclass
from typing import Any

import websockets
from websockets.asyncio.client import connect
from starlette.websockets import WebSocket

_TICKET_RE = __import__("re").compile(r"^[a-f0-9]{48}$")


@dataclass
class TerminalTicket:
    value: str
    expires_at: float


class TerminalAdapter:
    """Fail-closed ticket and bidirectional WS bridge for a configured terminal upstream."""

    def __init__(self, upstream_ws: str, ttl_seconds: float = 60.0) -> None:
        self.upstream_ws = upstream_ws
        self.ttl_seconds = ttl_seconds
        self._tickets: dict[str, TerminalTicket] = {}

    def mint(self) -> dict[str, Any]:
        now = time.monotonic()
        self._tickets = {key: value for key, value in self._tickets.items() if value.expires_at > now}
        value = secrets.token_hex(24)
        self._tickets[value] = TerminalTicket(value, now + self.ttl_seconds)
        return {"ticket": value, "expiresInSeconds": self.ttl_seconds, "wsPath": "/api/terminals/ws"}

    def consume(self, value: str) -> bool:
        if not _TICKET_RE.fullmatch(value):
            return False
        record = self._tickets.pop(value, None)
        return record is not None and record.expires_at > time.monotonic()

    async def bridge(self, client: WebSocket, ticket: str) -> None:
        if not self.upstream_ws or not self.consume(ticket):
            await client.close(code=1008, reason="invalid terminal ticket")
            return
        await client.accept(subprotocol="connect-protocol-version")
        try:
            async with connect(
                self.upstream_ws,
                additional_headers={"X-Ethos-Terminal-Ticket": ticket},
                subprotocols=["connect-protocol-version"],
                open_timeout=10,
                close_timeout=5,
            ) as upstream:
                async def client_to_upstream() -> None:
                    while True:
                        message = await client.receive()
                        if message.get("type") == "websocket.disconnect":
                            return
                        if message.get("text") is not None:
                            await upstream.send(message["text"])
                        elif message.get("bytes") is not None:
                            await upstream.send(message["bytes"])

                async def upstream_to_client() -> None:
                    async for message in upstream:
                        if isinstance(message, bytes):
                            await client.send_bytes(message)
                        else:
                            await client.send_text(message)

                tasks = [asyncio.create_task(client_to_upstream()), asyncio.create_task(upstream_to_client())]
                done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in pending:
                    task.cancel()
                await asyncio.gather(*pending, return_exceptions=True)
                for task in done:
                    if task.exception() and not isinstance(task.exception(), (websockets.ConnectionClosed, RuntimeError)):
                        raise task.exception()
        except Exception:
            try:
                await client.close(code=1011, reason="terminal upstream unavailable")
            except Exception:
                pass
