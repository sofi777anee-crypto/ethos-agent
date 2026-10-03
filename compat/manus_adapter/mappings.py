from __future__ import annotations

# Candidate aliases are deliberately opt-in. They are useful for early Hermes
# compatibility testing, but are not claimed to be the Manus wire contract.
CANDIDATE_PREFIX_ALIASES: tuple[tuple[str, str], ...] = (
    ("/api/chat/completions", "/v1/chat/completions"),
    ("/api/responses", "/v1/responses"),
    ("/api/models", "/v1/models"),
    ("/api/runs", "/v1/runs"),
    ("/api/tasks", "/v1/runs"),
    ("/api/task", "/v1/runs"),
    ("/api/sessions", "/api/sessions"),
    ("/api/session", "/api/sessions"),
    ("/api/upload", "/v1/artifacts/upload"),
    ("/api/download", "/v1/artifacts/download"),
)

CANDIDATE_SESSION_HEADERS: tuple[tuple[str, str], ...] = (
    ("x-manus-session-id", "x-hermes-session-id"),
    ("x-manus-session-key", "x-hermes-session-key"),
)


def rewrite_path(path: str, enabled: bool) -> str:
    normalized = "/" + path.lstrip("/")
    if not enabled:
        return normalized
    for source, target in CANDIDATE_PREFIX_ALIASES:
        if normalized == source or normalized.startswith(source + "/"):
            return target + normalized[len(source):]
    return normalized


def rewrite_headers(headers, enabled: bool) -> dict[str, str]:
    result = dict(headers.items()) if hasattr(headers, "items") else dict(headers)
    if not enabled:
        return result
    lowered = {key.lower() for key in result}
    for source, target in CANDIDATE_SESSION_HEADERS:
        source_value = next((value for key, value in result.items() if key.lower() == source), None)
        if source_value and target not in lowered:
            result[target] = source_value
            lowered.add(target)
    return result
