from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from urllib.parse import urljoin

import httpx
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.websockets import WebSocket, WebSocketDisconnect

try:
    from websockets.asyncio.client import connect as websocket_connect
except ImportError:  # Optional at import time; the project declares websockets in core deps.
    websocket_connect = None

from .config import AdapterConfig
from .mappings import rewrite_headers, rewrite_path
from .observed_routes import MANUS_API_BASE_URL, OBSERVED_MANUS_ROUTES, OBSERVED_MANUS_SCHEMA_HINTS

_HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailer", "transfer-encoding", "upgrade", "content-length", "host",
    "sec-websocket-key", "sec-websocket-version", "sec-websocket-extensions",
    "sec-websocket-accept", "sec-websocket-protocol",
}


def _bearer(value: str) -> str | None:
    return value[7:].strip() if value.lower().startswith("bearer ") else None


def _authorized(headers, config: AdapterConfig) -> bool:
    if not config.access_token:
        return True
    return _bearer(headers.get("authorization", "")) == config.access_token


def _forward_headers(headers, config: AdapterConfig) -> dict[str, str]:
    headers = rewrite_headers(headers, config.candidate_mappings)
    forwarded = {
        key: value for key, value in headers.items()
        if key.lower() not in _HOP_BY_HOP and key.lower() != "authorization"
    }
    if config.upstream_token:
        forwarded["authorization"] = f"Bearer {config.upstream_token}"
    elif headers.get("authorization"):
        forwarded["authorization"] = headers["authorization"]
    return forwarded


def _target(config: AdapterConfig, path: str, query: str) -> str:
    base = config.upstream_url.rstrip("/") + "/"
    target = urljoin(base, rewrite_path(path, config.candidate_mappings).lstrip("/"))
    return f"{target}?{query}" if query else target


def _ws_target(config: AdapterConfig, path: str, query: str) -> str:
    target = _target(config, path, query)
    return target.replace("https://", "wss://", 1).replace("http://", "ws://", 1)


async def forward_http(request: Request, config: AdapterConfig, path: str) -> Response:
    if not _authorized(request.headers, config):
        return JSONResponse({"error": {"type": "authentication_error", "message": "invalid Ethos access token"}}, status_code=401)
    body = await request.body()
    timeout = httpx.Timeout(config.upstream_timeout_seconds, connect=min(10.0, config.upstream_timeout_seconds))
    client = httpx.AsyncClient(timeout=timeout, follow_redirects=False)
    try:
        upstream = await client.send(
            client.build_request(request.method, _target(config, path, request.url.query), content=body, headers=_forward_headers(request.headers, config)),
            stream=True,
        )
    except httpx.HTTPError as exc:
        await client.aclose()
        return JSONResponse({"error": {"type": "upstream_unavailable", "message": str(exc)}}, status_code=502)

    response_headers = {k: v for k, v in upstream.headers.items() if k.lower() not in _HOP_BY_HOP}
    content_type = upstream.headers.get("content-type", "")
    if "text/event-stream" in content_type.lower():
        async def stream() -> AsyncIterator[bytes]:
            try:
                async for chunk in upstream.aiter_raw():
                    yield chunk
            finally:
                await upstream.aclose()
                await client.aclose()
        return StreamingResponse(stream(), status_code=upstream.status_code, headers=response_headers, media_type="text/event-stream")

    data = await upstream.aread()
    await upstream.aclose()
    await client.aclose()
    return Response(data, status_code=upstream.status_code, headers=response_headers, media_type=None)


async def forward_websocket(websocket: WebSocket, config: AdapterConfig, path: str) -> None:
    if websocket_connect is None:
        await websocket.close(code=1011, reason="WebSocket dependency is not installed")
        return
    if not _authorized(websocket.headers, config):
        await websocket.close(code=4401, reason="invalid Ethos access token")
        return

    await websocket.accept()
    upstream = None
    try:
        upstream = await websocket_connect(
            _ws_target(config, path, websocket.url.query),
            additional_headers=_forward_headers(websocket.headers, config),
            open_timeout=min(10.0, config.upstream_timeout_seconds),
        )

        async def client_to_upstream() -> None:
            while True:
                message = await websocket.receive()
                if message.get("type") == "websocket.disconnect":
                    return
                if message.get("text") is not None:
                    await upstream.send(message["text"])
                elif message.get("bytes") is not None:
                    await upstream.send(message["bytes"])

        async def upstream_to_client() -> None:
            async for message in upstream:
                if isinstance(message, bytes):
                    await websocket.send_bytes(message)
                else:
                    await websocket.send_text(message)

        tasks = {asyncio.create_task(client_to_upstream()), asyncio.create_task(upstream_to_client())}
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        for task in done:
            task.result()
    except (WebSocketDisconnect, asyncio.CancelledError):
        pass
    except Exception:
        try:
            await websocket.close(code=1011, reason="upstream WebSocket unavailable")
        except Exception:
            pass
    finally:
        if upstream is not None:
            await upstream.close()


def health_payload(config: AdapterConfig) -> dict:
    return {
        "service": "ethos-manus-adapter",
        "mode": "transport-proxy",
        "contract_status": "active-upload-session-adapters" if config.contract_adapters else "manus-routes-observed-hermes-schema-pending",
        "upstream": config.upstream_url,
        "observed_manus_api": MANUS_API_BASE_URL,
        "observed_manus_routes": list(OBSERVED_MANUS_ROUTES),
        "observed_schema_hints": {key: list(value) for key, value in OBSERVED_MANUS_SCHEMA_HINTS.items()},
        "features": {"http_proxy": True, "sse_passthrough": True, "websocket_passthrough": websocket_connect is not None, "candidate_mappings": config.candidate_mappings, "contract_adapters": config.contract_adapters, "upload_bridge": config.contract_adapters, "session_bridge": config.contract_adapters, "terminal_bridge": bool(config.contract_adapters and config.terminal_upstream_ws)},
        "hermes_candidates": ["/v1/runs", "/v1/chat/completions", "/v1/responses", "/v1/runs/{run_id}/events"],
    }
