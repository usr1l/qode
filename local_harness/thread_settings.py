"""Private per-conversation preferences; native DeepSeek still owns chat history."""

from contextlib import contextmanager
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import re
import secrets
import stat

from .config import saved_settings
from .model_profiles import settings_for_model
from .profile_store import PROFILE_FIELDS, validate_editable_fields
from .state import atomic_write, prepare_state_directory


THREAD_KEYS = ('context_tokens', 'max_output_tokens', 'temperature')
THREAD_FIELDS = [deepcopy(field) for field in PROFILE_FIELDS if field['path'] in
                 [[key] for key in THREAD_KEYS]]
THREAD_FIELDS.append({'path': ['tool_loading'], 'label': 'Tool loading', 'type': 'enum',
                     'choices': ['lazy', 'compact', 'eager'], 'default': 'lazy',
                     'choice_labels': {'lazy': 'On demand', 'compact': 'On demand (small groups)', 'eager': 'All tools'},
                     'description': 'On demand loads optional tools when needed in the terminal and Standard mode. '
                                    'Small groups separate file editing from commands and jobs. '
                                    'Other modes retain their full catalogs. Applies to the next turn.'})
THREAD_FIELDS.append({'path': ['tool_catalog'], 'label': 'Task tools', 'type': 'enum',
                     'choices': ['general', 'coding'], 'default': 'general',
                     'choice_labels': {'general': 'General', 'coding': 'Coding'},
                     'description': 'Coding includes file editing, commands and jobs from the first request. '
                                    'Other tools remain discoverable. General already includes text web research. '
                                    'Applies to on-demand loading in the terminal and Standard mode.'})
_MAX_RECORD_BYTES = 4096
_NO_MODEL_CHECK = object()
_REASONING_EFFORTS = ('default', 'none', 'low', 'medium', 'high', 'xhigh')


def validate_thread_settings(settings):
    if (not isinstance(settings, dict) or not set(THREAD_KEYS) <= set(settings)
            or set(settings) - {*THREAD_KEYS, 'tool_loading', 'tool_catalog', 'reasoning_effort'}):
        raise ValueError('Thread settings must contain context_tokens, max_output_tokens and temperature, '
                         'with optional tool_loading, tool_catalog and reasoning_effort')
    if 'tool_loading' in settings and settings['tool_loading'] not in ('lazy', 'compact', 'eager'):
        raise ValueError('Invalid tool loading mode')
    if 'reasoning_effort' in settings and settings['reasoning_effort'] not in _REASONING_EFFORTS:
        raise ValueError('Invalid thinking effort')
    if 'tool_catalog' in settings and settings['tool_catalog'] not in ('general', 'coding'):
        raise ValueError('Invalid task tool catalog')
    validate_editable_fields(settings)
    if not math.isfinite(settings['temperature']):
        raise ValueError('Temperature must be finite')
    if settings['max_output_tokens'] >= settings['context_tokens']:
        raise ValueError('Context tokens must exceed maximum output tokens')
    settings = deepcopy(settings)
    if settings.get('reasoning_effort') == 'default':
        settings.pop('reasoning_effort')
    if settings.get('tool_catalog') == 'general':
        settings.pop('tool_catalog')
    return settings


def thread_fields(record, model=None):
    """Render the same current-model choices in both authenticated editors."""
    result = deepcopy(record)
    options = (model or {}).get('reasoning', {}).get('options', [])
    labels = {'default': 'Default (model behavior)', **{item['value']: item['label'] for item in options}}
    selected = record['settings'].get('reasoning_effort', 'default')
    description = 'Applies to this chat\'s next turn. Default leaves the model\'s behavior unchanged.'
    if selected not in labels:
        labels[selected] = ('Off' if selected == 'none' else selected.capitalize()) + ' (unavailable on loaded model)'
        description += ' Choose Default or a supported value before sending another message.'
    elif not options:
        description += ' The loaded model does not advertise thinking controls.'
    result['fields'].append({'path': ['reasoning_effort'], 'label': 'Thinking', 'type': 'enum',
                             'default': 'default', 'choices': list(labels), 'choice_labels': labels,
                             'description': description})
    return result


def thread_defaults(config, model_key=None):
    """Read saved defaults without persisting temporary environment overrides."""
    source = getattr(config, '_source_path', None)
    defaults = saved_settings(source) if source is not None else config
    key = model_key or defaults.default_model_key or defaults.model
    settings = settings_for_model(defaults, key, session=False)
    return validate_thread_settings({key: settings[key] for key in THREAD_KEYS})


