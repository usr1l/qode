"""Qode's terminal layout. The main thread retains runtime and signal ownership."""

import os
from pathlib import Path
import queue
import signal
import sys
import threading
import time

from .model_selection import read_active_selection, selected_config
from .model_display import model_label
from .model_profiles import thread_execution_overrides
from .terminal_commands import command_matches
from .terminal_dependencies import enable_terminal_dependencies
from .terminal_text import terminal_text
from .terminal_status import reasoning_text
from .terminal_ui import text_width
from .terminal_transcript import TranscriptEntry, transcript_lines


def startup_details(config):
    from .model_profiles import settings_for_model
    selected = selected_config(config)
    active = read_active_selection(config)
    key = active['model_key'] if active and active['identifier'] == selected.model else selected.model
    # Without weight metadata an instance ID is opaque, not a model filename.
    name = (model_label(key).name if key != selected.model or '@' in key or key.lower().endswith('.gguf')
            else terminal_text(key))
    workspace = terminal_text(Path.cwd()).replace('\n', '\\n').replace('\t', '\\t')
    settings = settings_for_model(config, key)
    return {'model': terminal_text(name), 'instance': selected.model,
            'workspace': workspace, 'context': settings['context_tokens'],
            'max_output_tokens': settings['max_output_tokens'], 'temperature': settings['temperature']}


def screen_available():
    return (sys.stdin.isatty() and sys.stdout.isatty()
            and os.environ.get('TERM', '') not in ('', 'dumb')
            and enable_terminal_dependencies())


