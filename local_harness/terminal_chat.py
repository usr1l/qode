"""Small interactive frontend over DeepSeek's native headless session protocol."""

import json
from pathlib import Path
import subprocess
import sys
import time

from . import HarnessError
from .deepseek_launch import launch, validate_session_id
from .model_selection import selected_config
from .terminal_commands import UnknownCommand, command_help, parse_command
from .terminal_text import terminal_text
from .terminal_ui import detail, section


HELP = """Type a message and press Enter. Follow-ups continue the same conversation.
""" + command_help() + """
Full-screen: / opens commands; Up/Down selects, Enter runs, Tab fills, Esc closes.
Left Arrow with empty input, or /chats, opens saved conversations grouped by workspace.
/resume needs an ID; the next message verifies the session in this directory.
/new preserves existing history. /quit is an alias for /exit.
Ctrl+C stops the current task, or clears the input while idle.
Ctrl+D exits with empty input. Ctrl+J or Alt+Enter adds a line in full-screen mode.
/permissions uses DeepSeek's native presets. Esc rejects an approval; Ctrl+C stops the task.
Use qode web for browser conversations and attachments."""


def say(value):
    print(terminal_text(value), flush=True)


class PlainTerminal:
    """Accessible scrollback fallback, also used by scripted interaction tests."""

    def __init__(self, ask=input):
        self.ask = ask
        self.progress_display = None
        self.shared_state = None
        self._last_progress_label = None
        self.start_stream()

    def say(self, value, *, detail=False):
        say(value)

    def section(self, value):
        section(value)

    def status(self, value):
        say(value)

    def message(self, role, text, *, complete=False):
        self.section('You' if role == 'user' else 'Assistant (complete answer)' if complete else 'Assistant')
        self.say(text)

    def activity(self, value, *, detail=False):
        self.say(value, detail=detail)

    def turn_finished(self, outcome, elapsed):
        from .terminal_status import worked_text
        self.say(worked_text(outcome, elapsed))

    def browser_notice(self, value):
        self.say(value)

    def warning(self, value):
        self.say(value)

    def progress(self, value):
        from .terminal_task_progress import live_progress_label
        label = live_progress_label(value)
        if self._live_started and not self._live_done:
            self._pending_progress = value
        elif self._last_progress_label != label:
            self._last_progress_label = label
            self.status(label)

    def checkpoint(self, label, text):
        line = f'{label} · {text}'
        if self._live_started and not self._live_done:
            self._pending_checkpoints.append(line)
        else:
            self.say(line)

    def start_stream(self):
        self._live_text, self._live_started, self._live_done = '', False, False
        self._pending_progress = None
        self._pending_checkpoints = []
        self._live_truncated = False

    def stream_text(self, text):
        if not self._live_started:
            self.section('Assistant')
            self._live_started = True
        clean = terminal_text(text)
        if len(self._live_text) + len(clean) <= 1024 * 1024:
            self._live_text += clean
        else:
            self._live_truncated = True
        print(clean, end='', flush=True)

    def finish_stream(self, text=None, *, committed=True, interrupted=False):
        if self._live_started and not self._live_done:
            print(flush=True)
            self._live_done = True
        if not committed:
            if self._live_started:
                self.say('[Unfinished response discarded]')
        elif text and (self._live_truncated or terminal_text(text) != self._live_text):
            self.message('assistant', text, complete=True)
            self._live_text = terminal_text(text)[:1024 * 1024]
            self._live_truncated = False
        if interrupted and self._live_started:
            self.say('[Response interrupted]')
        for line in self._pending_checkpoints:
            self.say(line)
        self._pending_checkpoints.clear()
        if self._pending_progress is not None:
            value, self._pending_progress = self._pending_progress, None
            self.progress(value)

    def session(self, value):
        pass

    def choose(self, title, options, default=None):
        from .prompts import select_option
        if not any(label == 'Cancel' for _, label in options):
            options = options + [(None, 'Cancel')]
        return select_option(title, options, default, ask=self.ask)

    def model(self, name, identifier, settings):
        pass

    def thread_settings(self, settings):
        pass

    def shared_model(self, state):
        # Plain readline owns the terminal while input is pending. The loop
        # observes this snapshot without printing from the polling thread.
        self.shared_state = state

    def edit_value(self, title, current, hint, parse):
        current_text = 'LM Studio default' if current is None else str(current)
        self.say(f'{title}. Current: {current_text}. {hint}')
        while True:
            text = self.ask('New value (Enter keeps current): ').strip()
            if not text:
                return None
            try:
                return parse(text)
            except ValueError as exc:
                self.say(str(exc))

    def choose_chat(self, title, options, default, groups):
        from .prompts import select_option
        return select_option(title, options + [(None, 'Cancel')], default, ask=self.ask, groups=groups)

    def conversation(self, chat):
        self.say('Workspace: ' + chat['cwd'])
        if chat['truncated']:
            self.say('Showing recent text only; the full conversation remains in native history.')
        for message in chat['messages']:
            self.section('You' if message['role'] == 'user' else 'Assistant')
            self.say(message['text'])

    def model_operation(self, job, name=''):
        from .model_progress import ModelProgressPrinter
        if job is None:
            if self.progress_display is not None:
                self.progress_display.close()
                self.progress_display = None
            return
        if self.progress_display is None:
            say('Switching to ' + name)
            self.progress_display = ModelProgressPrinter()
        self.progress_display.update(job)


