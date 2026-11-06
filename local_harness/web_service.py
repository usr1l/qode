"""One reusable native browser service per application state directory."""

from contextlib import contextmanager
from dataclasses import asdict
import fcntl
import http.client
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit
import uuid

from .state import atomic_write, prepare_state_directory
from .errors import HarnessError
from .terminal_text import terminal_text

ROOT = Path(__file__).resolve().parents[1]
START_TIMEOUT = 25


def _read_record(state):
    path = Path(state) / 'web-service.json'
    if not path.exists():
        return None
    if path.is_symlink() or path.stat().st_size > 16384:
        raise ValueError('Invalid browser-service record.')
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise ValueError('Invalid browser-service record.')
    return value


def _process_start(pid):
    if type(pid) is not int or pid <= 1:
        return None
    try:
        value = (Path('/proc') / str(pid) / 'stat').read_text().rsplit(')', 1)[1].split()
        return None if value[0] == 'Z' else value[19]
    except (OSError, IndexError):
        return None


def _alive(record):
    if not (record and record.get('start') and _process_start(record.get('pid')) == record['start']):
        return False
    try:
        arguments = (Path('/proc') / str(record['pid']) / 'cmdline').read_bytes().split(b'\0')
        return len(arguments) >= 3 and arguments[1] == os.fsencode(ROOT / 'scripts/web_service.py')
    except OSError:
        return False


def _url(value, port):
    if (type(port) is not int or not 1 <= port <= 65535 or not isinstance(value, str) or not re.fullmatch(
            r'http://127\.0\.0\.1(?::\d+)?/\?token=[A-Za-z0-9_-]{16,512}', value)):
        raise ValueError('The browser server did not provide a valid local address.')
    if (urlsplit(value).port or 80) != port:
        raise ValueError('The browser server did not provide a valid local address.')
    return value


def _ready(record):
    if not _alive(record) or record.get('phase') != 'ready':
        return False
    url = _url(record.get('url'), record.get('port'))
    connection = http.client.HTTPConnection('127.0.0.1', record['port'], timeout=1)
    try:
        parsed = urlsplit(url)
        connection.request('GET', parsed.path + '?' + parsed.query)
        response = connection.getresponse()
        # The pinned native server exchanges its launch token for a browser cookie.
        return (response.status == 303 and response.getheader('Location') == './'
                and response.getheader('Set-Cookie', '').startswith('dsh-auth-') and _alive(record))
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()


@contextmanager
def _control(state):
    path = prepare_state_directory(state) / '.web-control.lock'
    with path.open('a') as lock:
        path.chmod(0o600)
        end = time.monotonic() + START_TIMEOUT + 5
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= end:
                    raise ValueError('Another browser startup or stop is still running. Try qode web --status.')
                time.sleep(.05)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def service_status(config):
    record = _read_record(config.state_dir)
    return record if _alive(record) else None


def _signal_owner(record):
    """Pin the process before checking its creation time; never signal a reused PID."""
    if not _alive(record):
        return
    try:
        descriptor = os.pidfd_open(record['pid'])
    except ProcessLookupError:
        return
    try:
        if _alive(record):
            signal.pidfd_send_signal(descriptor, signal.SIGTERM)
    finally:
        os.close(descriptor)


