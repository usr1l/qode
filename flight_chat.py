#!/usr/bin/env python3
"""Compatibility entry point for the browser interface. Prefer qode web."""

import sys

from cli import main as qode_main


def main(argv=None):
    return qode_main(["web", *(sys.argv[1:] if argv is None else argv)])


if __name__ == "__main__":
    raise SystemExit(main())