class TerminalTurn:
    """Present native events without executing or interpreting their content."""

    def __init__(self, session_id=None, view=None, *, checkpoint_cursors=None):
        self.view = view or PlainTerminal()
        self.session_id = session_id
        self.final = False
        self.texts = []
        self.truncated = False
        self.stream_id = None
        self.stream_finished = False
        self.stream_interrupted = False
        self.progress_seen = False
        self.checkpoint_cursors = checkpoint_cursors if checkpoint_cursors is not None else {}
        self.tool_calls = {}
        self.started = time.monotonic()
        self.finished = False
        self.outcome = None
        self.diagnostics = None

    def finish(self, outcome):
        if not self.finished:
            self.finished = True
            if self.diagnostics is not None:
                from .diagnostics import format_diagnostics
                self.view.say(format_diagnostics(self.diagnostics), detail=True)
            self.view.turn_finished(outcome, time.monotonic() - self.started)

    def _identity(self, event):
        identifier = validate_session_id(event.get('sessionId'))
        if self.session_id is not None and identifier != self.session_id:
            raise ValueError('DeepSeek returned progress for a different session')
        self.session_id = identifier

    def _stream(self, event):
        self._identity(event)
        attempt = event.get('attempt')
        if not isinstance(attempt, str) or not 0 < len(attempt) <= 512:
            raise ValueError('Invalid live response identity')
        phase = event.get('phase')
        if phase == 'start':
            self.close_stream()
            self.stream_id = attempt
            self.stream_finished = False
            self.stream_interrupted = False
            self.texts.clear(); self.truncated = False
            self.view.start_stream()
        elif attempt != self.stream_id:
            return  # A late attempt cannot overwrite its replacement.
        elif phase == 'delta':
            text = event.get('text')
            if not isinstance(text, str) or len(text) > 8192:
                raise ValueError('Invalid live response text')
            self.view.stream_text(text)
        elif phase == 'end':
            if type(event.get('committed')) is not bool or type(event.get('interrupted')) is not bool:
                raise ValueError('Invalid live response settlement')
            self.view.finish_stream(None if self.truncated else '\n'.join(self.texts),
                                    committed=event['committed'], interrupted=event['interrupted'])
            self.stream_finished = event['committed']
            self.stream_interrupted = event['interrupted']
            self.stream_id = None
        else:
            raise ValueError('Invalid live response phase')

    def close_stream(self):
        if self.stream_id is not None:
            self.view.finish_stream(committed=False)
            self.stream_id = None

    def _progress(self, event):
        from .terminal_task_progress import CHECKPOINT_LABELS, progress_snapshot
        self._identity(event)
        progress = progress_snapshot(event)
        self.progress_seen = True
        if progress['phase'] in ('completed', 'failed', 'interrupted', 'blocked', 'limited', 'stopped'):
            self.outcome = progress['phase']
        self.view.progress(progress)
        native_turn = progress.get('turn_id')
        turn = ('native', native_turn) if native_turn is not None else ('started', progress['started_at'])
        identity = (self.session_id, turn)
        cursor = self.checkpoint_cursors.get(identity, -1)
        for checkpoint in progress.get('checkpoints', ()):
            if checkpoint['id'] > cursor:
                self.view.checkpoint(CHECKPOINT_LABELS[checkpoint['kind']], checkpoint['text'])
                cursor = checkpoint['id']
                self.checkpoint_cursors[identity] = cursor

    def output(self, channel, line):
        if channel == "stderr":
            if line.strip():
                diagnostic = any(word in line.lower() for word in ('error', 'failed', 'warning', 'dsh:'))
                self.view.say(line, detail=not diagnostic)
            return
        try:
            event = json.loads(line)
        except (ValueError, RecursionError) as exc:
            raise ValueError("DeepSeek returned invalid terminal event data") from exc
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            raise ValueError("DeepSeek returned invalid terminal event data")
        kind = event["type"]
        if kind == 'qode_diagnostics':
            from .diagnostics import validate_snapshot
            self._identity(event)
            self.diagnostics = validate_snapshot(event.get('snapshot'))
        elif kind == 'qode_progress':
            self._progress(event)
        elif kind == 'qode_stream':
            self._stream(event)
        elif kind == "session":
            session_id = validate_session_id(event.get("sessionId"))
            if self.session_id is not None and session_id != self.session_id:
                raise ValueError("DeepSeek returned a different session; stopping this task")
            if self.session_id is None:
                self.view.say("Session: " + session_id, detail=True)
            self.session_id = session_id
            self.view.session(session_id)
        elif kind == "text":
            text = event.get("text", "")
            if not isinstance(text, str):
                raise ValueError("DeepSeek returned a non-text message")
            if text:
                if self.stream_id is None:
                    self.view.message('assistant', text)
                if sum(map(len, self.texts)) + len(text) <= 1024 * 1024:
                    self.texts.append(text)
                else:
                    self.truncated = True
            self.truncated |= bool(event.get("truncated"))
        elif kind == "tool_call":
            from .terminal_activity import tool_summary
            tool = str(event.get('tool', 'unknown'))
            call_id = event.get('callId')
            if isinstance(call_id, str) and len(call_id) <= 512 and len(self.tool_calls) < 128:
                self.tool_calls[call_id] = tool
            if not self.progress_seen:
                self.view.status('Using ' + tool)
            self.view.activity(tool_summary(tool, event.get('input')))
            if "input" in event:
                self.view.activity(json.dumps(event["input"], ensure_ascii=False), detail=True)
            self.texts.clear()
            self.truncated = False
        elif kind == "tool_result":
            status = event.get("status", "unknown")
            call_id = event.get('callId')
            tool = self.tool_calls.pop(call_id, None) if isinstance(call_id, str) else None
            self.view.activity((tool + ': ' if tool else 'Tool result: ') + str(status))
            if status == "error":
                self.view.say(str(event.get("result", "")))
        elif kind == "status" and event.get("phase") == "step_start":
            if not self.progress_seen:
                self.view.status('Preparing model request')
            self.texts.clear()
            self.truncated = False
        elif kind == "error":
            self.view.say("Error: " + str(event.get("message", "DeepSeek task failed")))
        elif kind == "final":
            text = event.get("text", "")
            if not isinstance(text, str):
                raise ValueError("DeepSeek returned a non-text final answer")
            if text and (self.truncated or text not in ("".join(self.texts), "\n".join(self.texts))):
                if self.stream_finished:
                    self.view.finish_stream(text, interrupted=self.stream_interrupted)
                else:
                    self.view.message('assistant', text, complete=self.truncated)
            self.final = True