class TerminalScreen:
    """Presentation only: accept input and display events from the shared chat loop."""

    MAX_TRANSCRIPT = 500_000

    def __init__(self, config, *, input=None, output=None):
        if not enable_terminal_dependencies():
            raise ValueError('Terminal dependencies are missing. Run ./setup.sh --no-setup.')
        from prompt_toolkit import Application
        from prompt_toolkit.document import Document
        from prompt_toolkit.history import InMemoryHistory
        from prompt_toolkit.key_binding import KeyBindings, ConditionalKeyBindings, merge_key_bindings
        from prompt_toolkit.layout import HSplit, VSplit, Layout, Window, ConditionalContainer
        from prompt_toolkit.layout.controls import FormattedTextControl
        from prompt_toolkit.layout.margins import ScrollbarMargin
        from prompt_toolkit.filters import Condition
        from prompt_toolkit.lexers import Lexer
        from prompt_toolkit.output import ColorDepth
        from prompt_toolkit.styles import Style
        from prompt_toolkit.widgets import Frame, TextArea
        from .terminal_picker import TerminalPicker
        from .terminal_field import TerminalField
        from .terminal_progress import TerminalModelProgress
        from .terminal_scroll import TerminalScroll

        self.Document = Document
        self.details = startup_details(config)
        self.workspace_line = 'Workspace  ' + self.details['workspace']
        self.session_id = None
        self.shared_state = None
        self.chat_preferences = {}
        self.chat_overrides = thread_execution_overrides(config)
        self.entries = []
        self.transcript_styles = []
        self.transcript_columns = None
        self.live_entry = None
        self.task_progress = None
        self.characters = 0
        self.show_details = False
        self.follow = True
        self.awaiting_input = False
        self.state = 'Ready'
        self.started = None
        self.pending = queue.Queue(maxsize=1)
        self.ready = threading.Event()
        self.closed = False
        self.thread = None
        self.command_index = 0
        self.commands_dismissed = False
        self.picker = TerminalPicker(self)
        self.model_activity = TerminalModelProgress(self)
        self.field = TerminalField(self)

        class TranscriptLexer(Lexer):
            def lex_document(self, document):
                styles = self_screen.transcript_styles[:]
                def line(index):
                    text = document.lines[index]
                    style = styles[index] if index < len(styles) else ''
                    return [(style, text)]
                return line

        self_screen = self
        self.transcript = TextArea(read_only=True, scrollbar=True, wrap_lines=True,
                                   lexer=TranscriptLexer(), name='conversation')
        self.transcript.window.right_margins = [ScrollbarMargin(display_arrows=False)]
        self.composer = TextArea(multiline=True,
                                 read_only=Condition(lambda: self.picker.active),
                                 height=lambda: min(6, max(2, self.composer.buffer.document.line_count + 1)),
                                 dont_extend_height=True,
                                 prompt=[('class:accent', '> ')], wrap_lines=True,
                                 history=InMemoryHistory(), name='message')
        self.composer.buffer.on_text_changed += self._command_text_changed
        self.scrolling = TerminalScroll(self)
        keys = KeyBindings()

        @keys.add('enter')
        def submit(event):
            if not self.awaiting_input or self.small():
                return
            if self.commands_visible() and self.command_options():
                command = self.command_options()[self.command_index]
                self.fill_command(command)
                if command.argument:
                    return
            value = self.composer.text
            if not value.strip():
                return
            if len(value) > 100000:
                self.state = 'Message exceeds 100,000 characters; shorten it before sending'
                return
            self.awaiting_input = False
            self.composer.buffer.append_to_history()
            self.composer.buffer.reset()
            self.pending.put_nowait(value)
            if not value.startswith('/'):
                self._append(value, kind='user')

        @keys.add('c-j')
        @keys.add('escape', 'enter')
        def newline(event):
            self.composer.buffer.insert_text('\n')

        @keys.add('left', filter=Condition(lambda: self.awaiting_input and not self.composer.text
                                          and not self.picker.active and not self.small()))
        def open_chats(event):
            self.awaiting_input = False
            self.pending.put_nowait('/chats')

        @keys.add('c-c')
        def interrupt(event):
            if self.awaiting_input:
                self.composer.buffer.reset()
                self.state = 'Input cleared'
            else:
                self.state = 'Stopping; waiting for cleanup'
                os.kill(os.getpid(), signal.SIGINT)

        @keys.add('c-d')
        def exit_chat(event):
            if self.awaiting_input and not self.composer.text:
                self.awaiting_input = False
                self.pending.put_nowait(EOFError())
            elif self.composer.text:
                self.composer.buffer.delete()

        @keys.add('f2')
        def details(event):
            self.show_details = not self.show_details
            self._refresh_transcript()

        @keys.add('pageup')
        def page_up(event):
            self.follow = False
            self.transcript.buffer.cursor_up(count=max(1, self.app.output.get_size().rows // 2))

        @keys.add('pagedown')
        def page_down(event):
            self.transcript.buffer.cursor_down(count=max(1, self.app.output.get_size().rows // 2))
            self.follow = self.transcript.buffer.cursor_position == len(self.transcript.text)

        @keys.add('c-end')
        def latest(event):
            self.follow = True
            self.transcript.buffer.cursor_position = len(self.transcript.text)

        @keys.add('tab')
        def complete(event):
            if self.small():
                return
            if self.commands_dismissed:
                self.commands_dismissed = False
            elif self.commands_visible() and self.command_options():
                self.fill_command(self.command_options()[self.command_index])

        @keys.add('up', filter=Condition(self.commands_visible))
        def previous_command(event):
            self.move_command(-1)

        @keys.add('down', filter=Condition(self.commands_visible))
        def next_command(event):
            self.move_command(1)

        @keys.add('escape', filter=Condition(self.commands_visible))
        def dismiss_commands(event):
            self.commands_dismissed = True

        @keys.add('<any>', filter=Condition(lambda: self.picker.active))
        def picker_ignore(event):
            pass

        @keys.add('up', filter=Condition(lambda: self.picker.active))
        def picker_up(event):
            self.picker.move(-1)

        @keys.add('down', filter=Condition(lambda: self.picker.active))
        def picker_down(event):
            self.picker.move(1)

        @keys.add('enter', filter=Condition(lambda: self.picker.active))
        def picker_accept(event):
            self.picker.finish()

        @keys.add('escape', filter=Condition(lambda: self.picker.active))
        @keys.add('c-d', filter=Condition(lambda: self.picker.active))
        def picker_cancel(event):
            self.picker.finish(cancel=True, outcome='rejected' if self.picker.approval else None)

        @keys.add('c-c', filter=Condition(lambda: self.picker.active))
        def picker_interrupt(event):
            approval = self.picker.approval
            self.picker.finish(cancel=True, outcome='cancelled' if approval else None)
            if approval:
                self.state = 'Stopping; waiting for cleanup'
                os.kill(os.getpid(), signal.SIGINT)

        @keys.add('pageup', filter=Condition(lambda: self.picker.active and bool(self.picker.details)))
        def approval_page_up(event):
            self.picker.scroll_details(-1)

        @keys.add('pagedown', filter=Condition(lambda: self.picker.active and bool(self.picker.details)))
        def approval_page_down(event):
            self.picker.scroll_details(1)

        @keys.add('home', filter=Condition(lambda: self.picker.active and bool(self.picker.details)))
        def approval_first(event):
            self.picker.scroll_details('first')

        @keys.add('end', filter=Condition(lambda: self.picker.active and bool(self.picker.details)))
        def approval_last(event):
            self.picker.scroll_details('last')

        def text_row(text, **kwargs):
            return Window(FormattedTextControl(text), **kwargs)

        header = HSplit([
            text_row([('class:brand', 'QODE'), ('', '  /  DeepSeek Harness')], height=1),
            text_row(self.header_fragments, wrap_lines=True,
                     height=self.startup_height, dont_extend_height=True),
            text_row(lambda: [('class:subtle', 'Workspace  '), ('', self.details['workspace'])],
                     wrap_lines=True, height=lambda: self.row_height(self.workspace_line), dont_extend_height=True),
            Window(height=1, char='─', style='class:line'),
        ])
        body = HSplit([
            header,
            ConditionalContainer(Frame(VSplit([Window(width=1), self.transcript, Window(width=1)]),
                                       title=' Conversation ', style='class:conversation-frame'),
                                 Condition(lambda: not self.chats_visible())),
            ConditionalContainer(text_row(self.status_fragments, height=1), Condition(lambda: not self.chats_visible())),
            ConditionalContainer(Frame(text_row(self.model_activity.fragments, height=self.model_activity.height,
                                          dont_extend_height=True), title=' Model activity ', style='class:model-panel'),
                                 Condition(lambda: self.model_activity.job is not None)),
            ConditionalContainer(text_row(self.picker.fragments, height=self.picker.height,
                                          dont_extend_height=True), Condition(lambda: self.picker.active)),
            ConditionalContainer(text_row(self.command_fragments, height=self.command_height,
                                          dont_extend_height=True), Condition(self.commands_visible)),
            ConditionalContainer(Frame(self.composer, title=' Message ', style='class:composer'),
                                 Condition(lambda: not self.picker.active and not self.field.active)),
            ConditionalContainer(self.field.container, Condition(lambda: self.field.active)),
            text_row(self.footer, height=1),
        ])
        normal = VSplit([Window(width=2), body, Window(width=2)])
        small = text_row(lambda: 'Qode: enlarge this window to show the editor.\n' +
                         ('Value preserved. Esc cancels.' if self.field.active else
                          'Approval pending. Esc rejects; Ctrl+C stops work.' if self.picker.approval else
                          'Draft preserved. Ctrl+C stops work; Ctrl+D exits when empty.'), wrap_lines=True)
        root = HSplit([
            ConditionalContainer(normal, Condition(lambda: not self.small())),
            ConditionalContainer(small, Condition(self.small)),
        ])
        bindings = merge_key_bindings([
            ConditionalKeyBindings(keys, Condition(lambda: not self.field.active)),
            ConditionalKeyBindings(self.field.keys, Condition(lambda: self.field.active)),
            self.scrolling.keys,
        ])
        self.app = Application(layout=Layout(root, focused_element=self.composer), key_bindings=bindings,
                               full_screen=True, mouse_support=True,
                               style=Style.from_dict({'brand': 'bold ansicyan', 'accent': 'ansicyan',
                                                      'role': 'bold', 'role.user': 'bold ansicyan',
                                                      'role.assistant': 'bold', 'role.notice': 'bold ansibrightblack',
                                                      'role.activity': 'bold ansibrightblue', 'activity': 'ansibrightblue',
                                                      'role.error': 'bold ansibrightred', 'error': 'ansibrightred',
                                                      'role.warning': 'bold ansiyellow', 'warning': 'ansiyellow',
                                                      'subtle': 'ansibrightblack',
                                                      'line': 'ansibrightblack', 'frame.border': 'ansibrightblack',
                                                      'composer frame.border': 'ansicyan', 'model-panel frame.border': 'ansiyellow',
                                                      'frame.label': 'bold', 'command.selected': 'bold ansicyan'}),
                               color_depth=ColorDepth.DEPTH_1_BIT if 'NO_COLOR' in os.environ else ColorDepth.DEPTH_4_BIT,
                               include_default_pygments_style=False, input=input, output=output,
                               refresh_interval=.25, terminal_size_polling_interval=.25, min_redraw_interval=.05)
        self._refresh_transcript()
        self.app.before_render += self._resize_transcript

    def small(self):
        size = self.app.output.get_size()
        return size.columns < 48 or size.rows < self.minimum_height()

    def minimum_height(self):
        if self.field.active:
            return max(14, self.startup_height() + self.row_height(self.workspace_line) + self.field.height() + 5)
        if self.picker.active and self.picker.details:
            return max(18, self.startup_height() + self.row_height(self.workspace_line) + 17)
        editor_rows = min(6, max(2, self.composer.buffer.document.line_count + 1))
        return max(14, self.startup_height() + self.row_height(self.workspace_line) + editor_rows + 11
                   + self.model_activity.height() + (2 if self.model_activity.job is not None else 0))

    def _command_text_changed(self, _buffer):
        self.command_index = 0
        self.commands_dismissed = False

    def commands_visible(self):
        document = self.composer.buffer.document
        return (not self.picker.active and not self.field.active and not self.commands_dismissed and not self.small()
                and document.is_cursor_at_the_end and document.text.startswith('/')
                and not any(char.isspace() for char in document.text))

    def chats_visible(self):
        return self.picker.active and self.picker.expanded

    def command_options(self):
        return command_matches(self.composer.text)

    def move_command(self, direction):
        options = self.command_options()
        if options:
            self.command_index = (self.command_index + direction) % len(options)

    def fill_command(self, command):
        text = command.name + (' ' if command.argument else '')
        self.composer.buffer.document = self.Document(text, len(text))
        self.commands_dismissed = True

    def command_height(self):
        # Keep at least one transcript row and one visible choice at the minimum size.
        capacity = max(2, self.app.output.get_size().rows - self.minimum_height() + 2)
        return min(capacity, max(2, len(self.command_options()) + 1))

    def command_fragments(self):
        options = self.command_options()
        if not options:
            return [('class:subtle', ' No matching command.\n Type /help for available commands.')]
        count = self.command_height() - 1
        first = max(0, self.command_index - count + 1)
        fragments = [('class:subtle', f' Commands  {self.command_index + 1}/{len(options)}')]
        for index in range(first, min(len(options), first + count)):
            command = options[index]
            selected = index == self.command_index
            fragments.append(('class:command.selected' if selected else '',
                              f'\n{">" if selected else " "} {command.usage:<11}  {command.description}'))
        return fragments

    def header_fragments(self):
        context = f"{self.details['context']:,} chat context"
        capacity = self.details.get('capacity')
        if capacity and capacity < self.details['context']:
            context += f" ({capacity:,} available)"
        thinking = reasoning_text(self.chat_preferences, (self.shared_state or {}).get('model'), self.chat_overrides)
        if thinking:
            context += '   |   Thinking ' + thinking
        separator = '\nContext    ' if self.app.output.get_size().columns < 85 else '   |   '
        return [('class:subtle', 'Model      '), ('', self.details['model']),
                ('class:subtle', separator + context)]

    def startup_height(self):
        return self.row_height(''.join(text for _, text in self.header_fragments()))

    def row_height(self, text):
        width = max(1, self.app.output.get_size().columns - 4)
        return sum(max(1, (text_width(line) + width - 1) // width) for line in text.split('\n'))

    def footer(self):
        if self.picker.active or self.field.active:
            value = ''
        elif self.commands_visible():
            options = self.command_options()
            if not self.awaiting_input:
                value = 'Ctrl+C stop | Tab fill | Esc close'
            elif not options:
                value = 'Edit command | Esc close | Ctrl+C clear'
            elif options[self.command_index].argument:
                value = '↑↓ select  Enter/Tab fill  Esc close'
            else:
                value = '↑↓ select  Enter run  Tab fill  Esc close'
        elif not self.awaiting_input:
            value = 'Ctrl+C stop   |   Draft stays here   |   F2 details'
        elif self.app.output.get_size().columns < 85:
            value = 'Enter send | Left chats | Ctrl+J newline | /help'
        else:
            value = 'Enter send   Left chats   Ctrl+J newline   / commands   PgUp scroll   F2 details   Ctrl+D exit'
        return [('class:subtle', value)]

    def status_fragments(self):
        from .terminal_status import status_fragments
        return status_fragments(self.state, self.app.output.get_size().columns - 4,
            elapsed=int(time.monotonic() - self.started) if self.started and not self.awaiting_input else None,
            progress=self.task_progress if self.progress_visible() else None,
            session=self.session_id, details=self.show_details)

    def progress_visible(self):
        return self.task_progress is not None and not self.awaiting_input and self.model_activity.job is None and not self.chats_visible()

    def _on_ui(self, action):
        if self.closed:
            return
        if self.app.loop is not None:
            self.app.loop.call_soon_threadsafe(action)
        else:
            action()

    def start(self):
        def run():
            try:
                self.app.run(pre_run=self.ready.set, handle_sigint=False)
            except BaseException as exc:
                if not self.closed:
                    try:
                        self.pending.put_nowait(ValueError('Terminal renderer failed: ' + str(exc)))
                    except queue.Full:
                        pass
            finally:
                self.ready.set()
                self.picker.close()
                self.field.close()
                if not self.closed:
                    try:
                        self.pending.put_nowait(EOFError())
                    except queue.Full:
                        pass
        self.thread = threading.Thread(target=run, name='qode-terminal', daemon=True)
        self.thread.start()
        if not self.ready.wait(5):
            raise ValueError('Terminal renderer did not start')

    def ask(self, _prompt):
        def ready():
            self.awaiting_input = True
            self.started = None
            self.state = 'Ready'
            self.task_progress = None
            self.app.invalidate()
        self._on_ui(ready)
        value = self.pending.get()
        if isinstance(value, BaseException):
            raise value
        return value

    def _append(self, text, detail=False, kind='notice', label=''):
        text = terminal_text(text)
        if len(text) > self.MAX_TRANSCRIPT:
            prefix = '[Display truncated; native session retains the result]\n'
            text = prefix + text[-(self.MAX_TRANSCRIPT - len(prefix)):]
        self.entries.append(TranscriptEntry(text, detail, kind, label))
        self.characters += len(text)
        while self.characters > self.MAX_TRANSCRIPT and len(self.entries) > 1:
            self.characters -= len(self.entries.pop(0).text)
        self._refresh_transcript()

    def _refresh_transcript(self):
        # Hidden undersized layouts retain the minimum supported wrapping width.
        self.transcript_columns = max(48, self.app.output.get_size().columns) - 9
        if self.entries:
            lines = transcript_lines(self.entries, self.show_details, self.transcript_columns)
            text = '\n'.join(value for _, value in lines)
            self.transcript_styles = [style for style, _ in lines]
        else:
            self.transcript_styles = []
            text = ('\nYour workspace, one conversation.\n\n'
                    'Ask a question or describe a change.\n\n'
                    '/new       Start a conversation\n/resume ID Continue a terminal session\n'
                    '/models    Choose a model\n/help      Commands and limitations')
        position = len(text) if self.follow and self.entries else min(self.transcript.buffer.cursor_position, len(text))
        self.transcript.buffer.set_document(self.Document(text, position), bypass_readonly=True)
        self.app.invalidate()

    def _resize_transcript(self, _app):
        if self.transcript_columns != max(48, self.app.output.get_size().columns) - 9:
            self._refresh_transcript()

    def say(self, value, *, detail=False):
        text = str(value)
        kind = 'error' if text.startswith(('Error:', 'dsh:', 'Task failed')) else 'notice'
        self._on_ui(lambda: self._append(text, detail, kind))

    def message(self, role, text, *, complete=False):
        label = 'Assistant (complete answer)' if complete else ''
        self._on_ui(lambda: self._append(text, kind=role, label=label))

    def progress(self, value):
        def update():
            self.task_progress = dict(value)
            self.state = value['label']
            self.app.invalidate()
        self._on_ui(update)

    def start_stream(self):
        self._on_ui(lambda: setattr(self, 'live_entry', None))

    def _replace_live(self, text=None, label='', discard=False):
        from dataclasses import replace
        index = next((i for i, entry in enumerate(self.entries) if entry is self.live_entry), None)
        if index is None:
            if text:
                self._append(text, kind='assistant', label=label)
                self.live_entry = self.entries[-1]
            return
        old = self.entries[index]
        self.characters -= len(old.text)
        if discard:
            self.entries.pop(index); self.live_entry = None
        else:
            text = terminal_text(old.text if text is None else text)
            if len(text) > self.MAX_TRANSCRIPT:
                marker = '[Display truncated; native session retains the result]\n'
                text = marker + text[-(self.MAX_TRANSCRIPT - len(marker)):]
            self.live_entry = replace(old, text=text, label=label)
            self.entries[index] = self.live_entry
            self.characters += len(text)
        while self.characters > self.MAX_TRANSCRIPT and len(self.entries) > 1:
            self.characters -= len(self.entries.pop(0).text)
        self._refresh_transcript()

    def stream_text(self, text):
        self._on_ui(lambda: self._replace_live((self.live_entry.text if self.live_entry else '') + text,
                                              label='Assistant (streaming)'))

    def finish_stream(self, text=None, *, committed=True, interrupted=False):
        self._on_ui(lambda: self._replace_live(text, label='Assistant (interrupted)' if interrupted else '', discard=not committed))

    def activity(self, value, *, detail=False):
        self._on_ui(lambda: self._append(str(value), detail, 'activity'))

    def checkpoint(self, label, text):
        self._on_ui(lambda: self._append(text, label=label))

    def turn_finished(self, outcome, elapsed):
        from .terminal_status import worked_text
        self._on_ui(lambda: self._append(worked_text(outcome, elapsed), kind='timing'))

    def warning(self, value):
        self._on_ui(lambda: self._append(str(value), kind='warning'))

    def browser_notice(self, value):
        if value.startswith('Browser ready:'):
            self.say('Web interface ready. Open with qode web.')
            self.say(value, detail=True)
        else:
            self.say(value)

    def choose(self, title, options, default=None):
        return self.picker.choose(title, options, default)

    def approval(self, details, *, cancelled=None):
        return self.picker.choose('Allow this action?', [('rejected', 'Reject'),
                                  ('allowed-once', 'Allow once')], 'rejected', expanded=True,
                                  details=details, approval=True, cancelled=cancelled)

    def shared_model(self, state):
        def update():
            self.shared_state = state
            model = state.get('model')
            self.details['model'] = terminal_text(model['name'] if model else state['message'])
            self.details['instance'] = model['id'] if model else ''
            if model:
                self.details['capacity'] = model['contextWindow']
            self.app.invalidate()
        self._on_ui(update)

    def thread_settings(self, settings):
        def update():
            self.chat_preferences = dict(settings)
            self.details.update(context=settings['context_tokens'], max_output_tokens=settings['max_output_tokens'],
                                temperature=settings['temperature'])
            self.app.invalidate()
        self._on_ui(update)

    def edit_value(self, title, current, hint, parse):
        return self.field.edit(title, current, hint, parse)

    def choose_chat(self, title, options, default, groups):
        return self.picker.choose(title, options, default, groups=groups, expanded=True)

    def conversation(self, chat):
        def update():
            self.session_id = chat['id']
            self.details['workspace'] = terminal_text(chat['cwd']).replace('\n', '\\n').replace('\t', '\\t')
            self.workspace_line = 'Workspace  ' + self.details['workspace']
            self.entries, self.characters, self.follow = [], 0, True
            if chat['truncated']:
                self._append('Showing recent text only; the full conversation remains in native history.')
            for message in chat['messages']:
                self._append(message['text'], kind=message['role'])
            self._refresh_transcript()
        self._on_ui(update)

    def model_operation(self, job, name=''):
        def update():
            self.model_activity.update(job, name)
            if job is not None:
                self.state, self.started = 'Changing model', None
            self.app.invalidate()
        self._on_ui(update)

    def model(self, name, identifier, settings):
        def update():
            self.details.update(model=terminal_text(name), instance=identifier,
                                context=settings['context_tokens'], max_output_tokens=settings['max_output_tokens'],
                                temperature=settings['temperature'])
            self.app.invalidate()
        self._on_ui(update)

    def section(self, value):
        self.say(value)

    def status(self, value):
        def update():
            if self.started is None:
                self.started = time.monotonic()
            self.state = terminal_text(value)
            self.app.invalidate()
        self._on_ui(update)

    def session(self, value):
        def update():
            self.session_id = value
            self.app.invalidate()
        self._on_ui(update)

    def close(self):
        self.closed = True
        self.picker.close()
        self.field.close()
        try:
            self.pending.put_nowait(EOFError())
        except queue.Full:
            pass
        if self.thread is not None and self.thread.is_alive():
            if self.app.loop is not None:
                self.app.loop.call_soon_threadsafe(lambda: self.app.exit() if self.app.is_running else None)
            self.thread.join(timeout=5)
