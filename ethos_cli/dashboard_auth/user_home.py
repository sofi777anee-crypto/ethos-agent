"""User-scoped Ethos Home context for dashboard requests and background work."""
from __future__ import annotations

import re
import shutil
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


@contextmanager
def user_home_scope(user_id: str) -> Iterator[None]:
    """Run work inside the authenticated user's private Ethos Home."""
    from ethos_constants import (
        get_process_ethos_home,
        reset_ethos_home_override,
        set_ethos_home_override,
    )
    from ethos_cli.config import ensure_ethos_home

    safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", user_id or "")[:80]
    if not safe_id or safe_id != (user_id or ""):
        raise ValueError("invalid authenticated user id")
    process_home = get_process_ethos_home()
    # Some dashboard launchers already scope ETHOS_HOME to this authenticated user. Treat that
    # layout as the target instead of nesting users/<id>/users/<id> beneath it.
    if process_home.name == safe_id and process_home.parent.name == "users":
        home = process_home
    else:
        home = process_home / "users" / safe_id
    token = set_ethos_home_override(str(home))
    try:
        ensure_ethos_home()
        # Copy operator configuration only on first use; user state remains private.
        for filename in ("config.yaml", ".env"):
            source, target = process_home / filename, home / filename
            if source.is_file() and not target.exists():
                shutil.copy2(source, target)
        yield
    finally:
        reset_ethos_home_override(token)