class OneShotTerminal(PlainTerminal):
    """Keep the plain answer on stdout and identify provisional text on the terminal."""

    def say(self, value, *, detail=False):
        if not detail:
            print(terminal_text(value), file=sys.stderr, flush=True)

    def section(self, value):
        self.say("Assistant (streaming draft)")

    def status(self, value):
        self.say(value)

    def message(self, role, text, *, complete=False):
        if complete:
            self.say("Assistant (complete answer)")
        print(terminal_text(text), flush=True)


def run_streaming_tutor(config, *, prompt, thread_settings=None, fast_tutor_hint=False):
    """Present one native headless turn without entering the interactive command loop."""
    turn = TerminalTurn(view=OneShotTerminal())
    try:
        code = launch(config, web=False, prompt=prompt, thread_settings=thread_settings,
                      json_events=True, output=turn.output, **({'fast_tutor_hint': True} if fast_tutor_hint else {}))
    finally:
        turn.close_stream()
    if code == 0 and not (turn.session_id and turn.final):
        raise ValueError("Tutor turn ended without a native final answer event")
    return code


def run_terminal(config, *, ask=None, plain=False, start_browser=False, initial_command=None, tutor_mode=None):
    if ask is None:
        if not sys.stdin.isatty():
            raise ValueError('qode needs an interactive terminal; use qode chat "your task" for scripts')
        # Standard line editing and in-memory input history; no personal history file.
        try:
            import readline  # noqa: F401
        except ImportError:
            pass
        ask = input
    view = PlainTerminal(ask)
    from .terminal_screen import TerminalScreen, screen_available, startup_details
    if ask is input and not plain and screen_available():
        view = TerminalScreen(config)
        import signal
        def terminate(_sig, _frame):
            raise SystemExit(143)
        from .model_monitor import ModelMonitor
        monitor = None
        previous = signal.signal(signal.SIGTERM, terminate)
        try:
            monitor = ModelMonitor(config, view.shared_model)
            view.start()
            monitor.start()
            if start_browser:
                from .web_service import start_for_terminal
                start_for_terminal(config, view.browser_notice)
            return _chat_loop(config, view.ask, view, initial_command, tutor_mode)
        finally:
            # Exit is already underway. Repeated signals must not abandon the
            # renderer thread while it still owns raw mode and the alternate screen.
            previous_interrupt = signal.signal(signal.SIGINT, signal.SIG_IGN)
            try:
                signal.signal(signal.SIGTERM, signal.SIG_IGN)
                try:
                    view.close()
                finally:
                    if monitor is not None:
                        monitor.close()
            finally:
                signal.signal(signal.SIGINT, previous_interrupt)
                signal.signal(signal.SIGTERM, previous)
            if view.session_id:
                say('Resume later: qode, then /resume ' + view.session_id)
    section("Qode | DeepSeek Harness")
    detail("Workspace", Path.cwd())
    detail("Startup model", startup_details(config)['model'])
    say("Type /help for commands. Ctrl+C stops a task; Ctrl+D exits.")
    say("Use /permissions for sandbox settings. Attachments currently require qode web.")
    monitor = None
    if ask is input:
        from .model_monitor import ModelMonitor
        monitor = ModelMonitor(config, view.shared_model)
        monitor.start()  # Establish state ownership before the browser startup thread.
    try:
        if start_browser:
            from .web_service import start_for_terminal
            start_for_terminal(config, view.browser_notice)
        return _chat_loop(config, ask, view, initial_command, tutor_mode)
    finally:
        if monitor:
            monitor.close()


