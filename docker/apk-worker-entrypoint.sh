#!/bin/sh
set -eu

STATE_DIR="${APK_WORKER_STATE_DIR:-/var/lib/hermes-apk-worker}"
SECRET_FILE="$STATE_DIR/artifact-signing.secret"
umask 077
mkdir -p "$STATE_DIR"

if [ -z "${APK_ARTIFACT_SIGNING_SECRET:-}" ]; then
    if [ ! -s "$SECRET_FILE" ]; then
        python3 -c 'import secrets; print(secrets.token_urlsafe(48))' > "$SECRET_FILE"
    fi
    APK_ARTIFACT_SIGNING_SECRET="$(cat "$SECRET_FILE")"
    export APK_ARTIFACT_SIGNING_SECRET
fi

exec "$@"
