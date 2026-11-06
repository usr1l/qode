"""Dedicated browser checks. Real Chrome tests are explicit and use temporary profiles."""
import http.server
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from local_harness import browser
from local_harness.config import RuntimeConfig
from local_harness.executables import linux_node


class BrowserTests(unittest.TestCase):
    def test_status_and_stop_never_spawn(self):
        with tempfile.TemporaryDirectory() as root, patch('local_harness.browser.subprocess.Popen') as spawn:
            self.assertFalse(browser.request(root, 'node', {'action': 'status'})['running'])
            self.assertFalse(browser.request(root, 'node', {'action': 'stop'})['running'])
            spawn.assert_not_called()

    def test_missing_dependency_never_downloads_or_opens_browser(self):
        with tempfile.TemporaryDirectory() as root, patch('local_harness.browser.runtime_directory', return_value=Path(root)/'absent'), patch(
                'local_harness.browser.subprocess.Popen') as spawn:
            with self.assertRaisesRegex(ValueError, 'qode browser install'):
                browser.request(root, 'node', {'action': 'open'})
            spawn.assert_not_called()

    def test_cli_explicit_modes_and_terminal_discovery(self):
        from cli import main
        from local_harness.terminal_commands import parse_command
        self.assertEqual(parse_command('/browser'), ('/browser', ''))
        with patch('local_harness.config.RuntimeConfig.from_env', return_value=RuntimeConfig()), patch('local_harness.browser.command', return_value=0) as command:
            self.assertEqual(main(['browser', 'open', '--headless', 'https://example.com']), 0)
            self.assertEqual(command.call_args.args[1:], ('open', 'https://example.com', True))
            self.assertEqual(main(['browser', 'open', '--headed']), 0)
            self.assertEqual(command.call_args.args[3], False)


class FixtureSite:
    def start_site(self):
        owner = self
        self.paths = []
        self.slow_started = threading.Event()
        class Site(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_GET(self):
                owner.paths.append(self.path)
                if self.path == '/slow':
                    owner.slow_started.set()
                    time.sleep(.5)
                body = b'''<!doctype html><title>Qode Browser Fixture</title>
                <h1>BROWSER_FIXTURE</h1><form action="/submitted">
                <input name="query" aria-label="Fixture input"><button>Submit fixture</button>
                </form><div style="height:1800px">Long page</div>
                <script>document.body.append(localStorage.fixture ? 'BROWSER_RETURN' : 'BROWSER_FIRST');
                localStorage.fixture = 'saved';</script>'''
                try:
                    self.send_response(200); self.send_header('Content-Type', 'text/html'); self.end_headers(); self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass  # Shutdown deliberately cancels an in-flight navigation.
        self.site = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Site)
        threading.Thread(target=self.site.serve_forever, daemon=True).start()
        self.addCleanup(self.site.server_close); self.addCleanup(self.site.shutdown)
        return f'http://127.0.0.1:{self.site.server_port}/'


@unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'set QODE_TEST_BROWSER=1 for isolated real Chrome checks')
class LiveBrowserTests(FixtureSite, unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = self.directory.name
        self.node = linux_node('node')
        self.addCleanup(lambda: browser.request(self.root, self.node, {'action': 'stop'}))
        self.url = self.start_site()

    def call(self, action, **values):
        return browser.request(self.root, self.node, {'action': action, **values})

    def test_headless_interaction_frame_persistence_and_shutdown(self):
        with patch.dict(os.environ, {'DISPLAY': '', 'WAYLAND_DISPLAY': ''}):
            page = self.call('open', url=self.url, headless=True)
        self.assertIn('BROWSER_FIXTURE', page['text'])
        self.assertTrue(self.call('status')['headless'])
        self.assertEqual((Path(self.root)/'browser/control.sock').stat().st_mode & 0o777, 0o600)
        field = next(row['ref'] for row in page['elements'] if row['tag'] == 'input')
        typed = self.call('type', pageId=page['pageId'], ref=field, text='saved-value')
        with self.assertRaisesRegex(ValueError, 'Stale reference'):
            self.call('click', pageId=page['pageId'], ref=field)
        button = next(row['ref'] for row in typed['elements'] if row['tag'] == 'button')
        self.call('click', pageId=page['pageId'], ref=button)
        # A click returns before its form navigation commits. Wait on passive
        # state reads before asking Chrome to capture the replacement document.
        deadline = time.monotonic() + 5
        while '/submitted' not in self.call('snapshot', pageId=page['pageId'])['url']:
            if time.monotonic() >= deadline:
                self.fail('Fixture form navigation did not finish')
            time.sleep(.05)
        frame = self.call('frame', pageId=page['pageId'])
        self.assertTrue(frame['image'].startswith('/9j/'))
        self.assertEqual(frame['width'], 1100)
        # Navigation can finish after click returns. Read the same tab again.
        self.assertIn('/submitted', self.call('snapshot', pageId=page['pageId'])['url'])
        self.assertEqual(self.call('tabs')['tabs'][-1]['id'], page['pageId'])
        self.assertFalse(self.call('stop')['running'])
        self.assertFalse(self.call('status')['running'])
        resumed = self.call('open', url=self.url, headless=True)
        self.assertIn('BROWSER_RETURN', resumed['text'])

    def test_invalid_navigation_and_mode_switch_do_not_replace_running_browser(self):
        page = self.call('open', url=self.url, headless=True)
        for url in ('file:///etc/passwd', 'javascript://alert(1)', 'https://user:secret@example.com'):
            with self.subTest(url=url), self.assertRaises(ValueError): self.call('open', url=url)
        with self.assertRaisesRegex(ValueError, 'Stop the browser'):
            self.call('open', headless=False)
        self.assertTrue(self.call('status')['headless'])
        self.assertEqual(self.call('snapshot', pageId=page['pageId'])['url'], self.url)

    def test_disconnected_queued_navigation_does_not_run_later(self):
        self.call('open', url=self.url, headless=True)
        failures = []
        def slow():
            try: self.call('open', url=self.url+'slow')
            except Exception as error: failures.append(error)
        thread = threading.Thread(target=slow)
        thread.start()
        self.assertTrue(self.slow_started.wait(3))
        connection = browser.UnixConnection(Path(self.root)/'browser/control.sock')
        connection.request('POST', '/', json.dumps({'action':'open', 'url':self.url+'must-not-open'}),
                           {'Content-Type':'application/json'})
        time.sleep(.05)
        connection.close()
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertFalse(failures)
        self.call('tabs')  # Queue barrier is checked with a following ordinary request.
        time.sleep(.1)
        self.assertNotIn('/must-not-open', self.paths)

    def test_stop_rejects_already_queued_navigation(self):
        self.call('open', url=self.url, headless=True)
        failures = []
        def slow():
            try: self.call('open', url=self.url+'slow')
            except Exception as error: failures.append(error)
        thread = threading.Thread(target=slow)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.assertTrue(self.slow_started.wait(3))
        connection = browser.UnixConnection(Path(self.root)/'browser/control.sock')
        self.addCleanup(connection.close)
        connection.request('POST', '/', json.dumps({'action': 'open', 'url': self.url+'must-not-open'}),
                           {'Content-Type': 'application/json'})
        time.sleep(.05)
        self.assertFalse(self.call('stop')['running'])
        response = connection.getresponse()
        self.assertEqual(response.status, 400)
        self.assertIn('stopping', json.loads(response.read())['error'])
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertTrue(failures)
        self.assertNotIn('/must-not-open', self.paths)
        self.assertFalse((Path(self.root)/'browser/control.sock').exists())

    def test_stop_during_failed_launch_releases_worker(self):
        browser.directory(self.root)
        marker = Path(self.root)/'launch-started'
        executable = Path(self.root)/'failed-browser'
        executable.write_text('#!' + sys.executable + '\nfrom pathlib import Path\nimport time\n'
                              + 'Path(' + repr(str(marker)) + ').touch()\ntime.sleep(.4)\nraise SystemExit(1)\n')
        executable.chmod(0o700)
        failures = []
        def start():
            try: self.call('open', url=self.url, headless=True)
            except Exception as error: failures.append(error)
        with patch.dict(os.environ, {'QODE_BROWSER_EXECUTABLE': str(executable)}):
            thread = threading.Thread(target=start)
            thread.start()
            self.addCleanup(thread.join, 5)
            deadline = time.monotonic() + 5
            while not marker.exists() and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue(marker.exists())
            self.assertFalse(self.call('stop')['running'])
            thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertTrue(failures)
        self.assertFalse((Path(self.root)/'browser/control.sock').exists())
        self.assertIn('BROWSER_FIXTURE', self.call('open', url=self.url, headless=True)['text'])


@unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1' and os.environ.get('QODE_TEST_DEEPSEEK') == '1',
                     'set both QODE_TEST_BROWSER=1 and QODE_TEST_DEEPSEEK=1 for native browser tools')
class NativeBrowserTests(FixtureSite, unittest.TestCase):
    def setUp(self):
        from test_terminal_permissions import NativeTerminalPermissionTests
        self.fixture = NativeTerminalPermissionTests('runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.config.state_dir
        self.node = linux_node('node')
        self.addCleanup(lambda: browser.request(self.root, self.node, {'action': 'stop'}))
        self.url = self.start_site()

    def tool(self, **args):
        return ({'role': 'assistant', 'tool_calls': [{'index': 0, 'id': 'browser-fixture', 'type': 'function',
                'function': {'name': 'browser', 'arguments': json.dumps(args)}}]}, 'tool_calls')

    def test_native_tool_opens_and_resumes_same_browser_and_approves_interactions(self):
        f = self.fixture
        f.responses = [({'role': 'assistant', 'tool_calls': [{'index': 0, 'id': 'load-browser', 'type': 'function',
            'function': {'name': 'load_tools', 'arguments': '{"groups":["browsing"]}'}}]}, 'tool_calls'),
            self.tool(action='open', url=self.url, headless=True)]
        session = f.run_turn(tool_loading='lazy')
        self.assertNotIn('browser', [t['function']['name'] for t in f.requests[0]['tools']])
        self.assertIn('web_fetch', [t['function']['name'] for t in f.requests[0]['tools']])
        self.assertIn('browser', [t['function']['name'] for t in f.requests[1]['tools']])
        page = browser.request(self.root, self.node, {'action': 'tabs'})['tabs'][-1]
        state = browser.request(self.root, self.node, {'action': 'snapshot', 'pageId': page['id']})
        ref = next(row['ref'] for row in state['elements'] if row['tag'] == 'input')
        f.responses = [self.tool(action='type', pageId=page['id'], ref=ref, text='approved-value')]
        f.run_turn(tool_loading='lazy', session_id=session, outcome='allowed-once')
        self.assertEqual(len([e for e in f.controls if e['type'] == 'approval']), 1)
        self.assertEqual(browser.request(self.root, self.node, {'action': 'tabs'})['tabs'][-1]['id'], page['id'])
        f.responses = [self.tool(action='key', pageId=page['id'], key='Enter')]
        f.run_turn(tool_loading='lazy', session_id=session, outcome='rejected')
        self.assertEqual(len([e for e in f.controls if e['type'] == 'approval']), 1)
        self.assertEqual(browser.request(self.root, self.node, {'action': 'snapshot', 'pageId': page['id']})['url'], self.url)


if __name__ == '__main__': unittest.main()