def _chat_loop(config, ask, view, initial_command=None, tutor_mode=None):
    say = view.say
    tutor_session = None
    if tutor_mode:
        labels = {'full': 'worked explanations', 'answer': 'answer only', 'hint': 'one hint',
                  'next-line-hint': 'next line hint', 'next-line': 'next line'}
        say('Programming tutor. Starting mode: ' + labels[tutor_mode] + '. Use /next-line-hint for a clue or /next-line to reveal one line.')
    session_id = None
    workspace = str(Path.cwd())
    current_model = selected_config(config).model
    from .terminal_screen import startup_details
    current_details = startup_details(config)
    current_name = current_details['model']
    from .thread_settings import thread_defaults, view_thread
    from .terminal_status import reasoning_text
    from .model_profiles import REASONING_FIELDS, thread_execution_overrides

    def new_preferences():
        shared = getattr(view, 'shared_state', None)
        return thread_defaults(config, shared['model']['key'] if shared and shared.get('model') else None)

    def resume_preferences(identifier):
        defaults = {key: value for key, value in new_preferences().items() if key not in REASONING_FIELDS}
        return view_thread(config, identifier, defaults)['settings']

    preferences = new_preferences()
    preferences_custom = False

    def show_preferences():
        current_details.update(context=preferences['context_tokens'],
                               max_output_tokens=preferences['max_output_tokens'], temperature=preferences['temperature'])
        view.thread_settings(preferences)

    show_preferences()
    pending_preset = None
    permission_snapshot = None
    last_diagnostics = None
    checkpoint_cursors = {}
    while True:
        try:
            if initial_command is not None:
                prompt, initial_command = initial_command, None
            else:
                prompt = ask("\nqode> ")
        except EOFError:
            say("\nQode closed.")
            return 0
        except KeyboardInterrupt:
            say("\nInput cleared. /exit or Ctrl+D exits.")
            continue
        if not prompt.strip():
            continue
        shared = getattr(view, 'shared_state', None)
        if shared and shared.get('model'):
            loaded = shared['model']
            current_model, current_name = loaded['id'], loaded['name']
            if session_id is None and not preferences_custom:
                preferences = thread_defaults(config, loaded['key'])
                show_preferences()
        if session_id:
            preferences = view_thread(config, session_id, preferences)['settings']
            show_preferences()
        command = None
        line_step = None
        explicit_answer = False
        fast_hint = False
        if tutor_mode:
            parts = prompt.strip().split(maxsplit=1)
            if parts[0] == '/hint':
                args = parts[1].split(maxsplit=1) if len(parts) > 1 else []
                fast_hint = bool(args and args[0] == '--fast')
                observation = ' '.join(args[1:]) if fast_hint else (parts[1] if len(parts) > 1 else '')
                prompt = (observation + '\n' if observation else '') + 'Give me another hint.'
            elif parts[0] in ('/next-line-hint', '/next-line'):
                line_step = parts[0][1:]
                prompt = parts[1] if len(parts) > 1 else line_step.replace('-', ' ')
            elif parts[0] == '/answer':
                explicit_answer = True
                prompt = parts[1] if len(parts) > 1 else 'Give me the answer to the current question.'
        if prompt.startswith("/"):
            try:
                command, argument = parse_command(prompt)
            except UnknownCommand as exc:
                from .skill_preflight import user_invocable_filesystem_skill
                if not user_invocable_filesystem_skill(config, prompt.split(maxsplit=1)[0][1:], workspace=workspace):
                    say(str(exc))
                    continue
                view.message('user', prompt)
            except ValueError as exc:
                say(str(exc))
                continue
        if command is not None:
            if command == "/exit":
                return 0
            if command == "/help":
                say(HELP)
            elif command == "/new":
                session_id = None
                preferences_custom = False
                preferences = new_preferences()
                show_preferences()
                pending_preset, permission_snapshot = None, None
                last_diagnostics = None
                view.conversation({'id': None, 'cwd': workspace, 'messages': [], 'truncated': False})
                say("New conversation. History is preserved.")
            elif command == '/chats':
                from .conversation_history import choose_chat
                try:
                    chat = choose_chat(config, session_id, workspace, view)
                    if chat is not None:
                        preferences = resume_preferences(chat['id'])
                        session_id, workspace = chat['id'], chat['cwd']
                        last_diagnostics = None
                        preferences_custom = False
                        show_preferences()
                        pending_preset, permission_snapshot = None, None
                        view.conversation(chat)
                        say('Opened: ' + chat['title'] + '. Your next message continues here.')
                except KeyboardInterrupt:
                    say('Chat picker closed. Current conversation preserved.')
                except (HarnessError, OSError, ValueError, subprocess.SubprocessError) as exc:
                    say('Error: ' + str(exc))
            elif command == "/session":
                say("Session: " + session_id if session_id else "No session yet. Send a message first.")
            elif command in ('/diagnostics', '/export-diagnostics'):
                from .diagnostics import export_snapshot, format_diagnostics
                try:
                    if last_diagnostics is None:
                        say('No measurements in this terminal yet. Complete a turn first.')
                    elif command == '/diagnostics':
                        say(format_diagnostics(last_diagnostics))
                    else:
                        export_snapshot(last_diagnostics, argument)
                        say('Diagnostics exported to ' + argument)
                except (OSError, ValueError) as exc:
                    say('Error: ' + str(exc))
            elif command in ('/context', '/compact', '/tools', '/tools-reset'):
                if session_id is None:
                    say(f"No native session yet. Chat budget: {preferences['context_tokens']:,}; "
                        f"reserved output: {preferences['max_output_tokens']:,} tokens. Send a message first.")
                    continue
                from .terminal_control import native_control_request
                from .context_status import format_context
                def command_output(channel, line):
                    nonlocal last_diagnostics
                    if channel == 'stdout':
                        try:
                            event = json.loads(line)
                            if event.get('type') == 'qode_diagnostics' and event.get('sessionId') == session_id:
                                from .diagnostics import validate_snapshot
                                last_diagnostics = validate_snapshot(event.get('snapshot'))
                        except (ValueError, AttributeError):
                            pass
                try:
                    view.status('Compacting native history' if command == '/compact' else 'Reading native conversation state')
                    result = native_control_request(config, workspace=workspace, session_id=session_id,
                                                    operation=command[1:], output=command_output)
                    if command == '/tools-reset':
                        say(result['result']['message'])
                    elif command == '/tools':
                        from .tool_status import format_tools
                        say(format_tools(result['result']))
                    else:
                        if result.get('message'):
                            say(result['message'])
                        say(format_context(result['result']))
                except KeyboardInterrupt:
                    say('Native command interrupted. Durable progress remains in native history; inspect before retrying.')
                except (HarnessError, OSError, ValueError, subprocess.SubprocessError) as exc:
                    say('Error: ' + str(exc))
            elif command == "/status":
                thinking = reasoning_text(preferences, (shared or {}).get('model'), thread_execution_overrides(config))
                thinking_line = f"Thinking: {thinking}\n" if thinking else ""
                say(f"Workspace: {workspace}\nModel: {current_name}\n"
                    f"Instance: {current_model}\nChat context budget: {current_details['context']:,} tokens\n"
                    f"Maximum output: {current_details['max_output_tokens']:,} tokens | Temperature: {current_details['temperature']}\n"
                    f"{thinking_line}"
                    "Context is a native estimate, capped by the shared loaded capacity.\n"
                    "Full context per concurrent chat and active/queued prediction counts are unverified here.\n"
                    "Runtime: DeepSeek Harness. Attachments: qode web.\n"
                    "Permissions: " + (permission_snapshot['current'] if permission_snapshot else
                                       'native saved session/default; /permissions shows the effective mode'))
            elif command == "/resume":
                try:
                    identifier = validate_session_id(argument)
                    preferences = resume_preferences(identifier)
                    session_id = identifier
                    last_diagnostics = None
                    preferences_custom = False
                    show_preferences()
                    pending_preset, permission_snapshot = None, None
                    view.session(session_id)
                    say("Will resume " + session_id + " on your next message; DeepSeek will verify it then.")
                except ValueError as exc:
                    say(str(exc))
            elif command == "/models":
                from .model_picker import choose_model
                try:
                    from .profile_store import refresh_profiles
                    config = refresh_profiles(config)
                    chosen = choose_model(config, current_model, view)
                    if chosen is not None:
                        current_model, current_name, settings = chosen
                        view.model(current_name, current_model, preferences)
                        say('Model: ' + current_name)
                except KeyboardInterrupt:
                    say('Model change interrupted. Check qode model recover if cleanup is unresolved.')
                except (HarnessError, OSError, ValueError, subprocess.SubprocessError) as exc:
                    say("Error: " + str(exc))
            elif command in ("/settings", "/effort"):
                from .thread_editor import edit_thread
                try:
                    model = (shared or {}).get('model') or {}
                    edited = edit_thread(config, session_id, preferences, view,
                                         reasoning=model.get('reasoning'), effort_only=command == '/effort')
                    if edited is not None:
                        preferences = edited
                        preferences_custom = True
                        show_preferences()
                except KeyboardInterrupt:
                    say('Chat settings edit cancelled.')
                except (HarnessError, OSError, ValueError) as exc:
                    say('Error: ' + str(exc))
            elif command == "/model-settings":
                from .profile_editor import edit_model_profile
                from .profile_store import refresh_profiles
                try:
                    config = refresh_profiles(config)
                    edit_model_profile(config, current_model, view)
                    config = refresh_profiles(config)
                except KeyboardInterrupt:
                    say('Model settings edit cancelled.')
                except (HarnessError, OSError, ValueError) as exc:
                    say('Error: ' + str(exc))
            elif command == '/permissions':
                from .terminal_control import permissions_request
                from .terminal_permissions import choose_permission, LABELS
                try:
                    view.status('Reading native permissions')
                    state = permissions_request(config, workspace=workspace, session_id=session_id)
                    if session_id is None and pending_preset is not None:
                        option = next((row for row in state['options'] if row['value'] == pending_preset), None)
                        if option is None:
                            raise ValueError('The pending permission preset is no longer available')
                        state = {**state, 'current': pending_preset,
                                 'sandbox': option['sandbox'], 'approval': option['approval']}
                    permission_snapshot = state
                    selected = choose_permission(view, state)
                    if selected is not None and selected != state['current']:
                        if session_id is None:
                            pending_preset = selected
                            option = next(row for row in state['options'] if row['value'] == selected)
                            permission_snapshot = {**state, 'current': selected,
                                                   'sandbox': option['sandbox'], 'approval': option['approval']}
                        else:
                            view.status('Saving native conversation permissions')
                            permission_snapshot = permissions_request(config, workspace=workspace,
                                                                      session_id=session_id, preset=selected)
                        say('Permissions: ' + LABELS.get(selected, selected) +
                            ('; saved for this conversation.' if session_id else '; applies to the next conversation.'))
                except KeyboardInterrupt:
                    say('Permission selection cancelled.')
                except (HarnessError, OSError, ValueError, subprocess.SubprocessError) as exc:
                    say('Error: ' + str(exc))
            elif command == '/browser':
                from .browser import request
                from .executables import linux_node
                try:
                    result = request(config.state_dir, linux_node(config.model_service_node), {'action': 'open'})
                    say('Browser opened. Page: ' + result['pageId'] + '. Ask me to browse, or use the web app Browser panel.')
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    say('Error: ' + str(exc))
            else:
                say("Unknown command or arguments. Type /help.")
            continue
        turn_options = {}
        if tutor_mode:
            from .tutor_instructions import (answer_only_prompt, answer_turn_overrides, followup_hint_prompt,
                                             hint_turn_overrides, interactive_full_requested,
                                             interactive_hint_requested, interactive_tutor_prompt, line_step_prompt,
                                             requested_line_step)
            initial = session_id is None or session_id != tutor_session
            if not line_step and not explicit_answer:
                line_step = requested_line_step(prompt)
            full = interactive_full_requested(prompt)
            hint = not (explicit_answer or full) and interactive_hint_requested(prompt, initial_hint=initial and tutor_mode == 'hint')
            answer = (explicit_answer or initial and tutor_mode == 'answer') and not (hint or full)
            if not (line_step or explicit_answer or full or hint) and initial and tutor_mode in ('next-line-hint', 'next-line'):
                line_step = tutor_mode
            if line_step or (hint and fast_hint):
                turn_options['turn_settings'] = hint_turn_overrides
            elif answer:
                turn_options['turn_settings'] = answer_turn_overrides
            if line_step:
                prompt = line_step_prompt(prompt, line_step)
            elif initial:
                prompt = interactive_tutor_prompt(prompt, 'hint' if hint else 'answer' if answer else 'full')
            elif hint and fast_hint:
                prompt = followup_hint_prompt(prompt)
            elif answer:
                prompt = answer_only_prompt(prompt)
        turn = TerminalTurn(session_id, view, checkpoint_cursors=checkpoint_cursors)
        def control_event(event, cancelled):
            nonlocal permission_snapshot
            if event['type'] == 'permissions':
                permission_snapshot = event
                turn.output('stdout', json.dumps({'type': 'session', 'sessionId': event['sessionId']}))
            elif event['type'] == 'approval':
                from .terminal_permissions import request_approval
                outcome = request_approval(view, event, cancelled)
                view.status('Resuming tool execution' if outcome == 'allowed-once' else 'Approval ' + outcome)
                return outcome
        view.status("Starting task; Ctrl+C stops it")
        outcome = 'failed'
        try:
            try:
                result = launch(config, web=False, prompt=prompt, session_id=session_id,
                                json_events=True, output=turn.output, model_override=current_model, workspace=workspace,
                                terminal_control=control_event, permission_preset=pending_preset,
                                thread_settings=preferences if session_id is None and preferences_custom else None,
                                **turn_options)
            finally:
                turn.close_stream()
            if result == 130:
                outcome = 'interrupted'
                say("Task interrupted. Provider cleanup may still require qode model recover.")
            elif result == 143:
                outcome = 'interrupted'
                return result
            elif result != 0:
                say("Task failed (exit " + str(result) + "). /new starts another conversation.")
            elif not turn.final or turn.session_id is None:
                outcome = 'unverified'
                say("Task ended without a complete session/result event; completion is unverified.")
            else:
                outcome = turn.outcome or 'completed'
        except (HarnessError, OSError, ValueError, subprocess.SubprocessError) as exc:
            say("Error: " + str(exc))
        except KeyboardInterrupt:
            outcome = 'interrupted'
            say("Task startup interrupted.")
        except SystemExit as exc:
            outcome = 'interrupted' if exc.code in (130, 143) else 'failed'
            raise
        finally:
            turn.finish(outcome)
            last_diagnostics = turn.diagnostics
            session_id = turn.session_id
            if tutor_mode and turn.final:
                tutor_session = session_id
            if session_id:
                pending_preset = None
                say("Session: " + session_id + "  (/resume " + session_id + " in a later terminal)", detail=True)
