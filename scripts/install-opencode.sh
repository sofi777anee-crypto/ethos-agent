#!/usr/bin/env bash
set -euo pipefail

# Install the official OpenCode CLI outside the repository.
# The installer chooses the platform release and updates the user's PATH.
# Source: https://opencode.ai/install

INSTALLER_URL="https://opencode.ai/install"
TMP_INSTALLER="$(mktemp)"
cleanup() {
  rm -f "$TMP_INSTALLER"
}
trap cleanup EXIT

command -v curl >/dev/null 2>&1 || {
  echo "curl is required to install OpenCode" >&2
  exit 1
}

curl --fail --silent --show-error --location "$INSTALLER_URL" --output "$TMP_INSTALLER"
chmod 700 "$TMP_INSTALLER"
exec bash "$TMP_INSTALLER"
