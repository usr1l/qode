#!/usr/bin/env python3
"""One bounded JSON request to the shared browser; no model invocation."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_harness.browser import request

if __name__ == '__main__':
    try:
        raw = sys.stdin.buffer.read(65537)
        if len(raw) > 65536:
            raise ValueError('Browser request exceeds 64 KiB')
        result = request(sys.argv[1], sys.argv[2], json.loads(raw))
        print(json.dumps(result, ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({'error': str(exc)}))
        sys.exit(1)
