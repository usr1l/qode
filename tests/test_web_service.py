"""Managed browser ownership without touching a user's server or model."""

from concurrent.futures import ThreadPoolExecutor
import fcntl
import http.cookiejar
import http.server
import json
import os
from pathlib import Path
import pty
import select
import socket
import subprocess
import struct
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import urllib.request

from local_harness.config import RuntimeConfig, save_settings
from local_harness.coordination import model_access
from local_harness.executables import default_deepseek_executable
from local_harness.state import browser_server_lease, prepare_state_directory
from local_harness.web_service import (ROOT, _alive, _process_start, _url, ensure_service,
                                       service_status, start_for_terminal, stop_service)


class WebServiceTests(unittest.TestCase):
    def test_reuse_does_not_spawn_or_change_port(self):
        record = {'phase': 'ready', 'port': 12345, 'url': 'local'}
        with tempfile.TemporaryDirectory() as d, patch('local_harness.web_service.service_status', return_value=record), patch(
                'local_harness.web_service._ready', return_value=True), patch('local_harness.web_service.subprocess.Popen') as spawn:
            config = RuntimeConfig(state_dir=d)
            self.assertIs(ensure_service(config), record)
            with self.assertRaisesRegex(ValueError, 'already uses port'):
                ensure_service(config, port=12346)
            spawn.assert_not_called()

    def test_status_does_not_initialize_state(self):
        with tempfile.TemporaryDirectory() as d:
            config = RuntimeConfig(state_dir=str(Path(d) / 'missing'))
            self.assertIsNone(service_status(config))
            self.assertFalse(Path(config.state_dir).exists())

    def test_unrelated_process_and_reused_pid_never_become_service_owners(self):
        record = {'pid': os.getpid(), 'start': _process_start(os.getpid()), 'phase': 'ready'}
        self.assertFalse(_alive(record))
        self.assertFalse(_alive({**record, 'start': 'wrong'}))
        with tempfile.TemporaryDirectory() as d:
            prepare_state_directory(d)
            (Path(d) / 'web-service.json').write_text(json.dumps(record))
            with patch('local_harness.web_service._signal_owner') as send:
                self.assertFalse(stop_service(RuntimeConfig(state_dir=d)))
                send.assert_not_called()

    def test_stop_refuses_active_inference_without_signalling(self):
        with tempfile.TemporaryDirectory() as d:
            prepare_state_directory(d)
            config = RuntimeConfig(state_dir=d)
            with model_access(d), patch('local_harness.web_service.service_status', return_value={'phase': 'ready'}), patch(
                    'local_harness.web_service._signal_owner') as send:
                with self.assertRaisesRegex(ValueError, 'in use'): stop_service(config)
                send.assert_not_called()

    def test_terminal_start_failure_reports_without_breaking_input(self):
        messages = []
        with patch('local_harness.web_service.ensure_service', side_effect=ValueError('port occupied')):
            thread = start_for_terminal(RuntimeConfig(), messages.append)
            thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertIn('port occupied', messages[0])
        self.assertIn('terminal remains available', messages[0])

    def test_only_exact_loopback_authenticated_urls_are_accepted(self):
        url = 'http://127.0.0.1:8765/?token=' + 'a' * 32
        self.assertEqual(_url(url, 8765), url)
        for value in (url.replace('127.0.0.1', 'example.com'), url + '&next=https://example.com',
                      url.replace(':8765', ':8766'), url + '\n'):
            with self.subTest(value=value), self.assertRaises(ValueError): _url(value, 8765)
        for port in (False, 0, 65536, '.*'):
            with self.assertRaises(ValueError): _url(url, port)

    def test_configuration_and_environment_validate_web_port(self):
        for port in (False, 0, 65536, '8765'):
            with self.assertRaises(ValueError): RuntimeConfig(web_port=port)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'config.json'
            save_settings(RuntimeConfig(web_port=9876), path)
            with patch.dict(os.environ, {'LOCAL_HARNESS_WEB_PORT': '9877'}):
                self.assertEqual(RuntimeConfig.from_env(path).web_port, 9877)


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'set QODE_TEST_DEEPSEEK=1 for native browser checks')
class NativeWebServiceTests(unittest.TestCase):
    def test_terminal_starts_browser_and_reuses_it_after_terminal_exit(self):
        self.exercise_terminal(plain=True)

    def test_full_screen_starts_browser_and_survives_its_exit(self):
        self.exercise_terminal(plain=False)

    def exercise_terminal(self, *, plain):
        from test_models import model, instance
        requests = []
        class Inventory(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_GET(self):
                requests.append(('GET', self.path))
                body = json.dumps({'models': [model('fixture', loaded_instances=[instance('fixture')])]}).encode()
                self.send_response(200); self.send_header('Content-Type', 'application/json'); self.end_headers()
                self.wfile.write(body)
            def do_POST(self):
                requests.append(('POST', self.path))
                self.send_error(500, 'No inference allowed during startup')
        inventory = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Inventory)
        threading.Thread(target=inventory.serve_forever, daemon=True).start()
        self.addCleanup(inventory.server_close); self.addCleanup(inventory.shutdown)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            config = RuntimeConfig(state_dir=str(root / 'state'), executable=default_deepseek_executable(),
                                   web_port=port, model='fixture', endpoint=f'http://127.0.0.1:{inventory.server_port}/v1')
            path = root / 'config.json'; save_settings(config, path)
            master, slave = pty.openpty()
            fcntl.ioctl(slave, 0x5414, struct.pack('HHHH', 28, 80, 0, 0))
            arguments = [str(ROOT / 'qode'), '--config', str(path)] + (['--plain'] if plain else [])
            process = subprocess.Popen(arguments, stdin=slave, stdout=slave, stderr=slave, cwd=d,
                                       env={**os.environ, 'TERM': 'xterm-256color'})
            os.close(slave)
            captured = bytearray()
            def wait_for(check, timeout=30):
                end = time.monotonic() + timeout
                while time.monotonic() < end:
                    if select.select([master], [], [], .05)[0]:
                        try: captured.extend(os.read(master, 65536))
                        except OSError: pass
                    if check(): return
                    if process.poll() is not None:
                        self.fail(f'Terminal exited before readiness ({process.returncode}): '
                                  + captured.decode(errors='replace')[-2000:])
                self.fail('Timed out: ' + captured.decode(errors='replace')[-2000:])
            try:
                wait_for(lambda: (b'qode>' if plain else b'Your workspace') in captured)
                wait_for(lambda: (b'Browser ready:' if plain else b'Browser interface ready.') in captured)
                if not plain:
                    self.assertNotIn(b'?token=', captured)
                record = service_status(config)
                self.assertEqual(record['phase'], 'ready')
                self.assertEqual((root / 'state/web-service.json').stat().st_mode & 0o777, 0o600)
                self.assertNotIn('token=', (root / 'state/web-service.log').read_text())
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
                with opener.open(record['url'], timeout=3) as response:
                    self.assertEqual(response.status, 200)
                    self.assertIn(b'<html', response.read(4096).lower())
                repeated = subprocess.run([str(ROOT / 'qode'), 'web', '--no-open', '--config', str(path)],
                                          capture_output=True, text=True, timeout=10)
                self.assertEqual(repeated.returncode, 0, repeated.stderr)
                self.assertIn(record['url'], repeated.stdout)
                self.assertEqual(service_status(config)['pid'], record['pid'])
                with model_access(config.state_dir):
                    with self.assertRaisesRegex(ValueError, 'in use'): stop_service(config)
                os.write(master, b'/exit\r')
                self.assertEqual(process.wait(timeout=5), 0)
                self.assertEqual(service_status(config)['pid'], record['pid'])
                self.assertTrue(stop_service(config))
                self.assertIsNone(service_status(config))
                self.assertEqual(list((root / 'state/deepseek').glob('launch-*')), [])
                self.assertFalse(any(method == 'POST' for method, _ in requests))
                if plain:
                    with browser_server_lease(config.state_dir):
                        with self.assertRaisesRegex(ValueError, 'already running'):
                            ensure_service(config)
                    # Concurrent cold starts serialize and return the same native server.
                    with ThreadPoolExecutor(max_workers=2) as workers:
                        owners = list(workers.map(lambda _: ensure_service(config), range(2)))
                    self.assertEqual(owners[0]['pid'], owners[1]['pid'])
                    self.assertTrue(stop_service(config))
                    # An unrelated listener remains untouched when native startup fails.
                    with socket.socket() as occupied:
                        occupied.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                        occupied.bind(('127.0.0.1', port)); occupied.listen()
                        with self.assertRaisesRegex(ValueError, 'exited with code'):
                            ensure_service(config)
                        self.assertEqual(occupied.getsockname()[1], port)
                    self.assertIsNone(service_status(config))
                    self.assertEqual(list((root / 'state/deepseek').glob('launch-*')), [])
            finally:
                if process.poll() is None:
                    process.terminate(); process.wait(timeout=15)
                stop_service(config)
                os.close(master)
