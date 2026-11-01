#!/usr/bin/env python3
"""Qode command-line interface."""

import argparse
import os
import sys
import subprocess

from local_harness import HarnessError, RuntimeConfig
from local_harness.state import FRONTEND_BUSY_EXIT_CODE, FrontendBusyError
from local_harness.terminal_text import terminal_text


def _command_arguments(arguments):
    """Find an explicit command without treating an option's value as one."""
    index = 0
    while index < len(arguments):
        value = arguments[index]
        if value in ("--config", "--image", "-i", "--harness"):
            index += 2
        elif value == "--no-alt-screen" or value.startswith(("--config=", "--image=", "--harness=")):
            index += 1
        else:
            if value in ("chat", "web", "resume", "setup", "doctor", "harness", "server", "models", "load", "unload", "model"):
                return value, arguments[:index] + arguments[index + 1:]
            break
    return None, arguments


def _parser(command):
    parser = argparse.ArgumentParser(
        prog="qode" + (" " + command if command else ""),
        description="Qode setup, shared model management, and selectable terminal chat." if command != "web" else "Start the Codex-backed Qode web interface.",
        epilog="Commands: setup, doctor, harness list/select/configure/verify, server start/status, models, load, unload, model recover, chat, resume, web. qode defaults to built-in chat. qode web uses Codex.",
    )
    parser.add_argument("--config", help="Path to Qode's JSON configuration")
    if command in {"harness", "server", "model"}:
        parser.add_argument("action", choices={"harness": ["list", "select", "configure", "verify"], "server": ["start", "status"], "model": ["recover"]}[command])
        if command == "harness":
            parser.add_argument("name", nargs="?")
            parser.add_argument("--tools", action="store_true", help="Include a file-read tool probe in harness verify")
        elif command == "model":
            parser.add_argument("--confirm-stopped", action="store_true", help="Confirm you stopped unresolved work in LM Studio")
    elif command in {"load", "unload"}:
        parser.add_argument("target", nargs="?", metavar="MODEL" if command == "load" else "INSTANCE")
        if command == "load":
            parser.add_argument("--accept-warnings", action="store_true", help="Accept the displayed memory assessment warnings")
    elif command == "setup":
        parser.add_argument("--no-path", action="store_true", help="Skip launcher and PATH registration")
    elif command in {"doctor", "models"}:
        pass
    elif command == "web":
        parser.add_argument("--port", type=int, help="Web interface port (default: 8765)")
        parser.add_argument("--no-reload", action="store_true", help="Disable development code watching and browser reload")
    else:
        parser.add_argument("--harness", help="Override the saved terminal harness for this launch")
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
        from local_harness.config import saved_settings
        editing_settings = command == "setup" or command == "harness" and args.action in {"select", "configure"}
        config = saved_settings(args.config) if editing_settings else RuntimeConfig.from_env(args.config)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    try:
        if command == "setup":
            from local_harness.setup_workflow import guided_setup
            return guided_setup(args.config, register_path=not args.no_path)
        if command == "doctor":
            from local_harness.installation import doctor
            return doctor(config)
        if command == "server":
            from local_harness.installation import server_command
            return server_command(config, args.action)
        if command == "harness":
            from local_harness.harnesses import print_harnesses, choose_harness
            if args.tools and args.action != "verify":
                raise ValueError("--tools applies only to qode harness verify")
            if args.action == "list":
                if args.name:
                    raise ValueError("harness list takes no name")
                print_harnesses(config)
                return 0
            if args.action == "verify":
                from local_harness.harness_verification import verify_harness
                return verify_harness(config, args.name, tools=args.tools)
            from local_harness.config import save_settings
            if args.action == "configure":
                from local_harness.harness_profiles import configure_harness
                configured = configure_harness(config, args.name)
                save_settings(configured, args.config)
                print("Harness configuration saved; default remains " + configured.terminal_harness)
                return 0
            selected = choose_harness(saved_settings(args.config), args.name)
            save_settings(selected, args.config)
            print("Default terminal harness: " + selected.terminal_harness)
            return 0
        if command in {"models", "load", "unload", "model"}:
            from local_harness.model_commands import run_model_command
            return run_model_command(config, "recover" if command == "model" else command,
                                     getattr(args, "target", None), getattr(args, "accept_warnings", False),
                                     confirm_stopped=getattr(args, "confirm_stopped", False))
        if command == "web":
            if os.environ.get("QODE_RELOAD_SUPERVISED") == "1":
                from server import PORT, run_server
                return run_server(config, port=PORT if args.port is None else args.port,
                                  reload_enabled=not args.no_reload)

            from scripts.dev_server import main as supervise
            return supervise(arguments)

        from local_harness.harnesses import launch
        return launch(config, harness=args.harness, prompt=getattr(args, "prompt", None), images=args.image,
                            resume=command == "resume", session_id=getattr(args, "session_id", None),
                            last=getattr(args, "last", False), no_alt_screen=args.no_alt_screen)
    except FrontendBusyError as exc:
        print(terminal_text(f"qode: error: {exc}"), file=sys.stderr)
        return FRONTEND_BUSY_EXIT_CODE
    except (HarnessError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(terminal_text(f"qode: error: {exc}"), file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\nqode: stopped", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
