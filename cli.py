#!/usr/bin/env python3
"""Qode command-line interface."""

import argparse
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
        if value in ("--config", "--image", "-i"):
            index += 2
        elif value in ("--no-open", "--no-web", "--json", "--plain", "--details", "--hint", "--solve", "--answer", "--fast", "--next-line-hint", "--next-line") or value.startswith(("--config=", "--image=")):
            index += 1
        else:
            if value == '/resume':
                return 'resume', arguments[:index] + arguments[index + 1:]
            if value in ("chat", "tutor", "web", "browser", "resume", "setup", "doctor", "harness", "server", "models", "load", "unload", "model", "skills"):
                return value, arguments[:index] + arguments[index + 1:]
            break
    return None, arguments


def _parser(command):
    parser = argparse.ArgumentParser(
        prog="qode" + (" " + command if command else ""),
        description="Qode setup, shared model management, and DeepSeek Harness." if command != "web" else "Start DeepSeek Harness locally.",
        epilog="Commands: setup, doctor, harness configure/verify/evaluate/capacity, skills check, server start/status/stop, models, load, unload, model recover, chat, tutor, resume, web, browser install/open/status/stop. qode opens terminal chat. qode web opens the web app. qode chat PROMPT runs one task.",
    )
    parser.add_argument("--config", help="Path to Qode's JSON configuration")
    if command == 'skills':
        parser.add_argument('action', choices=['check', 'list'])
        parser.add_argument('name', nargs='?', metavar='NAME')
        parser.add_argument('--report', help='Explicit capability evaluation report to inspect')
        parser.add_argument('--session', help='Inspect the live native scope of an idle terminal session')
        parser.add_argument('--json', action='store_true', help='Print the versioned preflight result')
    elif command == 'browser':
        parser.add_argument('action', choices=['install', 'open', 'start', 'status', 'stop'])
        parser.add_argument('url', nargs='?')
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument('--headless', dest='headless', action='store_const', const=True, default=None)
        mode.add_argument('--headed', dest='headless', action='store_const', const=False,
                          help='Open a visible Linux browser window; requires a desktop display')
    elif command in {"harness", "server", "model"}:
        parser.add_argument("action", choices={"harness": ["configure", "verify", "evaluate", "capacity"], "server": ["start", "status", "stop"], "model": ["recover"]}[command])
        if command == "harness":
            parser.add_argument("name", nargs="?", choices=["deepseek"], default="deepseek")
            parser.add_argument("--tools", action="store_true", help="Include a file-read tool probe in harness verify")
            from local_harness.harness_evaluation import add_evaluation_arguments
            add_evaluation_arguments(parser)
            parser.add_argument('--context-tokens', type=int, help='Capacity target per active chat, including output')
            parser.add_argument('--concurrency', type=int, choices=[1, 2, 4], help='Capacity requests within one measured cell')
            parser.add_argument('--workload', choices=['short', 'sustained', 'asymmetric', 'near-full', 'all'])
            parser.add_argument('--output-tokens', type=int, help='Capacity output reservation per request')
            parser.add_argument('--fill-fraction', type=float, help='Capacity near-full input fraction, 0.5 through 0.98')
            parser.add_argument('--backend-evidence', help='Explicit versioned backend slot evidence path')
            from local_harness.model_profiles import REASONING_EFFORTS
            parser.add_argument('--reasoning-effort', choices=REASONING_EFFORTS,
                                help='Capacity reasoning override; default retains the provider default')
            parser.set_defaults(suite=None, surface=None)
        elif command == "server":
            parser.description = ("Manage LM Studio on the configured host. Stop shuts down HTTP, "
                                  "unloads all models and quits llmster. Quit the desktop app manually.")
            parser.add_argument("--bind", metavar="ADDRESS", help="Server interface IP for this start only")
        elif command == "model":
            parser.add_argument("--confirm-stopped", action="store_true", help="Confirm you stopped unresolved work in LM Studio")
    elif command in {"load", "unload"}:
        parser.add_argument("target", nargs="?", metavar="MODEL" if command == "load" else "INSTANCE")
        if command == "load":
            parser.add_argument("--accept-warnings", action="store_true", help="Accept the displayed memory assessment warnings")
    elif command == "setup":
        parser.add_argument("--no-path", action="store_true", help="Skip launcher and PATH registration")
    elif command == "models":
        parser.add_argument("--details", action="store_true", help="Show exact model keys, instance IDs and reported load settings")
    elif command == "doctor":
        pass
    elif command == "web":
        parser.add_argument("--port", type=int, help="Port for a new server (default: saved web_port, otherwise 8765)")
        parser.add_argument("--no-open", action="store_true", help="Print the browser address without opening it")
        control = parser.add_mutually_exclusive_group()
        control.add_argument('--status', action='store_true', help='Show the managed browser server and its address')
        control.add_argument('--stop', action='store_true', help='Stop the managed browser server when inference is idle')
        control.add_argument('--foreground', action='store_true', help='Run a dedicated foreground server; Ctrl+C stops it')
    else:
        if command == "tutor":
            parser.add_argument('--fast', action='store_true', help='Use one tool-free prediction with --hint and a question or screenshot')
            depth = parser.add_mutually_exclusive_group()
            depth.add_argument("--answer", action="store_true", help="Give only the code or direct answer")
            depth.add_argument("--hint", action="store_true", help="Give one short hint in at most 192 output tokens")
            depth.add_argument("--next-line-hint", dest="line_step", action="store_const", const="next-line-hint",
                               help="Give one clue about the next line of your partial code")
            depth.add_argument("--next-line", dest="line_step", action="store_const", const="next-line",
                               help="Reveal exactly the next line of your partial code")
            depth.add_argument("--solve", action="store_true", help="Give a code-first worked solution in at most 768 output tokens")
        parser.add_argument("-i", "--image", action="append", default=[], metavar="FILE", help="Read screenshot text locally" if command == "tutor" else "Use qode tutor --image for local screenshot OCR, or attach images in qode web")
        parser.add_argument("--no-open", action="store_true", help="Do not open a browser")
        parser.add_argument("--json", action="store_true", help="Emit native headless events, including the session ID")
        parser.add_argument("--plain", action="store_true", help="Use the simple scrollback terminal interface")
        parser.add_argument('--no-web', action='store_true', help='Skip automatic browser-server startup for this terminal')
        if command == "resume":
            selection = parser.add_mutually_exclusive_group()
            selection.add_argument("session_id", nargs="?", help="Session ID; omit to open the session picker")
            selection.add_argument("--last", action="store_true", help="Unsupported; select a session in DeepSeek web")
            parser.add_argument("--prompt", help="Continue this DeepSeek session with a headless task")
        else:
            parser.add_argument("prompt", nargs="?", help="Optional initial prompt, quoted when it contains spaces")
    return parser


