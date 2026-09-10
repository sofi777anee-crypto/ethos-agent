# Ethos Browser Operator

This directory contains the first real Browser Operator implementation for Ethos: a Chromium Manifest V3 extension plus a loopback WebSocket bridge. It follows the same product pattern as Manus Browser Operator: explicit authorization, a dedicated task tab, and user takeover without writing code.

## Components

- `extension/`: loadable Chrome/Chromium extension.
- `bridge/server.py`: local-only WebSocket relay on `127.0.0.1:8765`.
- `run-bridge.sh`: starts the bridge with Ethos' Python environment.

No browser API key is required. The bridge generates a local token at `~/.hermes/browser-operator-token` for future dashboard/CLI clients; the extension connects over loopback and does not require the user to copy it.

## Run the bridge

```bash
cd /home/ubuntu/hermes-agent
./browser_operator/run-bridge.sh
```

If the bridge is already running, the command reports that state and exits safely; it does not start a conflicting second listener.

The bridge binds only to loopback, so it is not exposed to the public dashboard URL.

## Load the extension

1. Open `chrome://extensions` or `edge://extensions`.
2. Enable **Developer mode**.
3. Select **Load unpacked**.
4. Choose the absolute directory `browser_operator/extension`.
5. Open the extension popup and press **Connect to Ethos**.
6. Press **Authorize this browser** once for the current browser profile.

The popup exposes **Take over manually** and **Return control to Ethos**. The bridge protocol also supports `task.open`, `task.takeover`, `task.return_control`, and `task.close` for dashboard integration.

## Bridge protocol

A dashboard client connects to `ws://127.0.0.1:8765/ws?token=<token>` and sends `{"type":"dashboard.hello"}`. It may then send:

- `{"type":"operator.authorize"}`
- `{"type":"task.open","url":"https://example.com","name":"Example task"}`
- `{"type":"task.takeover"}`
- `{"type":"task.return_control"}`
- `{"type":"task.close"}`

The extension sends state events such as `operator.authorized`, `task.opened`, `task.mode`, `task.closed`, and `operator.denied` back through the bridge.

## Security model

The bridge listens on loopback only. Authorization is explicit and stored per Chrome profile. The extension never sends page passwords or page contents to the bridge; it only relays operator state and task-control commands. The next integration step is to connect the Ethos dashboard session to this protocol and pause the active agent turn while `mode` is `user`.