def ensure_service(config, *, port=None):
    if port is not None and (type(port) is not int or not 1 <= port <= 65535):
        raise ValueError('Port must be between 1 and 65535')
    with _control(config.state_dir):
        record = service_status(config)
        if record:
            if port is not None and record.get('port') != port:
                raise ValueError(f"The browser server already uses port {record.get('port')}. Stop it before changing ports.")
            if _ready(record):
                return record
            raise ValueError('The existing browser process is not ready. Use qode web --status; stop it explicitly before restarting.')
        # Native launch acquires the browser lease before constructing the relay.
        # Foreground/older owners are preserved; this client never takes their lease.
        state = Path(config.state_dir)
        launch_id = uuid.uuid4().hex
        snapshot = state / ('web-start-' + launch_id + '.json')
        atomic_write(snapshot, json.dumps({'config': asdict(config), 'source': getattr(config, '_source_path', None),
                                         'port': config.web_port if port is None else port, 'id': launch_id}, allow_nan=False))
        log_path = state / 'web-service.log'
        try:
            fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, 'w') as log:
                child = subprocess.Popen([sys.executable, str(ROOT / 'scripts/web_service.py'), str(snapshot)],
                                         stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                         start_new_session=True, cwd=Path.cwd())
            threading.Thread(target=child.wait, daemon=True).start()
            end = time.monotonic() + START_TIMEOUT
            while time.monotonic() < end:
                record = _read_record(state)
                if record and record.get('id') == launch_id and _ready(record):
                    return record
                if child.poll() is not None:
                    reason = record.get('error') if record and record.get('id') == launch_id else None
                    raise ValueError((reason or 'Browser startup failed.') + f' See {log_path}')
                time.sleep(.1)
            record = _read_record(state)
            if record and record.get('id') == launch_id:
                _signal_owner(record)
            else:
                child.terminate()
            raise ValueError(f'Browser startup timed out; cleanup requested. See {log_path}')
        finally:
            snapshot.unlink(missing_ok=True)


def stop_service(config):
    from .coordination import model_access
    with _control(config.state_dir):
        record = service_status(config)
        if record is None:
            return False
        # Do not interrupt active inference just to close its browser host.
        with model_access(config.state_dir, exclusive=True):
            _signal_owner(record)
            end = time.monotonic() + 15
            while _alive(record) and time.monotonic() < end:
                time.sleep(.1)
            if _alive(record):
                raise ValueError('Browser shutdown is still pending; inspect qode web --status.')
        return True


def open_browser(config, url):
    from .deepseek_runtime import patch_runtime
    from .executables import linux_node
    from .harnesses import executable_version
    executable, _ = executable_version(config.executable)
    runtime = patch_runtime(executable, apply=False)
    subprocess.run([linux_node(config.model_service_node), str(ROOT / 'scripts/deepseek_runtime/open-web.mjs'),
                    str(runtime), url], check=True, timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def start_for_terminal(config, notify):
    """Keep rendering/input available while the separate browser process starts."""
    def start():
        try:
            record = ensure_service(config)
            notify('Browser ready: ' + record['url'] + '\nOpen it with qode web. Stop it with qode web --stop.')
        except (HarnessError, OSError, ValueError, subprocess.SubprocessError) as exc:
            notify('Browser unavailable: ' + terminal_text(str(exc)) + '\nThe terminal remains available. Retry with qode web.')
    thread = threading.Thread(target=start, name='qode-web-start', daemon=True)
    thread.start()
    return thread


def serve(snapshot):
    """Private supervisor entry point; the native runtime remains the browser owner."""
    from .config import RuntimeConfig, read_values
    from .deepseek_launch import launch
    payload = read_values(snapshot)
    config = RuntimeConfig(**payload['config'])
    if payload.get('source'):
        object.__setattr__(config, '_source_path', payload['source'])
    path = Path(config.state_dir) / 'web-service.json'
    record = {'id': payload['id'], 'pid': os.getpid(), 'start': _process_start(os.getpid()),
              'port': payload['port'], 'phase': 'starting', 'checkout': str(ROOT)}
    def save():
        atomic_write(path, json.dumps(record))
    save()
    Path(snapshot).unlink(missing_ok=True)
    logged = 0
    def output(channel, line):
        nonlocal logged
        prefix = 'dsh web: '
        if line.startswith(prefix + 'http://'):
            record.update(url=_url(line[len(prefix):].strip(), payload['port']), phase='ready')
            save()
        elif channel == 'stderr' and logged < 2 * 1024 * 1024:
            text = terminal_text(line)[:4096]
            logged += len(text)
            print(text, file=sys.stderr, flush=True)
    try:
        result = launch(config, web=True, port=payload['port'], no_open=True, web_output=output)
        record['phase'] = 'stopped' if result in (0, 130, 143) else 'failed'
        if record['phase'] == 'failed':
            record['error'] = f'Native browser process exited with code {result}.'
        return result
    except (HarnessError, OSError, ValueError, subprocess.SubprocessError) as exc:
        record.update(phase='failed', error=terminal_text(str(exc))[:1000])
        return 1
    finally:
        record.pop('url', None)
        save()
