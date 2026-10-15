#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/.."
export ETHOS_HOME="${ETHOS_HOME:-$HOME/.ethos}"
if [ -f "$HOME/.ethos/dashboard-temp.env" ]; then set -a; . "$HOME/.ethos/dashboard-temp.env"; set +a; fi
if [ -f .env ]; then set -a; . ./.env; set +a; fi
while true; do
  if ! .venv/bin/python -m ethos_cli.main gateway status >/dev/null 2>&1; then
    .venv/bin/python -m ethos_cli.main gateway run >>"$HOME/.ethos/logs/gateway-supervisor.log" 2>&1 &
    sleep 8
  else
    sleep 15
  fi
done
