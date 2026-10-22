# Mobile Manus UI ↔ Ethos compatibility findings

This report records the first reverse-engineering pass over the original Android artifact. It is deliberately an analysis and compatibility document; it does not replace the original APK with a new mobile UI.

## Artifact identity

- Artifact: `apps/ethos-android/Ethos_26.17.3_original-ui_base.apks`
- SHA-256: `d508bc42c1d65477ef052747f69bc7b5f2b3ad28ddbf99fb1790480540057bb9`
- Package: `com.ethos.previewx`
- Version: `26.17.3` / versionCode `413`
- Framework: Flutter (`libapp.so`, `libflutter.so`, `libdartjni.so`)
- Main activity: `tech.butterfly.app.MainActivity`
- ABI/density splits: `arm64-v8a`, `xxhdpi`
- Source status: no Dart/Flutter source is present in the repository; the executable Dart code is compiled into `libapp.so`.

## Original app callback surface

The decoded manifest contains these login/deep-link families:

- `webauth://` handled by `com.linusu.flutter_web_auth_2.CallbackActivity`.
- `manusapp*` and Manus HTTPS app links handled by the main activity.
- The binary contains `webauth://open?action=oauth-callback` and OAuth callback/error strings.

This means the original app already has a native-to-Flutter OAuth handoff. The Ethos flow should enter through an additive callback registration or a server-side compatibility route, not by replacing the whole UI.

## Network contract evidence extracted from the Flutter binary

The compiled binary contains these service authorities and operation paths:

- `https://api.manus.im`
- `/api/chat/getSessionV2`
- `/api/chat/getPresignedUploadUrl`
- `/api/chat/uploadComplete`
- `/api/chat/deleteSession`
- `/api/chat/requestVncOtp`
- `/api/terminals/ticket`
- `/api/terminals/ws`
- `application/graphql`
- `session.v1.*` and `user.v1.UserAuthPublicService/*` RPC names, including OAuth and session operations.

These strings are evidence of the protocol surface expected by the original Flutter client. They are not credentials and do not by themselves prove which calls are used on every screen.

## Ethos contract already present in the repository

Ethos currently exposes:

- `GET /auth/mobile/authorize`
- `POST /auth/mobile/token`
- `POST /auth/mobile/refresh`
- `GET /api/auth/me`
- `POST /api/auth/ws-ticket`
- `WebSocket /api/pty?ticket=<single-use-ticket>`
- Compatibility alias: `POST /api/terminals/ticket`
- Compatibility alias: `WebSocket /api/terminals/ws?ticket=<single-use-ticket>`
- Compatibility alias: `GET|POST /api/chat/getSessionV2`
- Compatibility event channel: `WebSocket /api/chat/events`

The WebSocket ticket is single-use and short-lived. The PTY channel carries terminal bytes and resize/control frames; the web client opens it after minting `/api/auth/ws-ticket`.

## Compatibility gap

The two sides are not wire-compatible by URL replacement alone:

1. The original Flutter client expects Manus REST/RPC names and a terminal ticket/WebSocket pair.
2. Ethos authenticates with PKCE and exposes a different mobile token contract.
3. Ethos chat currently uses `/api/pty`, while the original artifact references `/api/terminals/ticket` and `/api/terminals/ws`.
4. The original artifact includes protobuf/RPC message names for sessions and chat events; Ethos's browser chat uses PTY bytes and control sequences.

## Chosen least-invasive bridge

The next implementation unit is a compatibility adapter on the Ethos server, not a replacement mobile application:

```text
Original Manus-shaped request
    -> Ethos compatibility adapter
    -> Ethos session/agent runtime
    -> Manus-shaped response/event
    -> Original Flutter UI
```

The adapter will be implemented in this order:

1. Keep the original UI and package as the reference artifact.
2. Add an Ethos mobile callback/deep-link path alongside the existing `webauth://` path.
3. Add a server-side compatibility namespace for the minimum bootstrap calls: session identity, session list, and chat connection ticket.
4. Translate the original terminal ticket request into an Ethos single-use WS ticket.
5. Keep `/api/terminals/ws` as a route alias to the existing PTY bridge while capturing the actual original event framing; do not guess protobuf payloads from strings.
6. Map `getSessionV2` to the canonical Ethos session store, with optional session messages and strict profile/database scoping.
7. Add an opt-in `ethos-manus-v1` event envelope: `message.delta` → `chatDelta`, `message.complete` → `sessionNewMessage`, `message.start` → `assistantTyping`, and `error` → `statusUpdate`. RPC responses and the existing `/api/ws` wire remain unchanged.
8. Normalize mobile inbound methods `sendMessage`, `chat.send`, and `session.message.send` into the canonical `prompt.submit` RPC, mapping `sessionId` → `session_id` and `message/content` → `text`.
9. Verify the web-level mobile flow: authenticated WebSocket → `sendMessage` → `prompt.submit` → `assistantTyping` → `chatDelta` → `sessionNewMessage`, plus invalid-token rejection.
10. Add contract tests for every mapped request and for token/ticket replay rejection.

## Live provider verification

The real-provider smoke test passed on 2026-10-22 using an isolated `ETHOS_HOME`, the `openai-api` provider, and `gpt-5-mini`. A real mobile `sendMessage` created a session, reached `prompt.submit`, and returned the model response `LIVE_OK` through `sessionNewMessage`. See [`docs/live-mobile-chat-test-2026-10-22.md`](live-mobile-chat-test-2026-10-22.md) for the sanitized evidence.

## Current decision

Do not decompile and rewrite the Flutter UI, and do not create a parallel UI project. The original APK remains the UI baseline. Work now moves to the compatibility adapter and protocol capture needed to make that baseline talk to Ethos.
