#!/usr/bin/env bash
set -e
cd /home/ubuntu/hermes-agent
set -a
. ./.env
. /home/ubuntu/ethos-public.env
set +a
export OPENAI_BASE_URL="$OPENAI_API_BASE"
uv run hermes dashboard --host 0.0.0.0 --port 9120 --no-open --skip-build &
child=$!
trap 'kill "$child" 2>/dev/null || true; wait "$child" 2>/dev/null || true' EXIT INT TERM
while kill -0 "$child" 2>/dev/null; do
  sleep 300
  if kill -0 "$child" 2>/dev/null; then
    echo "ETHOS_DASHBOARD_HEARTBEAT port=9120"
  fi
done
wait "$child"
