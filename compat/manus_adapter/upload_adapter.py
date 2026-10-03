from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Any

import httpx
from starlette.responses import JSONResponse

from .config import AdapterConfig
from .contracts import ContractError, hermes_artifact_headers, parse_upload_completion, parse_upload_init

_MAX_UPLOAD_BYTES = 50 * 1024 * 1024


@dataclass
class PendingUpload:
    upload_id: str
    filename: str
    content_type: str
    size: int | None
    body: bytes = b""


class UploadAdapter:
    """Small bounded in-memory bridge for Manus' three-step upload protocol."""

    def __init__(self, max_bytes: int = _MAX_UPLOAD_BYTES) -> None:
        self.max_bytes = max_bytes
        self._pending: dict[str, PendingUpload] = {}

    def presign(self, payload: Any, public_base: str):
        try:
            init = parse_upload_init(payload)
        except ContractError as exc:
            return JSONResponse({"error": {"type": "invalid_upload_request", "message": str(exc)}}, status_code=400)
        if init.size is not None and init.size > self.max_bytes:
            return JSONResponse({"error": {"type": "upload_too_large", "message": "upload exceeds adapter limit"}}, status_code=413)
        upload_id = secrets.token_urlsafe(18)
        self._pending[upload_id] = PendingUpload(upload_id, init.filename, init.content_type, init.size)
        base = public_base.rstrip("/")
        return JSONResponse({"uploadId": upload_id, "uploadUrl": f"{base}/__ethos/uploads/{upload_id}"})

    def put(self, upload_id: str, body: bytes):
        pending = self._pending.get(upload_id)
        if pending is None:
            return JSONResponse({"error": {"type": "upload_not_found", "message": "unknown upload id"}}, status_code=404)
        if len(body) > self.max_bytes:
            return JSONResponse({"error": {"type": "upload_too_large", "message": "upload exceeds adapter limit"}}, status_code=413)
        if pending.size is not None and len(body) != pending.size:
            return JSONResponse({"error": {"type": "upload_size_mismatch", "message": "body size does not match requested size"}}, status_code=400)
        pending.body = body
        return JSONResponse({"ok": True, "uploadId": upload_id})

    async def complete(self, payload: Any, config: AdapterConfig):
        try:
            completion = parse_upload_completion(payload)
        except ContractError as exc:
            return JSONResponse({"error": {"type": "invalid_upload_completion", "message": str(exc)}}, status_code=400)
        pending = self._pending.get(completion.upload_id)
        if pending is None:
            return JSONResponse({"error": {"type": "upload_not_found", "message": "unknown upload id"}}, status_code=404)
        if not pending.body:
            return JSONResponse({"error": {"type": "upload_incomplete", "message": "PUT upload body first"}}, status_code=400)

        headers = hermes_artifact_headers(pending)
        if config.upstream_token:
            headers["authorization"] = f"Bearer {config.upstream_token}"
        target = config.upstream_url.rstrip("/") + "/v1/artifacts/upload"
        timeout = httpx.Timeout(config.upstream_timeout_seconds, connect=min(10.0, config.upstream_timeout_seconds))
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
                response = await client.post(target, content=pending.body, headers=headers)
        except httpx.HTTPError as exc:
            return JSONResponse({"error": {"type": "upstream_unavailable", "message": str(exc)}}, status_code=502)
        if response.status_code >= 400:
            return JSONResponse({"error": {"type": "upstream_artifact_error", "status": response.status_code}}, status_code=502)
        try:
            receipt = response.json()
        except ValueError:
            receipt = {}
        artifact_url = str(receipt.get("download_path") or receipt.get("url") or completion.file_url or completion.cdn_url or "")
        self._pending.pop(completion.upload_id, None)
        return JSONResponse({
            "uploadId": completion.upload_id,
            "cdnUrl": completion.cdn_url or artifact_url,
            "fileUrl": completion.file_url or artifact_url,
            "artifact": receipt,
        })
