# Contributing to Ethos AI

Thank you for contributing to **Ethos AI (Ethos Agent)**!

## Getting Started

1. Fork or branch from `main` using a descriptive branch name (for example, `feat/...` or `fix/...`).
2. Install Python and Node.js development dependencies:
   ```bash
   uv pip install -e ".[all,dev]"
   npm install
   ```

## Code Quality & Checks

Before opening a Pull Request, verify your changes locally:

- **Windows & Cross-Platform Safety Check:**
  ```bash
  python3 scripts/check-windows-footguns.py --all
  ```
  - Always pass `encoding="utf-8"` to `Path.read_text()`, `Path.write_text()`, and `subprocess.run(..., text=True)`.
  - Guard POSIX-only calls such as `os.getuid` or `os.killpg` using `getattr(os, ..., None)` so Windows remains supported.
- **Contributor Attribution:**
  If you are a first-time contributor, register your commit email under `contributors/emails/`:
  ```bash
  python3 scripts/add_contributor.py <your-email> <your-github-username>
  ```

## Pull Request Guidelines

- Keep PRs focused on a single feature or bug fix.
- Ensure all required CI checks pass before requesting a merge into `main`.
- Do not commit `.env` files, API keys, or personal draft notes to the repository root.
