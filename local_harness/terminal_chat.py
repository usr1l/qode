"""Small interactive frontend over DeepSeek's native headless session protocol."""

import json
from pathlib import Path
import subprocess
import sys

from . import HarnessError
from .deepseek_launch import launch, validate_session_id
from .model_selection import selected_config
from .terminal_text import terminal_text
from .terminal_ui import detail, section


HELP = """Type a message and press Enter. Follow-ups continue the same conversation.
/help         Show this help
/new          Start a new conversation; keep existing history
/resume ID    Continue a terminal session on the next message (same directory)
/session      Show the current session ID
/models       List installed models and loaded instances
/exit         Exit Qode (Ctrl+D also exits)
Ctrl+C stops the current task, or clears the input while idle.
Use qode web for the browser, attachments and interactive approval controls."""


def say(value):
    print(terminal_text(value), flush=True)


class TerminalTurn:
    """Present native events without executing or interpreting their content."""

    def __init__(self, session_id=None):
        self.session_id = session_id
        self.final = False
        self.texts = []
        self.truncated = False

    def output(self, channel, line):
        if channel == "stderr":
            if line.strip():
                say(line)
            return
        try:
            event = json.loads(line)
        except (ValueError, RecursionError) as exc:
            raise ValueError("DeepSeek returned invalid terminal event data") from exc
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            raise ValueError("DeepSeek returned invalid terminal event data")
        kind = event["type"]
        if kind == "session":
            session_id = validate_session_id(event.get("sessionId"))
            if self.session_id is not None and session_id != self.session_id:
                raise ValueError("DeepSeek returned a different session; stopping this task")
            if self.session_id is None:
                say("Session: " + session_id)
            self.session_id = session_id
        elif kind == "text":
            text = event.get("text", "")
            if not isinstance(text, str):
                raise ValueError("DeepSeek returned a non-text message")
            if text:
                section("Assistant")
                say(text)
                if sum(map(len, self.texts)) + len(text) <= 1024 * 1024:
                    self.texts.append(text)
                else:
                    self.truncated = True
            self.truncated |= bool(event.get("truncated"))
        elif kind == "tool_call":
            say("Tool: " + str(event.get("tool", "unknown")))
            if "input" in event:
                say(json.dumps(event["input"], ensure_ascii=False))
            self.texts.clear()
            self.truncated = False
        elif kind == "tool_result":
            status = event.get("status", "unknown")
            say("Tool result: " + str(status))
            if status == "error":
                say(str(event.get("result", "")))
        elif kind == "status" and event.get("phase") == "step_start":
            say("Working...")
            self.texts.clear()
            self.truncated = False
        elif kind == "error":
            say("Error: " + str(event.get("message", "DeepSeek task failed")))
        elif kind == "final":
            text = event.get("text", "")
            if not isinstance(text, str):
                raise ValueError("DeepSeek returned a non-text final answer")
            if text and (self.truncated or text not in ("".join(self.texts), "\n".join(self.texts))):
                section("Assistant (complete answer)" if self.truncated else "Assistant")
                say(text)
            self.final = True


def run_terminal(config, *, ask=None):
    if ask is None:
        if not sys.stdin.isatty():
            raise ValueError('qode needs an interactive terminal; use qode chat "your task" for scripts')
        # Standard line editing and in-memory input history; no personal history file.
        try:
            import readline  # noqa: F401
        except ImportError:
            pass
        ask = input
    section("Qode | DeepSeek Harness")
    detail("Workspace", Path.cwd())
    detail("Startup model", selected_config(config).model)
    say("Type /help for commands. Ctrl+C stops a task; Ctrl+D exits.")
    say("Approval dialogs and attachments currently require qode web.")
    session_id = None
    while True:
        try:
            prompt = ask("\nqode> ").strip()
        except EOFError:
            say("\nQode closed.")
            return 0
        except KeyboardInterrupt:
            say("\nInput cleared. /exit or Ctrl+D exits.")
            continue
        if not prompt:
            continue
        if prompt.startswith("/"):
            command, _, argument = prompt.partition(" ")
            argument = argument.strip()
            if command in {"/exit", "/quit"} and not argument:
                return 0
            if command == "/help" and not argument:
                say(HELP)
            elif command == "/new" and not argument:
                session_id = None
                say("New conversation. History is preserved.")
            elif command == "/session" and not argument:
                say("Session: " + session_id if session_id else "No session yet. Send a message first.")
            elif command == "/resume":
                try:
                    session_id = validate_session_id(argument)
                    say("Will resume " + session_id + " on your next message; DeepSeek will verify it then.")
                except ValueError as exc:
                    say(str(exc))
            elif command == "/models" and not argument:
                from .model_commands import run_model_command
                try:
                    run_model_command(config, "models")
                except (HarnessError, OSError, ValueError, subprocess.SubprocessError) as exc:
                    say("Error: " + str(exc))
            else:
                say("Unknown command or arguments. Type /help.")
            continue
        turn = TerminalTurn(session_id)
        say("Starting task. Ctrl+C stops it.")
        try:
            result = launch(config, web=False, prompt=prompt, session_id=session_id,
                            json_events=True, output=turn.output)
            if result == 130:
                say("Task interrupted. Provider cleanup may still require qode model recover.")
            elif result == 143:
                return result
            elif result != 0:
                say("Task failed (exit " + str(result) + "). /new starts another conversation.")
            elif not turn.final or turn.session_id is None:
                say("Task ended without a complete session/result event; completion is unverified.")
        except (HarnessError, OSError, ValueError, subprocess.SubprocessError) as exc:
            say("Error: " + str(exc))
        except KeyboardInterrupt:
            say("Task startup interrupted.")
        finally:
            session_id = turn.session_id
            if session_id:
                say("Session: " + session_id + "  (/resume " + session_id + " in a later terminal)")
