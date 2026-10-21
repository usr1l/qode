#!/usr/bin/env bash
set -euo pipefail
FLIGHT_KIT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
export PATH="/home/tkny/.lmstudio/bin:$PATH"
echo 'Starting your local Qwen setup...'
lms daemon up
if ! lms ps --json | python3 -c 'import json,sys; sys.exit(0 if any(m.get("identifier")=="qwen" for m in json.load(sys.stdin)) else 1)'; then
    lms load qwen3.5-9b --gpu off --context-length 65536 --identifier qwen
fi
lms server start --port 1234 --bind 127.0.0.1
if python3 -c 'import urllib.request; r=urllib.request.urlopen("http://127.0.0.1:8765",timeout=2); assert b"Local Qwen chat" in r.read(200000)' 2>/dev/null; then
    echo 'The browser helper is already running. Open http://127.0.0.1:8765'
else
    exec python3 "$FLIGHT_KIT_DIR/flight_chat.py"
fi
