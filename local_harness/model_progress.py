"""Shared, truthful presentation of model-operation snapshots."""

import math
import os
import shutil
import sys

from .coordination import ACTIVE_MODEL_PHASES
from .terminal_text import terminal_text
from .terminal_ui import fit_text

LABELS = {
    'preparing': 'Checking model and memory',
    'unloading': 'Unloading current model',
    'loading': 'Loading model',
    'verifying': 'Verifying loaded model',
    'cancelling': 'Cancelling; waiting for cleanup',
    'succeeded': 'Model change complete',
    'cancelled': 'Model change cancelled',
    'failed': 'Model change failed',
    'unknown': 'Cleanup unverified; recovery needed',
    'needs_confirmation': 'Waiting for confirmation',
}


def loading_fraction(job):
    value = job.get('progress')
    if (job.get('phase') == 'loading' and not job.get('cancel_requested')
            and type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 1):
        return value
    return None


def operation_label(job):
    if job.get('cancel_requested') and job.get('phase') in ACTIVE_MODEL_PHASES - {'unknown'}:
        return LABELS['cancelling']
    return LABELS.get(job.get('phase'), 'Changing model')


def progress_bar(job, *, width=24, elapsed=0):
    """Only SDK loading progress is a percentage; other active stages animate."""
    width = max(4, width)
    fraction = loading_fraction(job)
    if fraction is not None:
        filled = int(fraction * width)
        return '[' + '#' * filled + '-' * (width - filled) + f'] {int(fraction * 100)}%'
    if job.get('phase') not in ACTIVE_MODEL_PHASES - {'unknown'}:
        return ''
    position = int(elapsed * 4) % (width - 2)
    return '[' + ' ' * position + '===' + ' ' * (width - position - 3) + ']'


class ModelProgressPrinter:
    """One animated TTY line, or sparse plain lines when output is redirected."""

    def __init__(self, stream=None):
        self.stream = stream if stream is not None else sys.stdout
        self.interactive = self.stream.isatty() and os.environ.get('TERM') not in (None, '', 'dumb')
        self.previous = None
        self.columns = 0

    def update(self, job):
        fraction = loading_fraction(job)
        label = operation_label(job)
        key = (label, int(fraction * 10) if fraction is not None else None)
        if not self.interactive and key == self.previous:
            return
        self.previous = key
        elapsed = max(0, job.get('elapsed_seconds', 0))
        bar = progress_bar(job, width=18, elapsed=elapsed)
        line = f'{label}  {bar}  {int(elapsed)}s'.strip()
        if self.interactive:
            line = fit_text(line, max(1, shutil.get_terminal_size().columns - 1))
            self.stream.write('\r' + line + ' ' * max(0, self.columns - len(line)))
            self.columns = len(line)
        else:
            # A static animation frame conveys no additional information in a log.
            if fraction is None:
                line = f'{label}  {int(elapsed)}s'
            self.stream.write(terminal_text(line) + '\n')
        self.stream.flush()

    def close(self):
        if self.columns:
            self.stream.write('\n')
            self.stream.flush()
            self.columns = 0
