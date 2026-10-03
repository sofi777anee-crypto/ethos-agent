from __future__ import annotations

"""Strict, side-effect-free Manus-to-Hermes contract helpers.

The helpers normalize only fields observed in the Manus Flutter AOT binary.
They do not invent endpoint semantics and therefore are safe to use before a
runtime request trace is available.
"""

from dataclasses import dataclass
from typing import Any, Mapping


class ContractError(ValueError):
    """Raised when a Manus payload cannot be safely normalized."""


@dataclass(frozen=True)
class UploadInit:
    filename: str
    content_type: str
    size: int | None = None


@dataclass(frozen=True)
class UploadCompletion:
    upload_id: str
    cdn_url: str = ""
    file_url: str = ""


def _text(payload: Mapping[str, Any], *keys: str) -> str:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _safe_size(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ContractError("file size must be an integer")
    try:
        size = int(value)
    except (TypeError, ValueError) as exc:
        raise ContractError("file size must be an integer") from exc
    if size < 0:
        raise ContractError("file size must be non-negative")
    return size


def parse_upload_init(payload: Any) -> UploadInit:
    if not isinstance(payload, Mapping):
        raise ContractError("upload initialization must be a JSON object")
    filename = _text(payload, "fileName", "filename", "displayFilename")
    if not filename or "\x00" in filename or "\n" in filename or "\r" in filename:
        raise ContractError("upload filename is missing or invalid")
    content_type = _text(payload, "contentType", "content_type", "mime") or "application/octet-stream"
    if "\r" in content_type or "\n" in content_type:
        raise ContractError("upload content type is invalid")
    return UploadInit(filename=filename[:255], content_type=content_type[:255], size=_safe_size(payload.get("size")))


def parse_upload_completion(payload: Any) -> UploadCompletion:
    if not isinstance(payload, Mapping):
        raise ContractError("upload completion must be a JSON object")
    upload_id = _text(payload, "uploadId", "upload_id", "id")
    if not upload_id:
        raise ContractError("upload id is missing")
    cdn_url = _text(payload, "cdnUrl", "cdn_url")
    file_url = _text(payload, "fileUrl", "file_url", "objectUrl")
    if not cdn_url and not file_url:
        raise ContractError("upload completion has no file URL")
    return UploadCompletion(upload_id=upload_id, cdn_url=cdn_url, file_url=file_url)


def hermes_artifact_headers(upload: UploadInit) -> dict[str, str]:
    """Build the Hermes raw-artifact headers for an already-buffered upload."""
    return {
        "content-type": upload.content_type,
        "x-artifact-filename": upload.filename,
    }


def normalize_session_history(payload: Any) -> dict[str, Any]:
    """Keep only observed history fields while ensuring list fields are typed."""
    if not isinstance(payload, Mapping):
        raise ContractError("session history must be a JSON object")
    normalized: dict[str, Any] = {}
    for key in ("maxEffort", "startSegmentEndpoint", "endSegmentEndpoint"):
        if key in payload:
            normalized[key] = payload[key]
    endpoints = payload.get("segmentEndpoints", [])
    if endpoints is None:
        endpoints = []
    if not isinstance(endpoints, list):
        raise ContractError("segmentEndpoints must be a list")
    normalized["segmentEndpoints"] = endpoints
    return normalized