def main(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    command, arguments = _command_arguments(arguments)
    parser = _parser(command)
    args = parser.parse_args(arguments)
    try:
        from local_harness.config import saved_settings
        editing_settings = command == "setup" or command == "harness" and args.action == "configure"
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
        if command == 'skills':
            import json
            from pathlib import Path
            from local_harness.skill_preflight import check_skill, format_skill_check, list_skills, format_skill_list
            if args.action == 'check' and not args.name:
                raise ValueError('Usage: qode skills check NAME')
            if args.action == 'list' and (args.name is not None or args.report is not None):
                raise ValueError('Skill listing accepts no skill name or evaluator report; select a name with skills check.')
            if args.session:
                from local_harness.terminal_control import native_control_request
                result = native_control_request(config, workspace=str(Path.cwd()), session_id=args.session,
                                                operation='skill-list' if args.action == 'list' else 'skill-check', skill_name=args.name,
                                                report_path=args.report)['result']
            else:
                result = (list_skills(config, workspace=str(Path.cwd())) if args.action == 'list'
                          else check_skill(config, args.name, workspace=str(Path.cwd()), report_path=args.report))
            formatter = format_skill_list if args.action == 'list' else format_skill_check
            print(json.dumps(result, ensure_ascii=False) if args.json else formatter(result))
            return 1 if result['status'] in ('blocked', 'not-found', 'invalid-metadata') else 0
        if command == 'browser':
            from local_harness.browser import command as browser_command
            if args.url is not None and args.action not in ('open', 'start'):
                raise ValueError('A URL applies only to qode browser open/start.')
            if args.headless is not None and args.action not in ('open', 'start'):
                raise ValueError('Browser mode applies only to qode browser open/start.')
            return browser_command(config, args.action, args.url, args.headless)
        if command == "server":
            from local_harness.installation import server_command
            if args.bind is not None:
                if args.action != "start":
                    raise ValueError("--bind applies only to qode server start")
                from dataclasses import replace
                config = replace(config, lms_server_bind=args.bind)
            return server_command(config, args.action)
        if command == "harness":
            if args.tools and args.action != "verify":
                raise ValueError("--tools applies only to qode harness verify")
            if args.action != 'evaluate' and (args.suite is not None or args.surface is not None
                                              or args.max_case_requests is not None):
                raise ValueError('Evaluation options apply only to qode harness evaluate')
            if args.action not in ('evaluate', 'capacity') and (args.execute_live or args.output is not None):
                raise ValueError('--execute-live and --output apply only to explicit evaluations')
            capacity_options = (args.context_tokens, args.concurrency, args.workload, args.output_tokens,
                                args.fill_fraction, args.backend_evidence, args.reasoning_effort)
            if args.action != 'capacity' and any(value is not None for value in capacity_options):
                raise ValueError('Capacity options apply only to qode harness capacity')
            if args.action == 'capacity':
                from local_harness.capacity_evaluation import evaluate_capacity
                return evaluate_capacity(config,
                    context_tokens=131072 if args.context_tokens is None else args.context_tokens,
                    concurrency=2 if args.concurrency is None else args.concurrency,
                    workload=args.workload or 'all',
                    output_tokens=1024 if args.output_tokens is None else args.output_tokens,
                    fill_fraction=.90 if args.fill_fraction is None else args.fill_fraction,
                    execute_live=args.execute_live, output=args.output, backend_evidence=args.backend_evidence,
                    reasoning_effort=args.reasoning_effort or 'auto')
            if args.action == 'evaluate':
                from local_harness.harness_evaluation import evaluate_harness
                return evaluate_harness(config, suite=args.suite or 'core', surface=args.surface or 'terminal',
                                        execute_live=args.execute_live, output=args.output,
                                        max_case_requests=args.max_case_requests)
            if args.action == "verify":
                from local_harness.harness_verification import verify_harness
                return verify_harness(config, args.name, tools=args.tools)
            from local_harness.config import save_settings
            if args.action == "configure":
                from local_harness.harness_profiles import configure_harness
                from dataclasses import replace
                configured = replace(configure_harness(config, "deepseek"), terminal_harness="deepseek")
                save_settings(configured, args.config)
                print("DeepSeek configuration saved.")
                return 0
        if command in {"models", "load", "unload", "model"}:
            from local_harness.model_commands import run_model_command
            return run_model_command(config, "recover" if command == "model" else command,
                                     getattr(args, "target", None), getattr(args, "accept_warnings", False),
                                     confirm_stopped=getattr(args, "confirm_stopped", False),
                                     details=getattr(args, "details", False))
        from local_harness.deepseek_launch import launch
        if command == "web":
            from local_harness.web_commands import run_web
            return run_web(config, port=args.port, no_open=args.no_open, status=args.status,
                           stop=args.stop, foreground=args.foreground)
        thread_settings = None
        fast_hint = {}
        if command == 'tutor':
            from local_harness.screenshot_ocr import tutor_prompt
            from local_harness.tutor_instructions import answer_thread_settings, hint_thread_settings, solve_thread_settings
            if args.fast:
                if not args.hint or not (args.prompt or args.image):
                    raise ValueError("--fast requires --hint and a question or screenshot")
                fast_hint = {'fast_tutor_hint': True}
            if args.prompt is None and not (args.image or args.solve):
                if args.json:
                    raise ValueError("--json requires a tutor question or screenshot")
                from local_harness.terminal_chat import run_terminal
                mode = args.line_step or ("hint" if args.hint else "answer" if args.answer else "full")
                return run_terminal(config, plain=args.plain, start_browser=not args.no_web, tutor_mode=mode)
            args.prompt = tutor_prompt(args.prompt, args.image, hint=args.hint, solve=args.solve,
                                       answer=args.answer, line_step=args.line_step)
            if args.hint or args.line_step:
                thread_settings = hint_thread_settings
            elif args.solve:
                thread_settings = solve_thread_settings
            elif args.answer:
                thread_settings = answer_thread_settings
        elif args.image:
            raise ValueError("Attach images in DeepSeek's web composer; CLI attachments are not supported.")
        if command == 'resume':
            if args.last:
                raise ValueError('Use qode resume to choose a conversation, or qode resume ID')
            if args.prompt and not args.session_id:
                raise ValueError('Headless resume requires a DeepSeek session ID')
            if args.prompt is None:
                if args.json:
                    raise ValueError('--json requires a task: qode resume ID --prompt TEXT')
                from local_harness.deepseek_launch import validate_session_id
                from local_harness.terminal_chat import run_terminal
                initial = '/resume ' + validate_session_id(args.session_id) if args.session_id else '/chats'
                return run_terminal(config, plain=args.plain, start_browser=not args.no_web, initial_command=initial)
        if command is None and args.prompt is None:
            if args.json:
                raise ValueError('--json requires a task: qode chat --json "your task"')
            from local_harness.terminal_chat import run_terminal
            return run_terminal(config, plain=args.plain, start_browser=not args.no_web)
        if args.no_web:
            raise ValueError('--no-web applies only to interactive qode without a task prompt')
        if args.plain:
            raise ValueError('--plain applies only to interactive qode without a task prompt')
        if command == "chat" and (args.prompt is None or not args.prompt.strip()):
            raise ValueError('qode chat needs a task; use qode for interactive terminal chat')
        if command == "tutor" and not args.json and all(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)):
            from local_harness.terminal_chat import run_streaming_tutor
            return run_streaming_tutor(config, prompt=args.prompt, thread_settings=thread_settings, **fast_hint)
        return launch(config, prompt=args.prompt, session_id=getattr(args, "session_id", None),
                      web=args.prompt is None, no_open=args.no_open, json_events=args.json, thread_settings=thread_settings, **fast_hint)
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
