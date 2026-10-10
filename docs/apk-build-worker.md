
## OpenCode prerequisite for Android generation

Android project generation runs through the same OpenCode worker boundary used by website tasks. The production `Dockerfile` now installs the pinned `opencode-ai` CLI (`1.18.35`) into the Hermes Dashboard image, so a clean deployment no longer reaches the misleading `Complex website tasks are not available on this server` error merely because the binary is absent.

After pulling this change, rebuild the Dashboard/Gateway image before starting the stack:

```bash
COMPOSE_BAKE=false docker compose build gateway dashboard
./scripts/start_apk_stack.sh
```

The image must also receive a configured model provider/API key through the normal Hermes provider configuration. The OpenCode binary is installed in the image; credentials are never baked into it.
