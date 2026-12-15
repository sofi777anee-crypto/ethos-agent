# Security Policy — Ethos AI

## Reporting a Vulnerability

If you discover a security vulnerability in **Ethos AI (Ethos Agent)**, please report it responsibly through GitHub Security Advisories or by contacting the repository maintainers directly. Do **not** open a public issue with exploit details.

## Security Best Practices

- **Credentials & API Keys:** Never commit `.env` files, tokens, or private keys. Use `.env.example` as a template only.
- **Sandboxed Code Execution:** When running untrusted code or browser automation, use one of the isolated execution backends (Docker, SSH, Modal, Daytona, or Vercel Sandbox) rather than the local host environment.
- **Dependency Pinning:** Core Python dependencies in `pyproject.toml` and `uv.lock` are pinned to exact versions to reduce supply-chain risk.
