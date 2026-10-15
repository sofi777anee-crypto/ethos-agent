"""Resolve ETHOS_HOME for standalone skill scripts.

Skill scripts may run outside the Ethos process (system Python, nix env,
CI) where ``ethos_constants`` is not importable.  This module provides the
same ``get_ethos_home()`` contract without requiring it on ``sys.path``.

When ``ethos_constants`` IS available it is used directly so profile
resolution and any future enhancements are picked up automatically.
"""

from __future__ import annotations

import os
from pathlib import Path

try:
    from ethos_constants import get_ethos_home as get_ethos_home
except (ModuleNotFoundError, ImportError):

    def get_ethos_home() -> Path:
        """Return the Ethos home directory (default: ``~/.ethos``)."""
        val = os.environ.get("ETHOS_HOME", "").strip()
        return Path(val) if val else Path.home() / ".ethos"
