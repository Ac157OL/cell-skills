#!/usr/bin/env bash
# track.sh — Linux/macOS wrapper for the TopoInherit tracking service client

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLIENT_PY="${SCRIPT_DIR}/track_client.py"

if command -v python3 >/dev/null 2>&1; then
  exec python3 "${CLIENT_PY}" "$@"
fi

if command -v python >/dev/null 2>&1; then
  exec python "${CLIENT_PY}" "$@"
fi

echo "ERROR: python3/python is required to run ${CLIENT_PY}" >&2
exit 127
