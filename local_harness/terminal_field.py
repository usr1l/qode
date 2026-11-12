"""Temporary value entry, separate from the chat composer and its history."""

import queue

from .terminal_text import terminal_text


class TerminalField:
    HELP = 'Enter apply | Esc cancel | Ctrl+U clear\nEmpty keeps current. Save from the settings menu.'

    def __init__(self, screen):
        from prompt_toolkit.filters import Condition
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.layout import ConditionalContainer, HSplit, Window
        from prompt_toolkit.layout.controls import FormattedTextControl
        from prompt_toolkit.widgets import Frame, TextArea

        self.screen = screen
        self.active = False
        self.title = self.hint = self.error = ''
        self.pending = queue.Queue(maxsize=1)
        self.parse = None
        self.editor = TextArea(multiline=False, height=1, prompt='New value: ', name='setting')
        self.keys = KeyBindings()

        @self.keys.add('enter')
        def accept(event):
            if not self.active or screen.small():
                return
            text = self.editor.text.strip()
            try:
                value = self.parse(text) if text else None
            except ValueError as exc:
                self.error = terminal_text(str(exc))
                return
            self.finish(value)

        @self.keys.add('escape', eager=True)
        @self.keys.add('c-c')
        @self.keys.add('c-d')
        def cancel(event):
            self.finish(None)

        @self.keys.add('tab')
        @self.keys.add('c-j')
        def ignore(event):
            pass

        def text_row(get_text):
            return Window(FormattedTextControl(lambda: [('', get_text())]), wrap_lines=True,
                          height=lambda: screen.row_height(get_text()), dont_extend_height=True)

        self.container = HSplit([
            text_row(lambda: self.hint),
            Frame(self.editor, title=lambda: ' ' + self.title + ' ', style='class:composer'),
            ConditionalContainer(text_row(lambda: self.error), Condition(lambda: bool(self.error))),
            text_row(lambda: self.HELP),
        ])

    def height(self):
        return (self.screen.row_height(self.hint) + 3 + self.screen.row_height(self.HELP) +
                (self.screen.row_height(self.error) if self.error else 0))

    def finish(self, value):
        if not self.active:
            return
        self.hide()
        self.pending.put_nowait(value)

    def hide(self):
        self.active = False
        self.screen.app.layout.focus(self.screen.composer)
        self.screen.app.invalidate()

    def edit(self, title, current, hint, parse):
        if self.screen.closed:
            return None

        def show():
            self.title = terminal_text(title)
            current_text = 'LM Studio default' if current is None else str(current)
            self.hint = terminal_text('Current: ' + current_text + '\n' + hint)
            self.parse, self.error = parse, ''
            self.editor.buffer.reset()
            self.active = True
            self.screen.state, self.screen.started = 'Editing ' + self.title, None
            self.screen.app.layout.focus(self.editor)
            self.screen.app.invalidate()

        self.screen._on_ui(show)
        try:
            return self.pending.get()
        finally:
            self.screen._on_ui(self.hide)

    def close(self):
        self.active = False
        try:
            self.pending.put_nowait(None)
        except queue.Full:
            pass
