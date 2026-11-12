"""Bounded reads of DeepSeek's own history; no Qode conversation database."""

import json
import math
from pathlib import Path
import shutil
import subprocess

from .session_identity import validate_session_id
from .deepseek_runtime import patch_runtime
from .executables import linux_node
from .terminal_text import terminal_text


def _request(config, action, session_id=None):
    home = Path(config.state_dir) / 'deepseek'
    if not (home / 'sessions').exists() and action == 'list':
        return {'chats': [], 'hasMore': False}
    executable = shutil.which(str(Path(config.executable).expanduser()))
    if not executable:
        raise ValueError('DeepSeek Harness is needed to read saved chats. Run qode harness configure.')
    root = patch_runtime(executable, apply=False)
    script = Path(__file__).resolve().parents[1] / 'scripts/deepseek_runtime/history.mjs'
    arguments = [linux_node(config.model_service_node), '--max-old-space-size=128', str(script),
                 str(root), str(home), action]
    if session_id is not None:
        arguments.append(validate_session_id(session_id))
    try:
        result = subprocess.run(arguments, capture_output=True, text=True, timeout=8)
    except subprocess.TimeoutExpired as exc:
        raise ValueError('Reading saved chats timed out. No conversation was changed.') from exc
    if result.returncode:
        raise ValueError('Cannot read saved chats: ' + terminal_text(result.stderr[-1200:]).strip())
    if len(result.stdout) > 1024 * 1024:
        raise ValueError('Saved-chat response exceeds the display limit.')
    try:
        value = json.loads(result.stdout)
    except (ValueError, RecursionError) as exc:
        raise ValueError('DeepSeek returned invalid saved-chat data.') from exc
    if not isinstance(value, dict):
        raise ValueError('DeepSeek returned invalid saved-chat data.')
    return value


def list_chats(config):
    value = _request(config, 'list')
    rows = value.get('chats')
    if not isinstance(rows, list) or len(rows) > 200:
        raise ValueError('Invalid saved-chat list.')
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Invalid saved-chat entry.')
        identifier = validate_session_id(row.get('id'))
        if (identifier in seen or not isinstance(row.get('cwd'), str) or '\0' in row['cwd']
                or len(row['cwd']) > 4096 or not Path(row['cwd']).is_absolute()):
            raise ValueError('Invalid saved-chat identity or workspace.')
        seen.add(identifier)
        if (not isinstance(row.get('title'), str) or type(row.get('updatedAt')) not in (int, float)
                or not math.isfinite(row['updatedAt'])):
            raise ValueError('Invalid saved-chat metadata.')
        row['title'] = terminal_text(row['title']).replace('\n', ' ').replace('\t', ' ')[:240]
    return rows, bool(value.get('hasMore'))


def read_chat(config, row):
    value = _request(config, 'read', row['id'])
    if value.get('id') != row['id'] or value.get('cwd') != row['cwd']:
        raise ValueError('The saved chat changed identity. Reopen the chat picker.')
    messages = value.get('messages')
    if not isinstance(messages, list) or len(messages) > 60:
        raise ValueError('Invalid saved-chat preview.')
    for message in messages:
        if (not isinstance(message, dict) or message.get('role') not in ('user', 'assistant')
                or not isinstance(message.get('text'), str)):
            raise ValueError('Invalid saved-chat message.')
    if sum(len(message['text']) for message in messages) > 100000:
        raise ValueError('Saved-chat preview exceeds the display limit.')
    if not Path(row['cwd']).is_dir():
        raise ValueError('The saved workspace is unavailable: ' + row['cwd'])
    return messages, bool(value.get('truncated'))


def choose_chat(config, current, workspace, view):
    view.status('Reading saved chats')
    rows, has_more = list_chats(config)
    rows.sort(key=lambda row: (row['cwd'] != workspace, row['cwd'], -row['updatedAt']))
    options = [('new', 'New conversation')]
    groups = {'new': 'Current workspace'}
    by_id = {}
    for row in rows:
        value = 'session:' + row['id']
        by_id[value] = row
        options.append((value, row['title'] + ('  (current)' if row['id'] == current else '')))
        groups[value] = terminal_text(row['cwd']).replace('\n', r'\n').replace('\t', r'\t')
    title = f'Chats ({len(rows)} saved)' + ('; showing 200' if has_more else '')
    selected = view.choose_chat(title, options, 'session:' + current if current else 'new', groups)
    if selected is None:
        return None
    if selected == 'new':
        return {'id': None, 'cwd': workspace, 'messages': [], 'truncated': False, 'title': 'New conversation'}
    if selected not in by_id:
        raise ValueError('Choose a displayed chat.')
    row = by_id[selected]
    view.status('Opening saved chat')
    messages, truncated = read_chat(config, row)
    return {**row, 'messages': messages, 'truncated': truncated}
