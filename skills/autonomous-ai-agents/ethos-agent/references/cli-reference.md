# Ethos CLI Reference

Live sources when anything looks stale: `ethos --help`, `ethos <command> --help`,
https://ethos-agent.nousresearch.com/docs/reference/cli-commands

### Global Flags

```
ethos [flags] [command]        (no subcommand = interactive chat)

  --version, -V             Show version
  -z, --oneshot PROMPT      One-shot: print ONLY the final response (for scripts/pipes)
  -m MODEL  --provider P    Model/provider override for this invocation
  -t, --toolsets LIST       Comma-separated toolsets for this invocation
  --resume, -r SESSION      Resume session by ID or title
  --continue, -c [NAME]     Resume by name, or most recent session
  --worktree, -w            Isolated git worktree mode (parallel agents)
  --skills, -s SKILL        Preload skills (comma-separate or repeat)
  --profile, -p NAME        Use a named profile
  --yolo                    Skip dangerous command approval
  --tui / --cli             Force the Ink TUI / classic REPL
  --ignore-rules            Skip AGENTS.md/SOUL.md/memory/skill injection
  --safe-mode               Disable ALL customizations (troubleshooting)
  --pass-session-id         Include session ID in system prompt
```

### Chat

```
ethos chat [flags]
  -q, --query TEXT          Single query, non-interactive
  --image PATH              Attach a local image to a single query
  -Q, --quiet               Suppress banner, spinner, tool previews
  --checkpoints             Enable filesystem checkpoints (/rollback)
  --max-turns N             Cap tool-calling iterations
  --source TAG              Session source tag (default: cli)
```
(plus the global flags above)

### Configuration

```
ethos setup [section]      Wizard (model|tts|terminal|gateway|tools|agent)
ethos model                Interactive model/provider picker
ethos fallback [add|remove|list]  Fallback provider chain
ethos config [show|edit|get|set|unset|path|env-path|check|migrate]
ethos login / logout       OAuth sign-in / clear stored auth
ethos doctor [--fix]       Check dependencies and config
ethos status [--all]       Component status
```

### Tools & Skills

```
ethos tools [list|enable NAME|disable NAME]   Per-platform toolsets (curses UI with no args)

ethos skills list|browse|search QUERY|inspect ID
ethos skills install ID    Hub identifier OR a direct https://…/SKILL.md URL
ethos skills config        Enable/disable skills per platform
ethos skills check|update|uninstall|publish PATH
ethos skills tap add REPO  Add a GitHub repo as a skill source
ethos bundles              Skill bundles (one /<name> alias loads several skills)
```

### MCP Servers

```
ethos mcp add NAME (--url or --command) | remove | list | test NAME
ethos mcp catalog | install NAME     Curated catalog install
ethos mcp configure NAME             Toggle tool selection
ethos mcp serve                      Run Ethos as an MCP server
```
Details (transport, tool discovery, catalog): `references/native-mcp.md`.

### Gateway (Messaging Platforms)

```
ethos gateway run|install|start|stop|restart|status|setup
```

20+ platforms: Telegram, Discord, Slack, WhatsApp (Baileys + Business Cloud API), iMessage (Photon — `ethos photon setup`), Signal, Email, SMS, Matrix, Mattermost, Teams, LINE, SimpleX, ntfy, Google Chat, Home Assistant, DingTalk, Feishu, WeCom, Weixin, API Server, Webhooks. Open WebUI connects via the API Server adapter. Most adapters ship under `plugins/platforms/`.
Docs: https://ethos-agent.nousresearch.com/docs/user-guide/messaging/

### Sessions

```
ethos sessions list|browse|rename ID TITLE|delete ID|export OUT|prune|stats
```

### Cron / Webhooks

```
ethos cron list|create SCHED|edit ID|pause|resume|run ID|remove|status
    Schedules: '30m', 'every 2h', '0 9 * * *', ISO timestamp
ethos webhook subscribe NAME|list|remove NAME|test NAME
```
Webhook payloads/routes: `references/webhooks.md`.

### Profiles

```
ethos profile list|create NAME (--clone|--clone-all|--clone-from)|use|show|delete
ethos profile rename A B | alias NAME | export NAME | import FILE
```

### Credentials & Pools

```
ethos auth                 Interactive credential manager
ethos auth add [PROVIDER]  Add OAuth or API-key credential (nous, openai-codex, qwen-oauth, …)
ethos auth list|remove P IDX|reset PROVIDER|status
```
Multiple credentials per provider form a pool that rotates automatically and skips exhausted keys.

### Other

```
ethos desktop / gui        Native desktop app
ethos dashboard            Web admin panel + embedded chat (--stop / --status)
ethos proxy                OpenAI-compatible local proxy backed by an OAuth provider
ethos portal               Quick setup / sign in via Nous Portal
ethos kanban <verb>        Multi-agent work-queue board
ethos project              Named multi-folder workspaces
ethos skin list|use|set    Switch/tweak skins (see references/themes.md)
ethos pets <verb>          Pet mascots (see references/petdex.md)
ethos memory setup|status|off|reset   Memory provider
ethos secrets bitwarden|onepassword   External secret stores
ethos moa                  Mixture-of-Agents slots
ethos hooks / security / backup / import / checkpoints / console
ethos logs [-f] [errors]   View agent/error logs
ethos send                 One-off message through a gateway platform
ethos pairing / plugins / insights / journey / computer-use
ethos acp                  ACP server (IDE integration)
ethos completion bash|zsh|fish
ethos update / uninstall / claw migrate
```

Plugin- and provider-supplied subcommands (e.g. `ethos photon setup`) only appear once their plugin is installed/active.

### Where to Find Things

| Looking for... | Location |
|---|---|
| Config options | `ethos config edit` · [Configuration docs](https://ethos-agent.nousresearch.com/docs/user-guide/configuration) |
| Tools / toolsets | `ethos tools list` · [Tools reference](https://ethos-agent.nousresearch.com/docs/reference/tools-reference) |
| Skills catalog | `ethos skills browse` · [Skills catalog](https://ethos-agent.nousresearch.com/docs/reference/skills-catalog) |
| Provider setup | `ethos model` · [Providers guide](https://ethos-agent.nousresearch.com/docs/integrations/providers) |
| Env variables | `ethos config env-path` · [Env vars reference](https://ethos-agent.nousresearch.com/docs/reference/environment-variables) |
| Gateway logs | `~/.ethos/logs/gateway.log` (or `ethos logs`) |
| Sessions | `ethos sessions browse` (reads state.db) |
