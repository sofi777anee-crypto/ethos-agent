#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if ss -ltn 2>/dev/null | grep -qE '127\.0\.0\.1:8765|0\.0\.0\.0:8765'; then
  echo "Ethos Browser Operator bridge is already running on 127.0.0.1:8765"
  exit 0
fi
exec .venv/bin/python browser_operator/bridge/server.py "$@"
