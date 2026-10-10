#!/usr/bin/env bash
set -euo pipefail

IMAGE="${HERMES_APK_WORKER_IMAGE:-hermes-apk-worker:local}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT="$ROOT/docker/smoke-project"
CACHE_VOLUME="${HERMES_GRADLE_CACHE_VOLUME:-hermes-gradle-cache}"
NETWORK_MODE="${HERMES_APK_SMOKE_NETWORK:-host}"

command -v docker >/dev/null || { echo "docker is required" >&2; exit 2; }

echo "[1/4] checking worker image: $IMAGE"
docker run --rm --entrypoint sh "$IMAGE" -lc \
  'java -version && gradle --version && sdkmanager --version && test -x "$ANDROID_SDK_ROOT/platform-tools/adb" && test -s "$ANDROID_SDK_ROOT/platforms/android-35/android.jar" && test -x "$ANDROID_SDK_ROOT/build-tools/34.0.0/apksigner" && test -x "$ANDROID_SDK_ROOT/build-tools/34.0.0/zipalign" && test -x "$ANDROID_SDK_ROOT/build-tools/35.0.0/apksigner" && test -x "$ANDROID_SDK_ROOT/build-tools/35.0.0/zipalign" && "$ANDROID_SDK_ROOT/build-tools/35.0.0/apksigner" version'

echo "[2/4] building clean Android smoke project"
docker run --rm \
  --network="$NETWORK_MODE" \
  --cap-drop=ALL \
  --security-opt=no-new-privileges \
  --read-only \
  --tmpfs /tmp:rw,noexec,nosuid,size=512m \
  -e ANDROID_USER_HOME=/tmp/android-user \
  -v "$PROJECT:/workspace:rw" \
  -v "$CACHE_VOLUME:/opt/gradle-cache" \
  -w /workspace \
  --entrypoint gradle \
  "$IMAGE" assembleDebug --no-daemon --stacktrace

echo "[3/4] checking APK output"
APK="$PROJECT/app/build/outputs/apk/debug/app-debug.apk"
test -s "$APK"
unzip -t "$APK" >/dev/null

echo "[4/4] APK smoke test passed"
stat -c 'artifact=%n bytes=%s' "$APK"
