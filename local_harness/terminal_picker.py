"""A temporary keyboard picker; choices never become conversation messages."""

import queue

from .prompts import _menu_lines
from .terminal_text import terminal_text
from .terminal_ui import text_width, wrap_lines


class TerminalPicker:
    def __init__(self, screen):
        self.screen = screen
        self.active = False
        self.title = ''
        self.options = []
        self.groups = {}
        self.expanded = False
        self.index = 0
        self.pending = queue.Queue(maxsize=1)
        self.details = ''
        self.detail_offset = 0
        self.approval = False
        self.cancelled = None
        self._detail_width = None
        self._detail_rows = []

    def height(self):
        if self.expanded:
            return max(1, self.screen.app.output.get_size().rows - self.screen.startup_height()
                       - self.screen.row_height(self.screen.workspace_line) - 5)
        return max(1, min(14, self.screen.app.output.get_size().rows - self.screen.minimum_height() + 5))

    def lines(self):
        size = self.screen.app.output.get_size()
        width, height = size.columns - 4, self.height()
        if not self.details:
            return _menu_lines(self.title, self.options, self.index, self.groups, width, height)
        controls = wrap_lines('PgUp/PgDn: scroll details; Home/End: first/last; Ctrl+C: stop task',
                              max(1, width - 1), break_words=True)
        menu, count = _menu_lines(self.title, self.options, self.index, self.groups, width, 8)
        menu = [(text.replace('Esc: cancel', 'Esc: reject'), role) for text, role in menu]
        capacity = height - len(menu) - len(controls) - 2
        if capacity < 1 or count == 0:
            return [('Enlarge terminal to review this action.', 'label'),
                    ('Esc: reject; Ctrl+C: stop task', None)], 0
        details = self.detail_lines(width - 1)
        self.detail_offset = min(self.detail_offset, max(0, len(details) - capacity))
        end = min(len(details), self.detail_offset + capacity)
        rows = [(f'Action details {self.detail_offset + 1}-{end}/{len(details)}', 'label')]
        rows.extend((line, None) for line in details[self.detail_offset:end])
        rows.append(('', None))
        rows.extend(menu)
        rows.extend((line, None) for line in controls)
        return rows, count

    def detail_lines(self, width):
        """Wrap without removing indentation or silently clipping action text."""
        width = max(1, width)
        if self._detail_width == width:
            return self._detail_rows
        lines = []
        for line in self.details.expandtabs(4).split('\n'):
            chunk, used = [], 0
            for character in line:
                size = text_width(character)
                if chunk and used + size > width:
                    lines.append(''.join(chunk))
                    chunk, used = [], 0
                chunk.append(character)
                used += size
            lines.append(''.join(chunk))
        self._detail_width, self._detail_rows = width, lines
        return lines

    def scroll_details(self, direction):
        if not self.details:
            return
        count = len(self.detail_lines(self.screen.app.output.get_size().columns - 5))
        if direction == 'first':
            self.detail_offset = 0
        elif direction == 'last':
            self.detail_offset = count - 1
        else:
            self.detail_offset = max(0, self.detail_offset + direction * max(1, self.height() // 2))
        self.screen.app.invalidate()

    def fragments(self):
        if not self.active:
            return []
        lines, _ = self.lines()
        styles = {'label': 'class:role', 'selected': 'class:command.selected', None: ''}
        return [(styles[role], text + ('\n' if index < len(lines) - 1 else ''))
                for index, (text, role) in enumerate(lines)]

    def move(self, amount):
        self.index = (self.index + amount) % len(self.options)

    def finish(self, *, cancel=False, outcome=None):
        if not self.active or (not cancel and (self.screen.small() or self.lines()[1] == 0)):
            return
        value = outcome if outcome is not None else None if cancel else self.options[self.index][0]
        if self.cancelled is not None and self.cancelled.is_set():
            value = 'cancelled'
        self.active = False
        self.pending.put_nowait(value)
        self.screen.app.invalidate()

    def choose(self, title, options, default=None, *, groups=None, expanded=False,
               details='', approval=False, cancelled=None):
        if not options or self.screen.closed:
            return None

        pending = queue.Queue(maxsize=1)
        previous = (self.screen.state, self.screen.started)
        def show():
            if self.screen.closed:
                return
            self.pending = pending
            self.title, self.options = title, options
            self.groups, self.expanded = groups or {}, expanded
            self.details, self.detail_offset = terminal_text(details), 0
            self._detail_width, self._detail_rows = None, []
            self.approval, self.cancelled = approval, cancelled
            self.index = next((i for i, row in enumerate(options) if row[0] == default), 0)
            self.screen.state, self.screen.started = title, None
            self.active = True
            self.screen.app.invalidate()

        self.screen._on_ui(show)
        try:
            while True:
                if cancelled is not None and cancelled.is_set():
                    return 'cancelled'
                try:
                    return pending.get(timeout=.1)
                except queue.Empty:
                    if self.screen.closed:
                        return None
        finally:
            def hide():
                self.active = False
                self.details = ''
                self._detail_width, self._detail_rows = None, []
                self.approval, self.cancelled = False, None
                if approval and self.screen.state == title:
                    self.screen.state, self.screen.started = previous
                self.screen.app.invalidate()
            self.screen._on_ui(hide)

    def close(self):
        try:
            self.pending.put_nowait(None)
        except queue.Full:
            pass
        self.active = False
