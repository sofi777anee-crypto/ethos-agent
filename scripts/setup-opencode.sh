#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="${HOME}/.opencode/bin:${PATH}"

if ! command -v opencode >/dev/null 2>&1; then
  bash "${ROOT_DIR}/scripts/install-opencode.sh"
  export PATH="${HOME}/.opencode/bin:${PATH}"
fi

command -v opencode >/dev/null 2>&1 || {
  echo "OpenCode installation completed but the CLI is not on PATH" >&2
  exit 1
}

printf 'OpenCode ready: '
opencode --version
