#!/usr/bin/env python3
"""Compatibility entry point. Use qode or python3 cli.py for new commands."""

from cli import main


if __name__ == "__main__":
    raise SystemExit(main())
