#!/usr/bin/env python3
"""Run isolated Python exercise tests."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_harness.programming_checks import main

if __name__ == '__main__':
    raise SystemExit(main())
