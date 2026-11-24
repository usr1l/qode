"""Validate presentation metadata independently of model/tool text and approvals."""
import time
from .terminal_text import terminal_text
from .terminal_ui import elapsed_text

PHASES = {'preparing', 'waiting', 'reasoning', 'responding', 'tool_call', 'tools',
          'approval', 'finishing', 'completed', 'failed', 'interrupted', 'blocked', 'limited', 'stopped',
          'prefill'}
CHECKPOINT_LABELS = {'approach': 'Research approach', 'evidence': 'Evidence checkpoint',
                     'repeated': 'Research checkpoint', 'compaction': 'Context checkpoint',
                     'rationale': 'Research decision'}
MAX_COUNTER = 2 ** 53 - 1


def _counter(value):
    return type(value) is int and 0 <= value <= MAX_COUNTER


def _line(value):
    return ' '.join(terminal_text(value).split())


def progress_snapshot(event):
    phase = event.get('phase')
    if not isinstance(phase, str) or phase not in PHASES or not isinstance(event.get('label'), str) or len(event['label']) > 160:
        raise ValueError('Invalid task progress phase')
    result = {'phase': phase, 'label': _line(event['label'])}
    for key in ('step', 'requests', 'tools_completed', 'tools_failed', 'active_tools', 'started_at', 'last_activity_at'):
        value = event.get(key)
        if not _counter(value):
            raise ValueError('Invalid task progress counter')
        result[key] = value
    action = event.get('action')
    if isinstance(action, str) and len(action) <= 160 and (action := _line(action)):
        result['action'] = action
    percent = event.get('prefill_percent')
    if type(percent) in (int, float) and 0 <= percent <= 100:
        result['prefill_percent'] = percent
    if _counter(event.get('turn_id')):
        result['turn_id'] = event['turn_id']
    checkpoints = event.get('checkpoints')
    if isinstance(checkpoints, list):
        entries = []
        for row in checkpoints:
            if not isinstance(row, dict) or not _counter(row.get('id')):
                continue
            kind, text = row.get('kind'), row.get('text')
            if not isinstance(kind, str) or kind not in CHECKPOINT_LABELS:
                continue
            if isinstance(text, str) and len(text) <= 1024 and (text := _line(text)):
                entries.append({'id': row['id'], 'kind': kind, 'text': text})
        if entries:
            result['checkpoints'] = sorted(entries, key=lambda row: row['id'])
    return result


def progress_phase(value):
    label = value['label']
    percent = value.get('prefill_percent')
    if percent is not None and value['phase'] in ('preparing', 'waiting', 'prefill'):
        return f"{label} {str(percent).removesuffix('.0')}%"
    return label


def live_progress_label(value):
    phase = progress_phase(value)
    action = value.get('action')
    return f'{phase} · {action}' if action and action != value['label'] else phase


def progress_detail(value):
    age = max(0, int(time.time() - value['last_activity_at'] / 1000))
    parts = [f"Step {value['step']}", f"Model requests {value['requests']}",
             f"Tools completed {value['tools_completed']}"]
    if value['tools_failed']:
        parts.append(f"Failed {value['tools_failed']}")
    parts.append('Activity just now' if age < 3 else f'Last activity {elapsed_text(age)} ago')
    return ' | '.join(parts)
