#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_DIR="${HERMES_APK_RUNTIME_DIR:-${HOME}/.hermes/apk-runtime}"
ENV_FILE="${RUNTIME_DIR}/compose.env"
mkdir -p "$RUNTIME_DIR" "${HOME}/.hermes/apk-projects" "${HOME}/.hermes/apk-keystores"
chmod 700 "$RUNTIME_DIR" "${HOME}/.hermes/apk-projects" "${HOME}/.hermes/apk-keystores"

umask 077
if [[ ! -s "$ENV_FILE" ]]; then
  python3 - "$ENV_FILE" <<'PY'
import secrets
import sys
from pathlib import Path

path = Path(sys.argv[1])
path.write_text(
    "APK_WORKER_TOKEN=" + secrets.token_urlsafe(48) + "\n"
    "APK_ARTIFACT_SIGNING_SECRET=" + secrets.token_urlsafe(48) + "\n"
    "APK_WORKER_PORT=8090\n",
    encoding="utf-8",
)
PY
fi
chmod 600 "$ENV_FILE"

if docker info >/dev/null 2>&1; then
  DOCKER=(docker)
elif sudo docker info >/dev/null 2>&1; then
  DOCKER=(sudo docker)
else
  echo "Docker daemon is not available; start Docker and retry." >&2
  exit 1
fi

cd "$ROOT_DIR"
export COMPOSE_BAKE=false
exec "${DOCKER[@]}" compose --env-file "$ENV_FILE" -f docker-compose.yml up -d --build apk-worker gateway dashboard
