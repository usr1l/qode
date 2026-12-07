#!/usr/bin/env python3
"""Private native-browser supervisor; use qode web to control it."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_harness.web_service import serve

if __name__ == '__main__':
    raise SystemExit(serve(sys.argv[1]))
