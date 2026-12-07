"""A temporary keyboard picker; choices never become conversation messages."""

import queue

from .prompts import _menu_lines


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

    def height(self):
        if self.expanded:
            return max(1, self.screen.app.output.get_size().rows - self.screen.startup_height()
                       - self.screen.row_height(self.screen.workspace_line) - 5)
        return max(1, min(14, self.screen.app.output.get_size().rows - self.screen.minimum_height() + 5))

    def lines(self):
        size = self.screen.app.output.get_size()
        return _menu_lines(self.title, self.options, self.index, self.groups, size.columns - 4, self.height())

    def fragments(self):
        if not self.active:
            return []
        lines, _ = self.lines()
        styles = {'label': 'class:role', 'selected': 'class:command.selected', None: ''}
        return [(styles[role], text + ('\n' if index < len(lines) - 1 else ''))
                for index, (text, role) in enumerate(lines)]

    def move(self, amount):
        self.index = (self.index + amount) % len(self.options)

    def finish(self, *, cancel=False):
        if not self.active or (not cancel and (self.screen.small() or self.lines()[1] == 0)):
            return
        value = None if cancel else self.options[self.index][0]
        self.active = False
        self.pending.put_nowait(value)
        self.screen.app.invalidate()

    def choose(self, title, options, default=None, *, groups=None, expanded=False):
        if not options or self.screen.closed:
            return None

        def show():
            self.title, self.options = title, options
            self.groups, self.expanded = groups or {}, expanded
            self.index = next((i for i, row in enumerate(options) if row[0] == default), 0)
            self.screen.state, self.screen.started = title, None
            self.active = True
            self.screen.app.invalidate()

        self.screen._on_ui(show)
        try:
            return self.pending.get()
        finally:
            self.screen._on_ui(lambda: setattr(self, 'active', False))

    def close(self):
        try:
            self.pending.put_nowait(None)
        except queue.Full:
            pass
        self.active = False
