from __future__ import annotations

from typing import Any, Mapping
from urllib.parse import quote

import httpx
from starlette.responses import JSONResponse

from .config import AdapterConfig
from .contracts import ContractError, normalize_session_history


def extract_session_id(payload: Any, query: Mapping[str, str] | None = None) -> str:
    candidates = []
    if isinstance(payload, Mapping):
        candidates.extend((payload.get("sessionId"), payload.get("session_id"), payload.get("id")))
    if query:
        candidates.extend((query.get("sessionId"), query.get("session_id"), query.get("id")))
    for value in candidates:
        if isinstance(value, str) and value.strip() and len(value.strip()) <= 200:
            value = value.strip()
            if any(ch in value for ch in ("/", "\\", "\r", "\n", "\x00")):
                raise ContractError("invalid session id")
            return value
    raise ContractError("session id is required")


def map_hermes_history(payload: Any, *, max_effort: Any = None) -> dict[str, Any]:
    """Place Hermes messages in the observed Manus segment container.

    The AOT dump proves the container keys but not the complete event schema.
    Each message is therefore preserved under ``message`` rather than guessed
    into a richer Manus event type.
    """
    if not isinstance(payload, Mapping):
        raise ContractError("Hermes session response must be an object")
    data = payload.get("data", [])
    if not isinstance(data, list):
        raise ContractError("Hermes session data must be a list")
    segments = [{"event": map_hermes_message_to_frontend_event(item, index)} for index, item in enumerate(data)]
    result = {
        "segmentEndpoints": segments,
        "startSegmentEndpoint": "",
        "endSegmentEndpoint": "",
    }
    if max_effort is not None:
        result["maxEffort"] = max_effort
    return result


def map_hermes_message_to_frontend_event(message: Any, index: int) -> dict[str, Any]:
    """Map the stable assistant-message subset to the AOT-observed chatDelta event."""
    if not isinstance(message, Mapping):
        return {"type": "unknown", "id": f"hermes-{index}", "rawData": message}
    message_id = str(message.get("id") or f"hermes-{index}")
    content = message.get("content", "")
    if isinstance(content, list):
        content = "".join(str(part.get("text", "")) if isinstance(part, Mapping) else str(part) for part in content)
    content = str(content)
    if message.get("role") in {"assistant", "system"}:
        return {"type": "chatDelta", "id": message_id, "seq": index, "finished": True, "delta": content}
    return {"type": "unknown", "id": message_id, "rawData": dict(message)}


def map_hermes_files(payload: Any) -> dict[str, list[dict[str, Any]]]:
    """Return Manus' two observed file lists, preserving Hermes artifact rows."""
    if not isinstance(payload, Mapping):
        raise ContractError("Hermes file response must be an object")
    data = payload.get("data", [])
    if not isinstance(data, list):
        raise ContractError("Hermes file data must be a list")
    files: list[dict[str, Any]] = []
    for row in data:
        if not isinstance(row, Mapping):
            continue
        files.append({
            "displayFilename": str(row.get("filename") or row.get("displayFilename") or ""),
            "chatLocationEventId": str(row.get("id") or row.get("artifact_id") or ""),
            "lastUpdatedAt": row.get("timestamp") or row.get("lastUpdatedAt"),
            "isSynced": True,
            "artifact": dict(row),
        })
    return {"files": files, "transferFiles": []}


async def fetch_session_json(config: AdapterConfig, session_id: str, *, files: bool, headers: Mapping[str, str]):
    suffix = "/messages" if not files else "/messages"
    target = f"{config.upstream_url.rstrip('/')}/api/sessions/{quote(session_id, safe='')}{suffix}"
    forwarded = {"accept": "application/json"}
    if config.upstream_token:
        forwarded["authorization"] = f"Bearer {config.upstream_token}"
    elif headers.get("authorization"):
        forwarded["authorization"] = headers["authorization"]
    timeout = httpx.Timeout(config.upstream_timeout_seconds, connect=min(10.0, config.upstream_timeout_seconds))
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
            response = await client.get(target, headers=forwarded)
    except httpx.HTTPError as exc:
        return JSONResponse({"error": {"type": "upstream_unavailable", "message": str(exc)}}, status_code=502)
    if response.status_code >= 400:
        return JSONResponse({"error": {"type": "upstream_session_error", "status": response.status_code}}, status_code=response.status_code)
    try:
        payload = response.json()
        mapped = map_hermes_files(payload) if files else map_hermes_history(payload)
    except (ValueError, ContractError) as exc:
        return JSONResponse({"error": {"type": "invalid_upstream_session", "message": str(exc)}}, status_code=502)
    return JSONResponse(mapped)


async def delete_session(config: AdapterConfig, session_id: str, *, headers: Mapping[str, str]):
    target = f"{config.upstream_url.rstrip('/')}/api/sessions/{quote(session_id, safe='')}"
    forwarded = {"accept": "application/json"}
    if config.upstream_token:
        forwarded["authorization"] = f"Bearer {config.upstream_token}"
    elif headers.get("authorization"):
        forwarded["authorization"] = headers["authorization"]
    timeout = httpx.Timeout(config.upstream_timeout_seconds, connect=min(10.0, config.upstream_timeout_seconds))
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
            response = await client.delete(target, headers=forwarded)
    except httpx.HTTPError as exc:
        return JSONResponse({"error": {"type": "upstream_unavailable", "message": str(exc)}}, status_code=502)
    if response.status_code >= 400:
        return JSONResponse({"error": {"type": "upstream_session_error", "status": response.status_code}}, status_code=response.status_code)
    try:
        source = response.json()
    except ValueError:
        source = {}
    return JSONResponse({"success": bool(source.get("deleted", True)), "sessionId": session_id})
