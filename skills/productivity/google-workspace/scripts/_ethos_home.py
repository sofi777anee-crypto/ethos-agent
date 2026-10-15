"""Resolve ETHOS_HOME for standalone skill scripts.

Skill scripts may run outside the Ethos process (e.g. system Python,
nix env, CI) where ``ethos_constants`` is not importable.  This module
provides the same ``get_ethos_home()`` and ``display_ethos_home()``
contracts as ``ethos_constants`` without requiring it on ``sys.path``.

When ``ethos_constants`` IS available it is used directly so that any
future enhancements (profile resolution, Docker detection, etc.) are
picked up automatically.  The fallback path replicates the core logic
from ``ethos_constants.py`` using only the stdlib.

All scripts under ``google-workspace/scripts/`` should import from here
instead of duplicating the ``ETHOS_HOME = Path(os.getenv(...))`` pattern.
"""

from __future__ import annotations

import os
from pathlib import Path

try:
    from ethos_constants import display_ethos_home as display_ethos_home
    from ethos_constants import get_ethos_home as get_ethos_home
except (ModuleNotFoundError, ImportError):

    def get_ethos_home() -> Path:
        """Return the Ethos home directory (default: ~/.ethos).

        Mirrors ``ethos_constants.get_ethos_home()``."""
        val = os.environ.get("ETHOS_HOME", "").strip()
        return Path(val) if val else Path.home() / ".ethos"

    def display_ethos_home() -> str:
        """Return a user-friendly ``~/``-shortened display string.

        Mirrors ``ethos_constants.display_ethos_home()``."""
        home = get_ethos_home()
        try:
            return "~/" + home.relative_to(Path.home()).as_posix()
        except ValueError:
            return str(home)
