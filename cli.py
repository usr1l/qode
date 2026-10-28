#!/usr/bin/env python3
"""Qode command-line interface."""

import argparse
import os
import sys

from local_harness import RuntimeConfig
from server import PORT, run_server


def main(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(prog="qode", description=__doc__)
    parser.add_argument("--config", help="Path to the application's JSON configuration")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--no-reload", action="store_true", help="Disable development code watching and browser reload")
    args = parser.parse_args(arguments)
    if os.environ.get("QODE_RELOAD_SUPERVISED") == "1":
        config = RuntimeConfig.from_env(args.config)
        return run_server(config, port=args.port, reload_enabled=not args.no_reload)

    from scripts.dev_server import main as supervise
    return supervise(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
