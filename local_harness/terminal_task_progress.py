"""Validate presentation metadata independently of model/tool text and approvals."""
import time
from .terminal_text import terminal_text
from .terminal_ui import elapsed_text

PHASES = {'preparing', 'waiting', 'reasoning', 'responding', 'tool_call', 'tools',
          'approval', 'finishing', 'completed', 'failed', 'interrupted', 'blocked', 'limited', 'stopped'}


def progress_snapshot(event):
    if event.get('phase') not in PHASES or not isinstance(event.get('label'), str) or len(event['label']) > 160:
        raise ValueError('Invalid task progress phase')
    result = {'phase': event['phase'], 'label': terminal_text(event['label'])}
    for key in ('step', 'requests', 'tools_completed', 'tools_failed', 'active_tools', 'started_at', 'last_activity_at'):
        value = event.get(key)
        if type(value) is not int or not 0 <= value <= 2 ** 53 - 1:
            raise ValueError('Invalid task progress counter')
        result[key] = value
    return result


def progress_detail(value):
    age = max(0, int(time.time() - value['last_activity_at'] / 1000))
    parts = [f"Step {value['step']}", f"Model requests {value['requests']}",
             f"Tools completed {value['tools_completed']}"]
    if value['tools_failed']:
        parts.append(f"Failed {value['tools_failed']}")
    parts.append('Activity just now' if age < 3 else f'Last activity {elapsed_text(age)} ago')
    return ' | '.join(parts)
