"""Validate presentation metadata independently of model/tool text and approvals."""
import re
import time
from .terminal_text import terminal_text

PHASES = {'preparing', 'waiting', 'reasoning', 'responding', 'tool_call', 'tools',
          'approval', 'finishing', 'completed', 'failed', 'interrupted', 'blocked', 'limited', 'stopped'}
PLAN_STATUSES = {'pending': 'Pending', 'in_progress': 'In progress', 'supported': 'Supported',
                 'unresolved': 'Unresolved'}
PLAN_ID = re.compile(r'[A-Za-z0-9_-]{1,48}')


def _research_plan(value):
    if not isinstance(value, dict):
        raise ValueError('Invalid research plan')
    revision, items = value.get('revision'), value.get('items')
    if type(revision) is not int or not 0 < revision <= 2 ** 53 - 1 \
            or not isinstance(items, list) or not 1 <= len(items) <= 20:
        raise ValueError('Invalid research plan')
    entries = []
    identifiers = set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('Invalid research plan item')
        identifier, question, status = item.get('id'), item.get('question'), item.get('status')
        if not isinstance(identifier, str) or not PLAN_ID.fullmatch(identifier) or identifier in identifiers \
                or not isinstance(question, str) or not 0 < len(question) <= 220 \
                or not isinstance(status, str) or status not in PLAN_STATUSES:
            raise ValueError('Invalid research plan item')
        question = ' '.join(terminal_text(question).split())
        entries.append({'id': identifier, 'question': question, 'status': status})
        identifiers.add(identifier)
    return {'revision': revision, 'items': entries}


def progress_snapshot(event):
    if event.get('phase') not in PHASES or not isinstance(event.get('label'), str) or len(event['label']) > 160:
        raise ValueError('Invalid task progress phase')
    result = {'phase': event['phase'], 'label': terminal_text(event['label'])}
    for key in ('step', 'requests', 'tools_completed', 'tools_failed', 'active_tools', 'started_at', 'last_activity_at'):
        value = event.get(key)
        if type(value) is not int or not 0 <= value <= 2 ** 53 - 1:
            raise ValueError('Invalid task progress counter')
        result[key] = value
    entries = event.get('research_checkpoints', [])
    if not isinstance(entries, list) or len(entries) > 6:
        raise ValueError('Invalid research checkpoints')
    checkpoints = []
    last = 0
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError('Invalid research checkpoint')
        identifier, text = entry.get('id'), entry.get('text')
        if type(identifier) is not int or not last < identifier <= 2 ** 53 - 1 \
                or not isinstance(text, str) or not 0 < len(text) <= 160:
            raise ValueError('Invalid research checkpoint')
        checkpoints.append({'id': identifier, 'text': terminal_text(text)})
        last = identifier
    result['research_checkpoints'] = checkpoints
    if event.get('research_plan') is not None:
        result['research_plan'] = _research_plan(event['research_plan'])
    return result


def progress_detail(value):
    age = max(0, int(time.time() - value['last_activity_at'] / 1000))
    parts = [f"Step {value['step']}", f"Model requests {value['requests']}",
             f"Tools completed {value['tools_completed']}"]
    if value['tools_failed']:
        parts.append(f"Failed {value['tools_failed']}")
    parts.append('Activity just now' if age < 3 else f'Last activity {age}s ago')
    return ' | '.join(parts)


def research_plan_update(items, previous):
    supported = sum(item['status'] == 'supported' for item in items)
    unresolved = sum(item['status'] == 'unresolved' for item in items)
    total = f'{supported}/{len(items)} supported' + (f', {unresolved} unresolved' if unresolved else '')
    rows = [f'Research plan ({total})']
    before = {item['id']: item for item in previous}
    rows.extend(f"{PLAN_STATUSES[item['status']]}. {item['question']}"
                for item in items if before.get(item['id']) != item)
    return '\n'.join(rows)
