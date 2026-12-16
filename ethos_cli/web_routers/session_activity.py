"""Live task activity routes for the chat top-bar sheet (owner only).

  GET /api/sessions/{session_id}/activity?profile=     one snapshot
  GET /api/sessions/{session_id}/activity/stream?profile=  SSE, pushes a new snapshot on every change
  PUT /api/sessions/{session_id}/rating                 body: {stars 1..5, profile?}
"""

import asyncio
import json
import time
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ethos_cli import session_activity as activity
from ethos_cli.web_routers.sessions import _NOT_FOUND, _cron_profile_home, _resolve_session_id, _with_db

router = APIRouter()

_STREAM_MAX_SECONDS = 30 * 60
_STREAM_TICK_SECONDS = 1.0
_KEEPALIVE_SECONDS = 15.0


class RatingUpdate(BaseModel):
    stars: int = Field(ge=1, le=5)
    profile: Optional[str] = None


def _db_path(profile: Optional[str]) -> Path:
    if profile:
        return Path(_cron_profile_home(profile)[1]) / "state.db"
    from persistence.ethos_state import _default_db_path

    return Path(_default_db_path())


async def _resolve_or_404(session_id: str, profile: Optional[str]) -> str:
    def _check(db):
        return _resolve_session_id(db, session_id)

    sid = await asyncio.to_thread(_with_db, profile, _check, read_only=True)
    if not sid:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return sid


@router.get("/api/sessions/{session_id}/activity")
async def get_session_activity(session_id: str, profile: Optional[str] = None):
    sid = await _resolve_or_404(session_id, profile)
    snap = await asyncio.to_thread(activity.build_activity, _db_path(profile), sid)
    if snap is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return snap


@router.get("/api/sessions/{session_id}/activity/stream")
async def stream_session_activity(request: Request, session_id: str, profile: Optional[str] = None):
    sid = await _resolve_or_404(session_id, profile)
    path = _db_path(profile)

    async def events():
        last_body = None
        started = time.monotonic()
        last_sent = started
        while time.monotonic() - started < _STREAM_MAX_SECONDS:
            if await request.is_disconnected():
                break
            snap = await asyncio.to_thread(activity.build_activity, path, sid)
            if snap is None:
                yield "event: gone\ndata: {}\n\n"
                break
            body = json.dumps(snap, ensure_ascii=False, sort_keys=True)
            if body != last_body:
                yield f"event: activity\ndata: {body}\n\n"
                last_body = body
                last_sent = time.monotonic()
            elif time.monotonic() - last_sent >= _KEEPALIVE_SECONDS:
                yield ": keepalive\n\n"
                last_sent = time.monotonic()
            await asyncio.sleep(_STREAM_TICK_SECONDS)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.put("/api/sessions/{session_id}/rating")
async def put_session_rating(session_id: str, body: RatingUpdate):
    sid = await _resolve_or_404(session_id, body.profile)
    home = _db_path(body.profile).parent
    record = await asyncio.to_thread(activity.save_rating, home, sid, body.stars)
    return {"session_id": sid, "rating": record}
