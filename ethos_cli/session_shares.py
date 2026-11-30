"""Session share settings: visibility, public link token, and invited collaborators.

Stored in a small JSON file in the process ETHOS_HOME (``session_shares.json``) so
the ``state.db`` schema is untouched and anonymous public reads can find it. Keyed by
the full session id. ``home`` is the user home that owns the session, so a public
read can open the right state.db.

Record shape::

    {"<session_id>": {"visibility": "private" | "public",
                      "token": "<url-safe token or null>",
                      "profile": "<profile name or null>",
                      "home": "<absolute user ETHOS_HOME that owns the session>",
                      "collaborators": [{"email": "...", "added_at": 1234.5}],
                      "updated_at": 1234.5}}

Collaborators are recorded only. There is no multi-user permission model yet,
so an invited address gains no access beyond what the public link already gives.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from ethos_constants import get_process_ethos_home

VISIBILITIES = ("private", "public")
_LOCK = threading.Lock()
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_COLLABORATORS = 50


def _store_path() -> Path:
    return get_process_ethos_home() / "session_shares.json"


def _load() -> Dict[str, Dict[str, Any]]:
    path = _store_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        # A corrupt share file must not take the chat down; treat as empty.
        return {}
    return data if isinstance(data, dict) else {}


def _save(data: Dict[str, Dict[str, Any]]) -> None:
    path = _store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".session_shares.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def get_share(session_id: str) -> Optional[Dict[str, Any]]:
    with _LOCK:
        record = _load().get(session_id)
    return dict(record) if isinstance(record, dict) else None


def set_visibility(session_id: str, visibility: str, profile: Optional[str], home: str) -> Dict[str, Any]:
    if visibility not in VISIBILITIES:
        raise ValueError(f"visibility must be one of: {', '.join(VISIBILITIES)}")
    with _LOCK:
        data = _load()
        record = dict(data.get(session_id) or {})
        previous = record.get("visibility", "private")
        record["visibility"] = visibility
        record["profile"] = profile
        record["home"] = home
        # Turning sharing on mints a fresh token, so a link from an earlier
        # sharing period stops working. Staying public keeps the same link.
        if visibility == "public" and (previous != "public" or not record.get("token")):
            record["token"] = secrets.token_urlsafe(24)
        record.setdefault("collaborators", [])
        record["updated_at"] = time.time()
        data[session_id] = record
        _save(data)
        return dict(record)


def add_collaborator(session_id: str, email: str, profile: Optional[str], home: str) -> Dict[str, Any]:
    email = (email or "").strip().lower()
    if not _EMAIL_RE.match(email):
        raise ValueError("Enter a valid email address.")
    with _LOCK:
        data = _load()
        record = dict(data.get(session_id) or {})
        record.setdefault("visibility", "private")
        record.setdefault("profile", profile)
        record.setdefault("home", home)
        collaborators: List[Dict[str, Any]] = list(record.get("collaborators") or [])
        if any(item.get("email") == email for item in collaborators):
            return dict(record)
        if len(collaborators) >= MAX_COLLABORATORS:
            raise ValueError(f"A session can have at most {MAX_COLLABORATORS} collaborators.")
        collaborators.append({"email": email, "added_at": time.time()})
        record["collaborators"] = collaborators
        record["updated_at"] = time.time()
        data[session_id] = record
        _save(data)
        return dict(record)


def find_public_by_token(token: str) -> Optional[Dict[str, Any]]:
    """Return the record for a currently public share, or None."""
    if not token or len(token) > 200:
        return None
    with _LOCK:
        data = _load()
    for session_id, record in data.items():
        if not isinstance(record, dict):
            continue
        if record.get("visibility") == "public" and record.get("token") and secrets.compare_digest(
                str(record["token"]), token):
            return {"session_id": session_id, **record}
    return None