def _identifier(session_id):
    # The launch layer also imports consumers of this module.
    from .deepseek_launch import validate_session_id
    identifier = validate_session_id(session_id)
    if len(identifier) > 250:
        raise ValueError('DeepSeek session ID is too long for thread settings')
    return identifier


def _directory(config, *, create=False):
    directory = Path(config.state_dir) / 'thread-settings'
    if directory.is_symlink() or directory.exists() and not directory.is_dir():
        raise ValueError('Thread settings must use a private directory')
    if create:
        prepare_state_directory(config.state_dir)
        directory.mkdir(mode=0o700, exist_ok=True)
        directory.chmod(0o700)
    return directory


@contextmanager
def _write_lock(config):
    import fcntl
    directory = _directory(config, create=True)
    descriptor = os.open(directory / '.write.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'a') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('Thread settings lock must be a regular private file')
        fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            yield directory
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate thread settings field')
        result[key] = value
    return result


def _read(directory, session_id):
    path = directory / (session_id + '.json')
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ValueError('Cannot read thread settings; expected a regular private file') from exc
    with os.fdopen(descriptor, 'r', encoding='utf-8') as stream:
        metadata = os.fstat(stream.fileno())
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > _MAX_RECORD_BYTES:
            raise ValueError('Thread settings must be a regular JSON file of at most 4 KiB')
        try:
            record = json.loads(stream.read(_MAX_RECORD_BYTES + 1), object_pairs_hook=_unique)
        except (ValueError, UnicodeError) as exc:
            raise ValueError('Cannot read damaged thread settings') from exc
    if (not isinstance(record, dict) or set(record) != {'version', 'session_id', 'revision', 'settings'}
            or type(record['version']) is not int or record['version'] != 1 or record['session_id'] != session_id
            or not isinstance(record['revision'], str) or not re.fullmatch('[0-9a-f]{64}', record['revision'])):
        raise ValueError('Invalid thread settings record')
    record['settings'] = validate_thread_settings(record['settings'])
    return record


def _view(session_id, settings, revision=None):
    return {'session_id': session_id, 'settings': deepcopy(settings), 'revision': revision,
            'initialized': revision is not None, 'fields': deepcopy(THREAD_FIELDS)}


def view_thread(config, session_id=None, defaults=None):
    """Inspect saved values or a pending new-chat draft without creating files."""
    if session_id is not None:
        session_id = _identifier(session_id)
        record = _read(_directory(config), session_id)
        if record is not None:
            return _view(session_id, record['settings'], record['revision'])
    settings = thread_defaults(config) if defaults is None else validate_thread_settings(defaults)
    return _view(session_id, settings)


def _save(directory, session_id, settings):
    record = {'version': 1, 'session_id': session_id, 'revision': secrets.token_hex(32), 'settings': settings}
    atomic_write(directory / (session_id + '.json'), json.dumps(record, sort_keys=True, allow_nan=False) + '\n')
    return _view(session_id, settings, record['revision'])


def ensure_thread(config, session_id, defaults=None):
    """Initialize only after native session creation; never reset saved choices."""
    session_id = _identifier(session_id)
    with _write_lock(config) as directory:
        record = _read(directory, session_id)
        if record is not None:
            return _view(session_id, record['settings'], record['revision'])
        settings = thread_defaults(config) if defaults is None else validate_thread_settings(defaults)
        return _save(directory, session_id, settings)


def save_thread(config, session_id, settings, revision, *, model=_NO_MODEL_CHECK):
    """Explicitly save one conversation, rejecting stale editors and bad data."""
    session_id = _identifier(session_id)
    settings = validate_thread_settings(settings)
    if revision is not None and (not isinstance(revision, str) or not re.fullmatch('[0-9a-f]{64}', revision)):
        raise ValueError('Read the thread settings before saving them')
    with _write_lock(config) as directory:
        record = _read(directory, session_id)
        current_revision = record['revision'] if record is not None else None
        if revision != current_revision:
            raise ValueError('Thread settings changed in another window. Reopen settings before saving.')
        effort = settings.get('reasoning_effort')
        previous = record['settings'].get('reasoning_effort') if record else None
        if model is not _NO_MODEL_CHECK and effort is not None and effort != previous:
            options = (model or {}).get('reasoning', {}).get('options', [])
            if effort not in [item['value'] for item in options]:
                raise ValueError('Choose a thinking effort supported by the loaded model, or Default.')
        return _save(directory, session_id, settings)
