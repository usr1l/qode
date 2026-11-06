"""A width-aware, single-row status summary; exact diagnostics stay under F2."""
import time

from .terminal_ui import fit_text, text_width


def elapsed_text(seconds):
    seconds = max(0, int(seconds))
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return (f'{hours}h ' if hours else '') + (f'{minutes}m ' if minutes or hours else '') + f'{seconds}s'


def worked_text(outcome, elapsed):
    label = {'completed': 'Worked for', 'interrupted': 'Interrupted after', 'failed': 'Failed after',
             'unverified': 'Completion unverified after', 'blocked': 'Blocked after',
             'limited': 'Output limit reached after', 'stopped': 'Stopped after'}[outcome]
    return label + ' ' + elapsed_text(elapsed)


def _fit(value, width):
    if text_width(value) <= width:
        return value
    return fit_text(value, max(0, width - 1)) + ('…' if width else '')


def status_fragments(state, width, *, elapsed=None, progress=None, session=None, details=False):
    width = max(1, width)
    state = state.replace('\n', ' ').replace('\r', ' ')
    duration = ' ' + elapsed_text(elapsed) if elapsed is not None else ''
    fields = []
    if progress:
        request_label = 'Requests' if width >= 80 else 'Req'
        fields = [f"Step {progress['step']}", f"{request_label} {progress['requests']}",
                  f"Tools {progress['tools_completed']}"]
        if progress['tools_failed']:
            fields.insert(0, f"Failed {progress['tools_failed']}")
        # Counters remain factual. Drop lower-priority fields if extreme counts
        # cannot fit; do not wrap status into the composer or obscure its phase.
        while fields and text_width(' | '.join(fields) + duration) > width - 12:
            fields.pop()
    elif elapsed is None and not details:
        fields = ['Session ' + session[-12:] if session else 'New conversation']
    tail = ' | ' + ' | '.join(fields) if fields else ''
    phase = _fit(state, max(1, width - text_width(duration + tail)))
    base = phase + duration + tail
    extra = ''
    if progress:
        age = max(0, int(time.time() - progress['last_activity_at'] / 1000))
        if age >= 3:
            extra = f' | Last activity {age}s ago'
    if details and session:
        extra += ' | Session ' + session
    if text_width(base + extra) <= width:
        tail += extra
    return [('class:accent', phase + duration), ('class:subtle', tail)]
