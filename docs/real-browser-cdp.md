# Real Browser via CDP

Hermes can attach its browser tools to an already-running Chromium-family browser through the Chrome DevTools Protocol (CDP). This lets the agent use the browser's existing tabs, profile, cookies, and logged-in sessions instead of spawning an isolated browser.

> **Security:** CDP grants control over every page and logged-in session exposed by the browser. Keep the debugging endpoint bound to `127.0.0.1`; do not expose port `9222` publicly.

## Enable the connection

Start Chromium/Chrome with remote debugging enabled, or use a browser instance that already exposes CDP on port `9222`. Then configure Hermes:

```bash
hermes config set browser.cdp_url http://127.0.0.1:9222
```

The setting is stored in `~/.hermes/config.yaml` and applies to future agent sessions. Verify that the endpoint is reachable:

```bash
curl http://127.0.0.1:9222/json/version
curl http://127.0.0.1:9222/json/list
```

The first command should report a Chromium-family browser and the second should list the currently open tabs.

## Use it from Hermes

Start a new Hermes session after changing the setting. Browser operations will attach to the existing CDP browser. The CLI also exposes:

```text
/browser connect
/browser status
```

Use `/browser status` to confirm that the live browser connection is active before asking the agent to navigate or interact with a website.

## Current environment

The development environment used for this checkout has Chromium listening on `127.0.0.1:9222`. The connection was verified with Chrome 151 and one active dashboard tab. The project-level setting is intentionally documented rather than committed as a secret or exposed network service; the actual runtime setting remains in the user's Hermes configuration.

## Troubleshooting

If Hermes cannot attach, confirm that the browser is running, that `curl http://127.0.0.1:9222/json/version` succeeds, and that no other process is using the port. If the browser is restarted with a different debugging port, update `browser.cdp_url` accordingly. To detach and return to the default browser backend, clear the value:

```bash
hermes config set browser.cdp_url ""
```

For a real-profile workflow without an existing CDP endpoint, use the `browser.use_real_profile` setting instead; that workflow snapshots the active Chromium profile and does not control the already-running browser.

