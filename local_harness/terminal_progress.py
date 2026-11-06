"""Model-switch activity panel, independent of conversation and input state."""

import time

from .model_progress import operation_label, progress_bar
from .terminal_ui import wrap_lines


class TerminalModelProgress:
    def __init__(self, screen):
        self.screen = screen
        self.job = None
        self.name = ''
        self.updated = 0

    def update(self, job, name=''):
        self.job = dict(job) if job is not None else None
        self.name = name
        self.updated = time.monotonic()

    def lines(self):
        if self.job is None:
            return []
        width = max(1, self.screen.app.output.get_size().columns - 4)
        elapsed = self.job.get('elapsed_seconds', 0) + time.monotonic() - self.updated
        title = wrap_lines('Switching to ' + self.name, width, break_words=True, max_lines=2)
        label = wrap_lines(f'{operation_label(self.job)}  |  {int(elapsed)}s', width, break_words=True)
        bar = progress_bar(self.job, width=min(36, max(4, width - 8)), elapsed=elapsed)
        return [('class:role', line) for line in title] + [('', line) for line in label] + (
            [('class:accent', bar)] if bar else [])

    def height(self):
        return len(self.lines())

    def fragments(self):
        lines = self.lines()
        return [(style, line + ('\n' if i < len(lines) - 1 else ''))
                for i, (style, line) in enumerate(lines)]
