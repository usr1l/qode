#!/usr/bin/env python3
"""Bounded JSON bridge for the authenticated native web settings extension."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_harness.profile_store import bridge_request

if __name__ == '__main__':
    try:
        if len(sys.argv) != 2:
            raise ValueError('One configuration path is required')
        raw = sys.stdin.buffer.read(65537)
        if len(raw) > 65536:
            raise ValueError('Model settings request is too large')
        result = bridge_request(sys.argv[1], json.loads(raw))
        print(json.dumps({'result': result}, allow_nan=False))
    except (OSError, ValueError, TypeError) as exc:
        print(json.dumps({'error': str(exc)}))
        sys.exit(1)
