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
        if entry.kind == 'timing':
            if lines:
                lines.append(('', ''))
            lines.append(('class:subtle', entry.text))
            previous = ('timing', '')
            continue
        label = entry.label or LABELS[entry.kind]
        group = (entry.kind, label)
        if previous != group or entry.kind in ('user', 'assistant'):
            if lines:
                lines.append(('', ''))
            lines.append(('class:role.' + entry.kind, label))
        # Speaker labels and prose share the same gutter. Preserve intentional
        # indentation and fenced code; soft-wrap prose at words rather than
        # giving only its first physical line a presentation indent.
        fenced = False
        for line in entry.text.split('\n'):
            fence = line.lstrip().startswith(('```', '~~~'))
            body = (wrap_lines(line, columns) if columns is not None and not entry.detail
                    and not fenced and not fence and not line.startswith((' ', '\t')) else [line])
            lines.extend((BODY_STYLES.get(entry.kind, ''), part) for part in body)
            if fence:
                fenced = not fenced
        previous = group
    return lines
