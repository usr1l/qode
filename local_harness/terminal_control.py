"""Private terminal transport for native permission and approval services."""

import json
from pathlib import Path
import queue
import re
import socket
import sys
import tempfile
import threading


MAX_FRAME = 256 * 1024
OUTCOMES = {'allowed-once', 'rejected', 'cancelled', 'unavailable'}


def _text(value, label, maximum=4096):
    if not isinstance(value, str) or not value or len(value) > maximum or '\0' in value:
        raise ValueError('Invalid terminal control ' + label)
    return value


def permission_state(value):
    """Validate native presentation data without defining a second preset table."""
    if not isinstance(value, dict):
        raise ValueError('Invalid native permission state')
    session = value.get('sessionId')
    if session is not None and (not isinstance(session, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,256}', session)):
        raise ValueError('Invalid permission session identity')
    for key in ('current', 'defaultPreset', 'sandbox', 'approval'):
        _text(value.get(key), key, 256)
    options = value.get('options')
    if not isinstance(options, list) or not 0 < len(options) <= 128:
        raise ValueError('Invalid native permission catalog')
    seen = set()
    for option in options:
        if not isinstance(option, dict):
            raise ValueError('Invalid native permission option')
        name = _text(option.get('value'), 'preset', 256)
        if name in seen:
            raise ValueError('Duplicate native permission option')
        seen.add(name)
        _text(option.get('name'), 'preset label', 512)
        for key in ('sandbox', 'approval'):
            _text(option.get(key), 'preset ' + key, 256)
        if 'description' in option and (not isinstance(option['description'], str) or len(option['description']) > 8192):
            raise ValueError('Invalid native permission description')
    return value


def control_overlay(operation='turn', **settings):
    scripts = Path(__file__).resolve().parents[1] / 'scripts'
    runtime = scripts / 'deepseek_runtime'
    rows = [{'insert': [{'id': 'qode-terminal-control', 'name': str(runtime / 'terminal-control/index.mjs'),
                         'config': {'operation': operation, **settings}}]}]
    if operation in ('skill-list', 'skill-check'):
        rows.insert(0, {'insert': [{'id': 'qode-skill-preflight', 'name': str(runtime / 'skill-preflight/index.mjs'),
                                    'config': {'python': sys.executable, 'helper': str(scripts / 'skill_preflight.py')}}]})
    if operation == 'turn':
        rows.append({'id': 'headless-runner', 'inject': ['headlessStartup', 'qodeTerminalControl']})
    else:
        rows.extend([{'id': 'headless-startup', 'disabled': True},
                     {'id': 'headless-runner', 'disabled': True}])
    return rows


class TerminalControl:
    """NDJSON on an inherited socket, independent of model text and tool stdout.

    The reader can withdraw a prompt while the main thread owns terminal input.
    Only the main thread calls the user's answerer or sends an approval response.
    """

    def __init__(self, callback=None, *, result_validator=permission_state):
        self.callback = callback or (lambda event, cancelled: None)
        self.parent, self.child = socket.socketpair()
        self.parent.settimeout(.1)
        self.events = queue.Queue(maxsize=64)
        # The main-thread signal handler can withdraw approvals while poll owns it.
        self.lock = threading.RLock()
        self.pending = {}
        self.stop = threading.Event()
        self.closed = threading.Event()
        self.error = None
        self.ready = False
        self.result = None
        self.result_validator = result_validator
        self.state = None
        self.prompting = False
        self.interrupted = False
        self.owner = None
        self.owner_exited = False
        self.thread = None

    def start(self, owner=None):
        self.owner = owner
        self.child.close()
        self.thread = threading.Thread(target=self._read, name='qode-terminal-control', daemon=True)
        self.thread.start()

    def cancel(self):
        self.interrupted = True
        self.withdraw()

    def withdraw(self):
        with self.lock:
            for event in self.pending.values():
                event.set()

    def fail(self, error):
        if self.error is None:
            self.error = error
        self.cancel()

    def _receive(self, frame):
        if not isinstance(frame, dict):
            raise ValueError('Invalid terminal control frame')
        kind = frame.get('type')
        if not self.ready:
            if kind != 'ready' or type(frame.get('version')) is not int or frame['version'] != 1:
                raise ValueError('Unsupported terminal control protocol')
            self.ready = True
        elif kind == 'permissions':
            self.state = permission_state(frame)
        elif kind == 'result':
            if self.result is not None:
                raise ValueError('Duplicate terminal permission result')
            self.result = self.result_validator(frame.get('result'))
        elif kind == 'approval':
            identity = _text(frame.get('id'), 'approval identity', 128)
            _text(frame.get('sessionId'), 'approval session', 256)
            _text(frame.get('toolName'), 'approval tool', 256)
            if 'reason' in frame and not isinstance(frame['reason'], str):
                raise ValueError('Invalid terminal approval reason')
            with self.lock:
                if identity in self.pending:
                    raise ValueError('Duplicate pending terminal approval')
                self.pending[identity] = threading.Event()
                if self.interrupted or self.owner_exited:
                    self.pending[identity].set()
        elif kind == 'approval_closed':
            identity = _text(frame.get('id'), 'approval identity', 128)
            if frame.get('outcome') not in OUTCOMES:
                raise ValueError('Invalid terminal approval outcome')
            with self.lock:
                event = self.pending.pop(identity, None)
                if event is not None:
                    event.set()
        elif kind == 'error':
            raise ValueError('DeepSeek permission control: ' + _text(frame.get('message'), 'error'))
        else:
            raise ValueError('Unexpected terminal control message')
        try:
            self.events.put_nowait(frame)
        except queue.Full as exc:
            raise ValueError('Terminal control message queue exceeded its limit') from exc

    def _read(self):
        buffer = bytearray()
        try:
            while not self.stop.is_set():
                if self.owner is not None and self.owner.poll() is not None:
                    self.owner_exited = True
                    self.withdraw()
                try:
                    chunk = self.parent.recv(65536)
                except socket.timeout:
                    continue
                if not chunk:
                    if buffer:
                        raise ValueError('Incomplete terminal control frame')
                    break
                buffer.extend(chunk)
                while b'\n' in buffer:
                    line, _, remaining = buffer.partition(b'\n')
                    buffer[:] = remaining
                    if len(line) > MAX_FRAME:
                        raise ValueError('Terminal control frame exceeds 256 KiB')
                    self._receive(json.loads(line))
                if len(buffer) > MAX_FRAME:
                    raise ValueError('Terminal control frame exceeds 256 KiB')
        except (OSError, ValueError, RecursionError) as exc:
            if not self.stop.is_set() and not (self.interrupted and isinstance(exc, OSError)):
                self.fail(exc)
        finally:
            self.closed.set()
            with self.lock:
                for event in self.pending.values():
                    event.set()

    def poll(self):
        if self.error is not None:
            raise ValueError(str(self.error)) from self.error
        for _ in range(64):
            try:
                frame = self.events.get_nowait()
            except queue.Empty:
                return
            if frame['type'] != 'approval':
                self.callback(frame, self.closed)
                continue
            identity = frame['id']
            with self.lock:
                cancelled = self.pending.get(identity)
            if cancelled is None or cancelled.is_set():
                continue
            self.prompting = True
            try:
                try:
                    outcome = self.callback(frame, cancelled)
                except KeyboardInterrupt:
                    if not self.interrupted:
                        raise
                    outcome = 'cancelled'
            finally:
                self.prompting = False
            if outcome not in OUTCOMES:
                outcome = 'unavailable'
            with self.lock:
                current = self.pending.pop(identity, None)
            if current is None or self.closed.is_set():
                continue
            if cancelled.is_set():
                outcome = 'cancelled'
            message = {'type': 'approval_response', 'id': identity, 'outcome': outcome}
            self.parent.sendall((json.dumps(message) + '\n').encode())

    def finish(self):
        self.owner_exited = True
        self.withdraw()
        if self.thread is not None:
            self.thread.join(1)
        self.poll()

    def close(self):
        self.stop.set()
        self.cancel()
        for stream in (self.parent, self.child):
            try:
                stream.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            stream.close()
        if self.thread is not None:
            self.thread.join(1)


def permissions_request(config, *, workspace, session_id=None, preset=None):
    """Inspect or change native permissions without loading or prompting a model."""
    from .deepseek_launch import run_child, runtime_environment, validate_session_id
    from .deepseek_runtime import patch_runtime
    from .executables import linux_node
    from .harnesses import executable_version
    from .state import atomic_write, prepare_state_directory
    if not Path(workspace).is_absolute() or not Path(workspace).is_dir():
        raise ValueError('The permission workspace must be an existing absolute directory')
    settings = {}
    if session_id is not None:
        settings['sessionId'] = validate_session_id(session_id)
    if preset is not None:
        if session_id is None:
            raise ValueError('A saved session is required to persist a permission change')
        settings['preset'] = _text(preset, 'preset', 256)
    executable, _ = executable_version(config.executable)
    runtime = patch_runtime(executable, apply=False)
    node = linux_node(config.model_service_node)
    prepare_state_directory(config.state_dir)
    home = Path(config.state_dir) / 'deepseek'
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    control = TerminalControl()
    diagnostics = []
    def output(channel, line):
        if channel == 'stderr':
            diagnostics.append(line[-2000:])
            del diagnostics[:-4]
    try:
        with tempfile.TemporaryDirectory(prefix='permissions-', dir=home) as temporary:
            patch = Path(temporary) / 'qode.json'
            atomic_write(patch, json.dumps(control_overlay('set' if preset is not None else 'inspect', **settings)))
            args = [node, str(Path(executable).resolve()), '--profile', 'headless', '--patch', str(patch)]
            code = run_child(args, runtime_environment(home, runtime, node), output=output,
                             workspace=workspace, control=control, timeout=15)
        if code != 0 or control.result is None:
            raise ValueError('Cannot read or change native permissions: ' + ('\n'.join(diagnostics) or f'exit {code}'))
        if control.result['sessionId'] != session_id:
            raise ValueError('DeepSeek returned a different permission session')
        if preset is not None and control.result['current'] != preset:
            raise ValueError('DeepSeek did not confirm the selected permission preset')
        return control.result
    finally:
        control.close()


def native_command_result(value):
    if (not isinstance(value, dict) or value.get('schema') != 'qode.native-command'
            or type(value.get('version')) is not int or value['version'] != 1):
        raise ValueError('Unsupported native command result')
    if value.get('operation') not in ('context', 'compact', 'tools', 'tools-reset', 'skill-check', 'skill-list'):
        raise ValueError('Unexpected native command operation')
    from .session_identity import validate_session_id
    validate_session_id(value.get('sessionId'))
    if not isinstance(value.get('result'), dict):
        raise ValueError('Invalid native command data')
    return value


def native_control_request(config, *, workspace, session_id, operation='context', output=None,
                           native_state_dir=None, skill_name=None, report_path=None):
    """Use the native idle-session command service under its exclusive writer lease.

    Only explicit compact may generate. Its relay retains the real shared model
    coordinator even when a diagnostic caller isolates native history/sidecars.
    """
    from dataclasses import replace
    from .deepseek_launch import launch_patch, run_child, runtime_environment, validate_session_id
    from .deepseek_runtime import patch_runtime
    from .executables import linux_node
    from .harnesses import executable_version
    from .model_relay import ModelRelay
    from .state import atomic_write, prepare_state_directory
    if operation not in ('context', 'compact', 'tools', 'tools-reset', 'skill-check', 'skill-list'):
        raise ValueError('Choose context, compact, tools, tools-reset, skill-check or skill-list')
    if not Path(workspace).is_absolute() or not Path(workspace).is_dir():
        raise ValueError('Choose an existing absolute conversation workspace')
    session_id = validate_session_id(session_id)
    executable, _ = executable_version(config.executable)
    runtime = patch_runtime(executable, apply=False)
    node = linux_node(config.model_service_node)
    state = prepare_state_directory(native_state_dir or config.state_dir)
    native_config = replace(config, state_dir=str(state))
    if hasattr(config, '_source_path'):
        object.__setattr__(native_config, '_source_path', config._source_path)
    home = state / 'deepseek'
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    control = TerminalControl(result_validator=native_command_result)
    errors = []
    def receive(channel, line):
        if channel == 'stderr':
            errors.append(line[-2000:])
            del errors[:-4]
        if output is not None:
            output(channel, line)
    relay = None
    try:
        relay = ModelRelay(config)
        with tempfile.TemporaryDirectory(prefix='command-', dir=home) as temporary:
            patch = Path(temporary) / 'qode.json'
            settings = {'sessionId': session_id}
            if operation == 'skill-check':
                settings['skillName'] = _text(skill_name, 'skill name', 256)
                if report_path is not None:
                    settings['reportPath'] = str(report_path)
            rows = launch_patch(native_config, relay.endpoint, web=False, catalog=relay.catalog,
                                runtime_package=runtime / '@deepseek-ai/dsh/package.json', terminal_events=True)
            rows.extend(control_overlay(operation, **settings))
            atomic_write(patch, json.dumps(rows))
            args = [node, str(Path(executable).resolve()), '--profile', 'headless', '--patch', str(patch)]
            with relay.compaction.channel() as fd:
                code = run_child(args, runtime_environment(home, runtime, node), output=receive,
                                 workspace=workspace, control=control, compaction_fd=fd,
                                 timeout=None if operation == 'compact' else 20)
        if code == 130:
            raise KeyboardInterrupt
        if code == 143:
            raise SystemExit(143)
        if code != 0 or control.result is None:
            raise ValueError('Native command failed: ' + ('\n'.join(errors) or f'exit {code}'))
        if control.result['sessionId'] != session_id or control.result['operation'] != operation:
            raise ValueError('DeepSeek returned a different native command identity')
        return control.result
    finally:
        control.close()
        if relay is not None:
            relay.close()
