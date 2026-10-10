# Hermes APK build worker

The web dashboard creates Android projects from conversation intent and asks OpenCode to implement them. APK compilation is intentionally isolated behind the worker host; the dashboard process does not need to contain Android SDK state.

## Worker prerequisites

The worker host must provide:

- JDK (`java` on `PATH`)
- Gradle (`gradle` on `PATH`, or an executable `source/gradlew` supplied by the project)
- Android SDK through `ANDROID_SDK_ROOT` or `ANDROID_HOME`
- Android platform/build tools required by the generated project (`compileSdk 35` in the starter)
- `adb` on `PATH`, or `$ANDROID_SDK_ROOT/platform-tools/adb`, for emulator previews

Check readiness without installing anything:

```bash
python3 scripts/check_android_worker.py
```

A non-zero exit means compilation cannot start. The JSON output deliberately exposes only capability booleans and missing capability names.

For a reproducible worker host, build the standalone image `docker/apk-builder.Dockerfile`. It installs JDK 17, Gradle, Android command-line tools, platform-tools, API 35, and build-tools 35.0.0. The image is deliberately not wired into the dashboard container: deploy it as a restricted build worker and provide only the project workspace plus the existing OpenCode execution path. Emulator access remains optional and normally requires a separate privileged runner with KVM support.

The image can be validated with a real clean Android build using `docker/smoke-test.sh`:

```bash
docker build -f docker/apk-builder.Dockerfile -t hermes-apk-worker:local .
docker/smoke-test.sh
```

The smoke test builds `docker/smoke-project`, checks that the output is a valid APK ZIP, and uses a named Gradle cache volume. The first run needs network access to download Maven/Gradle dependencies. Production workers should pre-warm and pin this cache in the image or allow only an approved dependency proxy; after that, the actual untrusted project build can run with networking disabled.

## Automatic Docker Compose startup

For a self-starting local deployment, run:

```bash
./scripts/start_apk_stack.sh
```

The script creates `~/.hermes/apk-runtime/compose.env` with random, mode-0600 worker and artifact secrets, records the current host UID/GID so mounted files remain usable, creates the workspace/keystore directories, attempts to start Docker when its daemon is stopped, builds the Worker image, and starts `apk-worker`, `gateway`, and `dashboard` with `restart: unless-stopped`. The dashboard waits for the Worker health check before starting. The generated secrets persist across restarts and are not committed to Git. Release signing remains intentionally disabled until owner-specific keystores are provisioned; Debug APK creation works automatically.

## Dashboard contract

- `GET /api/apk-projects/capabilities` reports worker readiness.
- `POST /api/apk-projects` creates an isolated project workspace.
- `POST /api/apk-projects/{id}/generate` runs OpenCode against that workspace.
- `POST /api/apk-projects/{id}/build` runs `assembleDebug`, copies the APK to the artifact area, and attempts an emulator screenshot.
- `GET /api/apk-projects/{id}/download` returns the validated debug APK.
- `GET /api/apk-projects/{id}/preview` returns the screenshot when an emulator is available.

The standalone worker exposes an internal contract with `GET /healthz`, `POST /v1/jobs`, `GET /v1/jobs/{job_id}`, `GET /v1/jobs/{job_id}/artifact`, and token-protected `GET /metrics`. Artifact URLs are HMAC-signed and expire. A Release request must include a one-time `approval_id`; the worker resolves the owner-specific Keystore only from its read-only signing mount and verifies the result with `apksigner`.

The worker attempts an optional ADB preview after a successful build. Missing Emulator/ADB changes only `preview.status` to `unavailable`; it does not fail the APK Job. Artifacts older than `APK_ARTIFACT_TTL_SECONDS` are removed by the worker cleanup loop.

Production worker secrets/configuration are supplied at runtime, never baked into the image:

```text
APK_ARTIFACT_SIGNING_SECRET   # random secret, at least 32 characters
APK_ARTIFACT_PUBLIC_BASE_URL  # optional public worker/artifact base URL
APK_SIGNING_KEY_DIR           # read-only mount containing tenant keystores
APK_SIGNING_KEY_ALIAS         # optional, defaults to hermes
APK_ARTIFACT_ROOT             # persistent artifact volume
```

To make Hermes Web dispatch builds to the standalone service instead of its transitional local runner, configure `APK_WORKER_URL` and the matching secret `APK_WORKER_TOKEN` on the Hermes Web process. The Web process and Worker must mount the same project workspace path, or use the next artifact-transfer adapter before running on separate hosts. Hermes polls the Worker Job status, propagates the signed artifact URL to the conversation card, and falls back to the local runner only when `APK_WORKER_URL` is absent.

The worker status response deliberately removes `owner_id` and `approval_id`. The signing password is read only during the signing subprocess and is never persisted in the Job database or artifact metadata.

The default path emits **Debug APK only**. It never reads a shared keystore or claims production signing unless the release prerequisites below are present. Release signing uses per-tenant keystore isolation, secret injection into a short-lived build process, and an explicit approval flow.

The final release path now follows that boundary. Set `HERMES_APK_SIGNING_KEY_DIR` to a directory outside project workspaces. For an owner identity, place a mode `0600` keystore at `<sha256(owner_id)[:32]>.jks` and its password in the matching `<sha256(owner_id)[:32]>.pass` file, also mode `0600`. The dashboard never returns these paths or values. It exposes the Release button only when the worker has `apksigner`, `zipalign`, Android SDK, Gradle, and the owner-specific material. The user must confirm the exact signing action in the conversation card before the worker starts.

## Emulator preview

The worker installs the generated package, launches `com.hermes.generated`, and captures `adb exec-out screencap -p`. If no emulator/device is available, the APK remains downloadable and the UI reports that preview is unavailable.

## Security boundaries

- Project workspaces are owner-scoped and created with mode `0700`.
- OpenCode receives a project-local home and no application credentials.
- APK download is authenticated through the existing dashboard API middleware.
- Artifacts are accepted only when the file is a valid ZIP/APK.
- The dashboard reports SHA-256 for integrity checking.
- No APK action appears as a sidebar or composer shortcut; semantic intent routing starts the workflow from normal conversation.

## OpenCode prerequisite for Android generation

Android project generation runs through the same OpenCode worker boundary used by website tasks. The production `Dockerfile` now installs the pinned `opencode-ai` CLI (`1.18.35`) into the Hermes Dashboard image, so a clean deployment no longer reaches the misleading `Complex website tasks are not available on this server` error merely because the binary is absent.

After pulling this change, rebuild the Dashboard/Gateway image before starting the stack:

```bash
COMPOSE_BAKE=false docker compose build gateway dashboard
./scripts/start_apk_stack.sh
```

The image must also receive a configured model provider/API key through the normal Hermes provider configuration. The OpenCode binary is installed in the image; credentials are never baked into it.
