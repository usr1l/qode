#!/usr/bin/env python3
"""Bounded settings-only bridge for the private native thread extension."""
import json
from dataclasses import replace
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_harness.config import RuntimeConfig, saved_settings
from local_harness.model_profiles import REASONING_FIELDS
from local_harness.thread_settings import ensure_thread, save_thread, thread_defaults, view_thread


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
    allowed = {'action', 'session_id', 'defaults', 'model_key', 'reasoning'} if action in ('read', 'initialize') else {
        'action', 'session_id', 'settings', 'revision', 'reasoning'}
    if action == 'initialize':
        allowed.add('preserve_reasoning_default')
    if set(data) - allowed:
        raise ValueError('Unknown thread settings field')
    defaults = data.get('defaults')
    reasoning = data.get('reasoning')
    if 'model_key' in data:
        from local_harness.models import validate_model_key
        validate_model_key(data['model_key'])
        if path and Path(path).exists():
            defaults = thread_defaults(config, data['model_key'])
    preserve = data.get('preserve_reasoning_default', False)
    if type(preserve) is not bool:
        raise ValueError('Invalid reasoning migration option')
    if preserve:
        # Established native conversations without a sidecar previously used
        # the model's own behavior. Profiles seed reasoning only in new chats.
        if defaults is None:
            defaults = thread_defaults(config)
        if not isinstance(defaults, dict):
            raise ValueError('Invalid default thread settings')
        defaults = {key: value for key, value in defaults.items() if key not in REASONING_FIELDS}
        # New-chat Auto must not silently change established native sessions
        # whose missing sidecar previously selected legacy General.
        if defaults.get('tool_catalog') == 'auto':
            defaults.pop('tool_catalog')
    if action == 'read':
        return view_thread(config, session_id, defaults, reasoning=reasoning)
    if action == 'initialize':
        return ensure_thread(config, session_id, defaults, reasoning=reasoning)
    if action == 'save':
        return save_thread(config, session_id, data.get('settings'), data.get('revision'), reasoning=reasoning)
    raise ValueError('Unknown thread settings action')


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
