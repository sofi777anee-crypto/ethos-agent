# Ethos Motion — EM v1

This provider exposes the local video/audio runtime under the user-facing Ethos identity:

- Display name: `Ethos Motion`
- Release code: `EM v1`
- Provider key: `ethos_motion_local`
- Local output: 768p video with synchronized stereo audio

The upstream checkpoint identifier is kept only for runtime compatibility and is not used as the user-facing provider name.

## Local runtime

Ethos Motion uses an OpenAI-compatible local `/v1/videos` server. The default endpoint is:

```text
http://127.0.0.1:30010/v1
```

The runtime is never installed or started silently. Before enabling local setup, configure commands appropriate for the host GPU, operating system, SGLang version, and accepted model license:

```bash
export ETHOS_VIDEO_RUNTIME_INSTALL_COMMAND='your-reviewed-install-command'
export ETHOS_VIDEO_RUNTIME_START_COMMAND='your-reviewed-background-server-command'
```

The commands run only after the user approves the dashboard setup action, inside the user-scoped runtime directory exposed as `$ETHOS_VIDEO_RUNTIME_ROOT`.

The setup API is:

```text
GET  /api/ethos-motion/runtime
POST /api/ethos-motion/runtime/install  {"approved": true}
```

After the server is ready, configure the endpoint if needed:

```bash
export ETHOS_H3_BASE_URL=http://127.0.0.1:30010/v1
```

Then choose **Ethos Motion (EM v1)** from `ethos tools`, or set:

```yaml
video_gen:
  provider: ethos_motion_local
```

The provider uses `/v1/videos` create, poll, and content endpoints. The technical checkpoint name and its license remain applicable even though the user-facing name is Ethos Motion.
