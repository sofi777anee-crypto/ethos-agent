#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_DIR="${ETHOS_APK_RUNTIME_DIR:-${HOME}/.ethos/apk-runtime}"
ENV_FILE="${RUNTIME_DIR}/compose.env"
umask 077
mkdir -p "$RUNTIME_DIR" "${HOME}/.ethos/apk-projects" "${HOME}/.ethos/apk-keystores"
chmod 700 "$RUNTIME_DIR" "${HOME}/.ethos/apk-projects" "${HOME}/.ethos/apk-keystores"

if [[ ! -s "$ENV_FILE" ]]; then
  python3 - "$ENV_FILE" <<'PY'
import secrets
import sys
import os
from pathlib import Path

path = Path(sys.argv[1])
path.write_text(
    "ETHOS_UID=" + str(os.getuid()) + "\n"
    "ETHOS_GID=" + str(os.getgid()) + "\n"
    "APK_WORKER_TOKEN=" + secrets.token_urlsafe(48) + "\n"
    "APK_ARTIFACT_SIGNING_SECRET=" + secrets.token_urlsafe(48) + "\n"
    "APK_WORKER_PORT=8090\n"
    "APK_SIGNING_KEY_DIR=" + str(Path.home() / ".ethos" / "apk-keystores") + "\n",
    encoding="utf-8",
)
PY
fi
# Upgrade older runtime files without replacing existing secrets or operator values.
grep -q '^ETHOS_UID=' "$ENV_FILE" || printf 'ETHOS_UID=%s\n' "$(id -u)" >> "$ENV_FILE"
grep -q '^ETHOS_GID=' "$ENV_FILE" || printf 'ETHOS_GID=%s\n' "$(id -g)" >> "$ENV_FILE"
grep -q '^APK_SIGNING_KEY_DIR=' "$ENV_FILE" || printf 'APK_SIGNING_KEY_DIR=%s\n' "${HOME}/.ethos/apk-keystores" >> "$ENV_FILE"
chmod 600 "$ENV_FILE"

if docker info >/dev/null 2>&1; then
  DOCKER=(docker)
elif sudo docker info >/dev/null 2>&1; then
  DOCKER=(sudo docker)
else
  if command -v systemctl >/dev/null 2>&1; then
    sudo systemctl start docker >/dev/null 2>&1 || true
  fi
  if docker info >/dev/null 2>&1; then
    DOCKER=(docker)
  elif sudo docker info >/dev/null 2>&1; then
    DOCKER=(sudo docker)
  else
    echo "Docker is not installed or could not be started automatically." >&2
    exit 1
  fi
fi

cd "$ROOT_DIR"
export COMPOSE_BAKE=false
exec "${DOCKER[@]}" compose --env-file "$ENV_FILE" -f docker-compose.yml up -d --build apk-worker gateway dashboard
