# Live mobile chat flow verification — 2026-10-22

## Scope

This verification exercised the real web WebSocket channel used by the mobile bridge:

```text
/api/chat/events
```

The run used a temporary `ETHOS_HOME` and did not modify the developer's persistent Ethos configuration. No API key or bearer credential was written to disk or included in the output.

## Real provider configuration

- Ethos provider: `openai-api`
- Model: `gpt-5-mini`
- API mode: `chat_completions`
- Provider request: real network request through the configured OpenAI-compatible endpoint
- Prompt: a short deterministic instruction requesting `LIVE_OK`

## Observed flow

1. Authenticated WebSocket connection accepted.
2. `gateway.ready` received.
3. `session.create` created a real lazy Ethos session.
4. Mobile `sendMessage` was sent through `/api/chat/events`.
5. The mobile adapter translated it into the canonical `prompt.submit` request.
6. Ethos returned the RPC acknowledgement with `status: streaming`.
7. The live gateway emitted `sessionInfoUpdate` and `assistantTyping`.
8. The real model completed the turn.
9. The mobile channel emitted `sessionNewMessage` with the actual response text:

```text
LIVE_OK
```

The run also emitted normal live gateway events such as `sessions.changed`, `session.title`, `thinking.delta`, and `reasoning.available`.

This particular short provider response did not produce a separate `chatDelta` frame before completion; the final `sessionNewMessage` was received correctly. The deterministic protocol test still covers the `chatDelta` mapping when a provider emits incremental message deltas.

## Result

**PASS** — a real Ethos agent turn completed through the mobile web channel using a real model provider. The response was not mocked, and the final response arrived through the compatibility event bridge.

The existing simulated WebSocket tests remain separate and continue to validate deterministic protocol behavior. This document records the live-provider smoke test only.
