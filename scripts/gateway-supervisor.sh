#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/.."
export HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"
if [ -f "$HOME/.hermes/dashboard-temp.env" ]; then set -a; . "$HOME/.hermes/dashboard-temp.env"; set +a; fi
if [ -f .env ]; then set -a; . ./.env; set +a; fi
while true; do
  if ! .venv/bin/python -m hermes_cli.main gateway status >/dev/null 2>&1; then
    .venv/bin/python -m hermes_cli.main gateway run >>"$HOME/.hermes/logs/gateway-supervisor.log" 2>&1 &
    sleep 8
  else
    sleep 15
  fi
done
