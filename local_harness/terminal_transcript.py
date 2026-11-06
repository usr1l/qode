"""Typed transcript presentation. Message text never determines its speaker."""
from dataclasses import dataclass
from .terminal_ui import wrap_lines


@dataclass(frozen=True)
class TranscriptEntry:
    text: str
    detail: bool = False
    kind: str = 'notice'
    label: str = ''


LABELS = {'user': 'You', 'assistant': 'Assistant', 'notice': 'System',
          'activity': 'Tool activity', 'error': 'Error', 'warning': 'Warning'}
BODY_STYLES = {'notice': 'class:subtle', 'activity': 'class:activity',
               'warning': 'class:warning', 'error': 'class:error'}


def transcript_lines(entries, details=False, columns=None):
    """Group adjacent notices, retaining explicit roles and original indentation."""
    lines = []
    previous = None
    for entry in entries:
        if entry.detail and not details:
            continue
        label = entry.label or LABELS[entry.kind]
        group = (entry.kind, label)
        if previous != group or entry.kind in ('user', 'assistant'):
            if lines:
                lines.append(('', ''))
            lines.append(('class:role.' + entry.kind, label))
        prefix = '  > ' if entry.kind == 'user' else '    '
        body = (wrap_lines(entry.text, columns - len(prefix))
                if columns is not None and not entry.detail and entry.kind in ('notice', 'error', 'warning')
                else entry.text.split('\n'))
        lines.extend((BODY_STYLES.get(entry.kind, ''), prefix + line) for line in body)
        previous = group
    return lines
