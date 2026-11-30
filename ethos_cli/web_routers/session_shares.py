"""Session sharing routes.

Authenticated (dashboard owner):
  GET  /api/sessions/{session_id}/share
  PUT  /api/sessions/{session_id}/share            body: {visibility, profile?}
  POST /api/sessions/{session_id}/share/collaborators  body: {email, profile?}

Public (no login, token is the only credential):
  GET  /api/public/shares/{token}                  read-only user/assistant transcript

The public path prefix is listed in ``dashboard_auth.public_paths``.
"""

import asyncio
from pathlib import Path
from typing import Any, Dict, Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ethos_constants import get_ethos_home
from ethos_cli.web_routers._common import log as _log
from ethos_cli.web_routers.sessions import _NOT_FOUND, _cron_profile_home, _resolve_session_id, _with_db
from ethos_cli import session_shares as store

router = APIRouter()

_PUBLIC_MAX_MESSAGES = 500


class ShareUpdate(BaseModel):
    visibility: Literal["private", "public"]
    profile: Optional[str] = None


class CollaboratorInvite(BaseModel):
    email: str
    profile: Optional[str] = None


def _share_payload(session_id: str, record: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    record = record or {}
    visibility = record.get("visibility", "private")
    token = record.get("token") if visibility == "public" else None
    return {
        "session_id": session_id,
        "visibility": visibility,
        "token": token,
        "path": f"/share/{token}" if token else None,
        "collaborators": list(record.get("collaborators") or []),
    }


def _owner_home(profile: Optional[str]) -> str:
    """The ETHOS_HOME that owns a session: the named profile's, else the request's user home."""
    if profile:
        return str(_cron_profile_home(profile)[1])
    return str(get_ethos_home())


def _open_owner_db(home: str, *, read_only: bool):
    """Open ``<home>/state.db`` explicitly, so the public read never depends on the
    process-wide default DB path."""
    from ethos_cli.web_server_sessions import _open_session_db_at_path

    return _open_session_db_at_path(Path(home) / "state.db", read_only=read_only)


async def _resolve_or_404(session_id: str, profile: Optional[str]) -> str:
    def _check(db):
        return _resolve_session_id(db, session_id)

    sid = await asyncio.to_thread(_with_db, profile, _check, read_only=True)
    if not sid:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return sid


def _text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and part.get("type") in (None, "text", "input_text", "output_text"):
                text = part.get("text")
                if isinstance(text, str):
                    parts.append(text)
            elif isinstance(part, str):
                parts.append(part)
        return "\n".join(parts)
    return ""


@router.get("/api/sessions/{session_id}/share")
async def get_session_share(session_id: str, profile: Optional[str] = None):
    sid = await _resolve_or_404(session_id, profile)
    return _share_payload(sid, store.get_share(sid))


@router.put("/api/sessions/{session_id}/share")
async def update_session_share(session_id: str, body: ShareUpdate):
    sid = await _resolve_or_404(session_id, body.profile)
    try:
        record = await asyncio.to_thread(
            store.set_visibility, sid, body.visibility, body.profile, _owner_home(body.profile))
    except OSError as exc:
        _log.error("could not write session share settings: %s", exc)
        raise HTTPException(status_code=500, detail="Could not save share settings.") from exc
    return _share_payload(sid, record)


@router.post("/api/sessions/{session_id}/share/collaborators")
async def invite_session_collaborator(session_id: str, body: CollaboratorInvite):
    sid = await _resolve_or_404(session_id, body.profile)
    try:
        record = await asyncio.to_thread(
            store.add_collaborator, sid, body.email, body.profile, _owner_home(body.profile))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc:
        _log.error("could not write session share settings: %s", exc)
        raise HTTPException(status_code=500, detail="Could not save share settings.") from exc
    return _share_payload(sid, record)


@router.get("/api/public/shares/{token}")
async def get_public_session_share(token: str):
    record = await asyncio.to_thread(store.find_public_by_token, token)
    if record is None:
        raise HTTPException(status_code=404, detail="Shared conversation not found")

    def _read(db):
        sid = _resolve_session_id(db, record["session_id"])
        if not sid:
            return None
        session = db.get_session(sid) or {}
        messages = db.get_messages(sid, limit=_PUBLIC_MAX_MESSAGES, latest=True)
        return session.get("title"), messages

    def _read_owner(home: str):
        db = _open_owner_db(home, read_only=True)
        try:
            return _read(db)
        finally:
            db.close()

    result = await asyncio.to_thread(_read_owner, record.get("home") or str(get_ethos_home()))
    if result is None:
        raise HTTPException(status_code=404, detail="Shared conversation not found")
    title, messages = result
    transcript = []
    for message in messages:
        role = message.get("role")
        if role not in ("user", "assistant"):
            continue
        text = _text_of(message.get("content")).strip()
        if not text:
            continue
        transcript.append({"role": role, "content": text})
    return {"title": title or "Shared conversation", "messages": transcript}
