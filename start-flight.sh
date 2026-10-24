#!/usr/bin/env bash
set -euo pipefail
HARNESS_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
echo 'Starting Local LLM Harness with its configured Codex runtime.'
echo 'Your local model server must already be running. No model will be loaded automatically.'
exec python3 "$HARNESS_DIR/flight_chat.py" "$@"
