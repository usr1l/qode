#!/usr/bin/env python3
"""Qode command-line interface."""

import argparse
import os
import sys

from local_harness import HarnessError, RuntimeConfig
from local_harness.state import FRONTEND_BUSY_EXIT_CODE, FrontendBusyError


def _command_arguments(arguments):
    """Find an explicit command without treating an option's value as one."""
    index = 0
    while index < len(arguments):
        value = arguments[index]
        if value in ("--config", "--image", "-i"):
            index += 2
        elif value == "--no-alt-screen" or value.startswith(("--config=", "--image=")):
            index += 1
        else:
            if value in ("chat", "web", "resume"):
                return value, arguments[:index] + arguments[index + 1:]
            break
    return None, arguments


def _parser(command):
    parser = argparse.ArgumentParser(
        prog="qode" + (" " + command if command else ""),
        description="Start Qode in the native Codex terminal." if command != "web" else "Start the Qode web interface.",
        epilog="Commands: qode chat starts a new terminal session; qode resume continues one; qode web starts the browser interface.",
    )
    parser.add_argument("--config", help="Path to Qode's JSON configuration")
    if command == "web":
        parser.add_argument("--port", type=int, help="Web interface port (default: 8765)")
        parser.add_argument("--no-reload", action="store_true", help="Disable development code watching and browser reload")
    else:
        parser.add_argument("-i", "--image", action="append", default=[], metavar="FILE", help="Attach an image; repeat for multiple images")
        parser.add_argument("--no-alt-screen", action="store_true", help="Keep terminal output in the scrollback history")
        if command == "resume":
            selection = parser.add_mutually_exclusive_group()
            selection.add_argument("session_id", nargs="?", help="Session ID; omit to open the session picker")
            selection.add_argument("--last", action="store_true", help="Continue the most recent session")
        else:
            parser.add_argument("prompt", nargs="?", help="Optional initial prompt, quoted when it contains spaces")
    return parser


def main(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    command, arguments = _command_arguments(arguments)
    # A browser supervisor already running before the terminal migration starts
    # workers without an explicit command. Preserve that internal worker role.
    if command is None and os.environ.get("QODE_RELOAD_SUPERVISED") == "1":
        command = "web"
    parser = _parser(command)
    args = parser.parse_args(arguments)
    try:
        config = RuntimeConfig.from_env(args.config)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    try:
        if command == "web":
            if os.environ.get("QODE_RELOAD_SUPERVISED") == "1":
                from server import PORT, run_server
                return run_server(config, port=PORT if args.port is None else args.port,
                                  reload_enabled=not args.no_reload)

            from scripts.dev_server import main as supervise
            return supervise(arguments)

        from local_harness.terminal import run_terminal
        return run_terminal(config, prompt=getattr(args, "prompt", None), images=args.image,
                            resume=command == "resume", session_id=getattr(args, "session_id", None),
                            last=getattr(args, "last", False), no_alt_screen=args.no_alt_screen)
    except FrontendBusyError as exc:
        print(f"qode: error: {exc}", file=sys.stderr)
        return FRONTEND_BUSY_EXIT_CODE
    except (HarnessError, OSError, ValueError) as exc:
        print(f"qode: error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
