"""Shared, explicit browser lifecycle and private local worker transport."""

from contextlib import contextmanager
import fcntl
import http.client
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import threading
import time

from .installation import prerequisites
from .state import atomic_write, prepare_state_directory

ROOT = Path(__file__).resolve().parents[1]
VERSION = '25.16.0'


def directory(state_dir):
    root = prepare_state_directory(state_dir) / 'browser'
    root.mkdir(mode=0o700, exist_ok=True)
    root.chmod(0o700)
    return root


def runtime_directory():
    return Path(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local/share'))) / 'qode/browser-runtime'


def install(node='node'):
    node, npm = prerequisites(node)
    root = runtime_directory()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in ('package.json', 'package-lock.json'):
        shutil.copyfile(ROOT / 'scripts/browser_runtime' / name, root / name)
    subprocess.run([npm, 'ci', '--prefix', str(root), '--ignore-scripts', '--no-audit', '--no-fund'],
                   env={**os.environ, 'PATH': str(Path(node).parent) + os.pathsep + os.environ.get('PATH', '')}, check=True)


def executable():
    supplied = os.environ.get('QODE_BROWSER_EXECUTABLE')
    candidate = shutil.which(supplied) if supplied else next((shutil.which(name) for name in
        ('google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser') if shutil.which(name)), None)
    if not candidate:
        raise ValueError('Chrome or Chromium is missing. Install a Linux browser, or set QODE_BROWSER_EXECUTABLE.')
    if candidate.startswith('/mnt/') or candidate.lower().endswith('.exe'):
        raise ValueError('The dedicated Qode browser requires a Linux Chrome/Chromium executable, including under WSL.')
    return candidate


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__('localhost', timeout=45)
        self.path = str(path)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def _request(root, data):
    connection = UnixConnection(root / 'control.sock')
    try:
        connection.request('POST', '/', json.dumps(data), {'Content-Type': 'application/json'})
        response = connection.getresponse()
        body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise ValueError('Browser response exceeded its display limit')
        result = json.loads(body)
        if response.status != 200 or 'error' in result:
            raise ValueError(result.get('error', 'Browser request failed'))
        return result
    finally:
        connection.close()


@contextmanager
def _lock(root):
    with (root / 'startup.lock').open('a') as stream:
        os.chmod(stream.name, 0o600)
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def request(state_dir, node, data):
    root = directory(state_dir)
    action = data.get('action')
    # Inspecting UI state and shutdown never launch a worker/browser.
    if action in ('status', 'stop', 'frame', 'tabs'):
        try:
            result = _request(root, data)
            if action == 'stop':
                deadline = time.monotonic() + 5
                while (root / 'control.sock').exists() and time.monotonic() < deadline:
                    time.sleep(.05)
                if (root / 'control.sock').exists():
                    raise ValueError('Browser shutdown has not finished. Check status before reopening it.')
            return result
        except (FileNotFoundError, ConnectionRefusedError):
            return {'running': False, 'tabs': []}
    with _lock(root):
        try:
            _request(root, {'action': 'status'})
        except (FileNotFoundError, ConnectionRefusedError):
            package = runtime_directory() / 'node_modules/puppeteer-core/package.json'
            if not package.exists() or json.loads(package.read_text()).get('version') != VERSION:
                raise ValueError('Browser dependencies are missing. Run qode browser install once.')
            browser = executable()
            # No browser is started by harness initialization or tool discovery.
            config = {'root': str(root), 'executable': browser, 'package': str(package),
                      'headless': os.environ.get('QODE_BROWSER_HEADLESS', 'true').lower() not in ('0', 'false')}
            atomic_write(root / 'worker.json', json.dumps(config))
            log = (root / 'worker.log').open('ab')
            os.chmod(log.name, 0o600)
            try:
                child = subprocess.Popen([node, str(ROOT / 'scripts/browser_runtime/worker.mjs'), str(root / 'worker.json')],
                                         stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
            finally:
                log.close()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                try:
                    _request(root, {'action': 'status'})
                    threading.Thread(target=child.wait, name='qode-browser-owner', daemon=True).start()
                    break
                except (FileNotFoundError, ConnectionRefusedError):
                    if child.poll() is not None:
                        raise ValueError('Browser worker could not start. Check browser/worker.log in Qode state.')
                    time.sleep(.05)
            else:
                child.terminate()
                child.wait(timeout=5)
                raise ValueError('Browser worker startup timed out')
    return _request(root, data)


def command(config, action, url=None, headless=None):
    from .executables import linux_node
    node = linux_node(config.model_service_node)
    if action == 'install':
        install(node)
        print('Browser dependencies installed. Use qode browser open [URL].')
        return 0
    result = request(config.state_dir, node, {'action': 'open' if action == 'start' else action,
                                            **({'url': url} if url else {}),
                                            **({'headless': headless} if headless is not None else {})})
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0
