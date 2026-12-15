# Ethos AI (Ethos Agent)

**Ethos AI** is a self-learning, multi-interface AI agent platform built with Python and TypeScript. It combines an interactive CLI/TUI, a web dashboard with live task-activity tracking, a multi-platform messaging gateway, scheduled automation, and sandboxed execution environments.

## Key Features

- **Core Agent Engine (`run_agent.py`, `agent/`):** Modular `AIAgent` architecture with streaming responses, live task-activity tracking, session sharing, and state persistence (`ethos_state*.py` backed by SQLite WAL).
- **Interactive CLI & TUI (`cli.py`, `ethos_cli/`, `ui-tui/`):** `prompt_toolkit`-based terminal interface with slash commands, autocompletion, keyboard shortcuts, and integrated web API routers (`ethos_cli/web_routers/`).
- **Web Dashboard (`web/`):** Browser-based workspace featuring a live task-activity sheet, session sharing, task checkpoints, and progress endpoints.
- **Messaging Gateway (`gateway/`):** Connect Ethos AI to **Telegram, Discord, Slack, WhatsApp, and Signal**, plus automated background scheduling (`cron/`).
- **7 Execution Environments:** Run tasks across **Local, Docker, SSH, Singularity, Modal, Daytona, and Vercel Sandbox** backends.
- **Tools, Skills & MCP (`tools/`, `skills/`, `mcp_serve.py`):** Built-in code execution, browser automation (`browser_operator/`), extensible skills, and Model Context Protocol (MCP) server support.
- **Desktop & Mobile (`apps/`, `apk_worker/`):** Desktop app support (`apps/desktop`) and Android client (`apps/ethos-android`) with a dedicated APK build/signing worker (`apk_worker/`).
- **Multi-Provider LLM Support (`.env.example`):** Configurable API keys and routing for Gemini, OpenRouter, Fireworks, NovitaAI, Ollama Cloud, z.ai/GLM, Kimi, Arcee AI, MiniMax, and OpenCode Zen.

## Requirements

- **Python:** `>=3.11,<3.14` (managed via `uv` or `pip`)
- **Node.js:** `22`, `24`, or `26` (for `web/`, `ui-tui/`, and `apps/*` workspaces)
- **OS Support:** Linux, macOS, WSL2, Windows, and Android (Termux via `constraints-termux.txt`)

## Quick Start

### 1. Clone and Configure Environment

```bash
git clone https://github.com/sofi777anee-crypto/ethos-agent.git
cd ethos-agent
cp .env.example .env
```

Edit `.env` to add your preferred model provider API keys (for example, Gemini or OpenRouter).

### 2. Install Dependencies

Using `uv` (recommended):

```bash
uv pip install -e ".[all,dev]"
```

For Node.js workspaces (`web`, `ui-tui`, `apps/*`):

```bash
npm install
```

### 3. Run Ethos AI

- **Interactive CLI:**
  ```bash
  python3 cli.py
  ```
- **Docker Compose (`gateway`, `dashboard`, `apk-worker`):**
  ```bash
  docker compose up --build
  ```

## Project Structure

- `agent/` — Core agent mixins, verification, monitoring, and transports
- `ethos_cli/` — CLI subcommands, local runtime, observability, and FastAPI web routers
- `web/` & `ui-tui/` — Web dashboard and terminal UI workspaces
- `gateway/` & `cron/` — Messaging platform integrations and scheduled jobs
- `tools/`, `skills/`, `plugins/` — Agent tools, reusable skills, and platform plugins
- `apps/` & `apk_worker/` — Desktop, Android client, and APK build worker
- `docs/` — Additional technical documentation

## License

This project is licensed under the **MIT License**. See `LICENSE` for details.
