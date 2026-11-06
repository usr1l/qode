#!/usr/bin/env python3
"""Bounded settings-only bridge for the private native thread extension."""
import json
from dataclasses import replace
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_harness.config import RuntimeConfig, saved_settings
from local_harness.thread_settings import ensure_thread, save_thread, thread_defaults, thread_fields, view_thread


def request(path, data, state_dir=None):
    if not isinstance(data, dict):
        raise ValueError('Send a thread settings object')
    config = saved_settings(path) if path else RuntimeConfig()
    if state_dir is not None:
        config = replace(config, state_dir=state_dir)
    session_id = data.get('session_id')
    if not session_id:
        raise ValueError('A native session ID is required')
    action = data.get('action')
    allowed = {'action', 'session_id', 'defaults', 'model_key', 'model'} if action in ('read', 'initialize') else {
        'action', 'session_id', 'settings', 'revision', 'model'}
    if set(data) - allowed:
        raise ValueError('Unknown thread settings field')
    defaults = data.get('defaults')
    if 'model_key' in data:
        from local_harness.models import validate_model_key
        validate_model_key(data['model_key'])
        if path and Path(path).exists():
            defaults = thread_defaults(config, data['model_key'])
    if action == 'read':
        result = view_thread(config, session_id, defaults)
    elif action == 'initialize':
        result = ensure_thread(config, session_id, defaults)
    elif action == 'save':
        result = save_thread(config, session_id, data.get('settings'), data.get('revision'), model=data.get('model'))
    else:
        raise ValueError('Unknown thread settings action')
    return thread_fields(result, data.get('model'))


if __name__ == '__main__':
    try:
        if len(sys.argv) != 3:
            raise ValueError('Configuration and private state paths are required')
        raw = sys.stdin.buffer.read(16385)
        if len(raw) > 16384:
            raise ValueError('Thread settings request is too large')
        print(json.dumps({'result': request(sys.argv[1], json.loads(raw), sys.argv[2])}, allow_nan=False))
    except (OSError, ValueError, TypeError) as exc:
        print(json.dumps({'error': str(exc)}))
        sys.exit(1)
