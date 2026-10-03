from __future__ import annotations

"""Routes and schema hints observed in Manus 26.17.3's Flutter AOT binary.

These values are evidence from the uploaded APK, not a claim that Hermes has
identical request/response schemas. They remain pass-through routes until a
runtime trace or schema mapping proves otherwise.
"""

MANUS_API_BASE_URL = "https://api.manus.im"

OBSERVED_MANUS_ROUTES: tuple[str, ...] = (
    "/api/chat/deleteSession",
    "/api/chat/getOnlineMyBrowserClients",
    "/api/chat/getPresignedUploadUrl",
    "/api/chat/getSessionFilesV2",
    "/api/chat/getSessionV2",
    "/api/chat/requestVncOtp",
    "/api/chat/uploadComplete",
    "/api/desktop/file-locations",
    "/api/desktop/list-directory",
    "/api/desktop/switch-workspace-git-branch",
    "/api/desktop/workspace-git-info",
    "/api/sessions/",
    "/api/terminals/ticket",
    "/api/terminals/ws",
    "/v1/messages",
)

# Field names and transport clues recovered by Blutter from the AOT object pool.
# They are intentionally descriptive only; no request transformation is implied.
OBSERVED_MANUS_SCHEMA_HINTS: dict[str, tuple[str, ...]] = {
    "/api/chat/getSessionV2": (
        "segmentEndpoints",
        "startSegmentEndpoint",
        "endSegmentEndpoint",
        "maxEffort",
    ),
    "/api/chat/getSessionFilesV2": (
        "displayFilename",
        "chatLocationEventId",
        "lastUpdatedAt",
        "isSynced",
    ),
    "/api/chat/getPresignedUploadUrl": (
        "uploadUrl",
    ),
    "/api/chat/uploadComplete": (
        "cdnUrl",
        "uploadId",
        "fileUrl",
    ),
    "/api/terminals/ws": (
        "connect-protocol-version",
        "Sec-WebSocket-Protocol",
    ),
}


def is_observed_manus_route(path: str) -> bool:
    normalized = "/" + path.lstrip("/")
    return any(
        normalized == route or normalized.startswith(route.rstrip("/") + "/")
        for route in OBSERVED_MANUS_ROUTES
    )
