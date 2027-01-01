"""Actual native diagnostics with controlled providers and isolated state."""
import http.server
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig, save_settings
from local_harness.deepseek_launch import launch
from local_harness.diagnostics import validate_snapshot
from local_harness.executables import default_deepseek_executable, linux_node
from test_deepseek import fixture_manager, web_fixture_manager
from test_models import instance, model

ROOT = Path(__file__).resolve().parents[1]


def web_worker(config_path, port):
    config = RuntimeConfig.from_env(config_path)
    with patch('local_harness.model_relay.ModelManager', side_effect=web_fixture_manager):
        return launch(config, web=True, port=int(port), no_open=True)


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
class NativeDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / 'evidence.txt').write_text('PRIVATE_DIAGNOSTIC_EVIDENCE')
        self.requests = []
        self.loaded = instance('fixture')
        owner = self
        class Provider(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_args): pass
            def do_GET(self):
                if self.path != '/api/v1/models':
                    self.send_error(404)
                    return
                catalog = [model('fixture', display_name='Fixture Model', loaded_instances=[owner.loaded])]
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'models': catalog}).encode())

            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                owner.requests.append(request)
                index = len(owner.requests)
                replace = 'reference' not in owner.loaded and 'CHECK_MODEL_REPLACEMENT' in json.dumps(request['messages'])
                if replace:
                    # The first request reached the reviewed model. Its tool
                    # continuation would reach a new instance with the same name.
                    owner.loaded = {**owner.loaded, 'reference': 'replacement-reference'}
                tool = index == 1 or replace
                delta = {'role': 'assistant', 'tool_calls': [{'index': 0, 'id': f'controlled-read-{index}',
                    'type': 'function', 'function': {'name': 'read', 'arguments': json.dumps({'file_path': 'evidence.txt'})}}]} if tool else {
                    'role': 'assistant', 'reasoning_content': 'PRIVATE_REASONING', 'content': 'DIAGNOSTIC_DONE'}
                self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.end_headers()
                for data, finish in [(delta, None), ({}, 'tool_calls' if tool else 'stop')]:
                    event = {'id': 'diagnostic-fixture', 'object': 'chat.completion.chunk', 'created': 1,
                        'model': request['model'], 'choices': [{'index': 0, 'delta': data, 'finish_reason': finish}]}
                    if finish:
                        event['usage'] = {'prompt_tokens': 10 + index, 'completion_tokens': 2 + index,
                            'total_tokens': 12 + 2 * index, 'prompt_tokens_details': {'cached_tokens': 2},
                            'completion_tokens_details': {'reasoning_tokens': 1}}
                    self.wfile.write(('data: ' + json.dumps(event) + '\n\n').encode())
                self.wfile.write(b'data: [DONE]\n\n'); self.wfile.flush()
        provider = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Provider)
        threading.Thread(target=provider.serve_forever, daemon=True).start()
        self.addCleanup(provider.server_close); self.addCleanup(provider.shutdown)
        self.config = RuntimeConfig(state_dir=str(self.root / 'state'), model='fixture',
            executable=default_deepseek_executable(), endpoint=f'http://127.0.0.1:{provider.server_port}/v1',
            context_tokens=16384, max_output_tokens=512)
        save_settings(self.config, self.root / 'config.json')

    def assert_private_metadata_removed(self):
        for request in self.requests:
            self.assertNotIn('_qode_model_binding', request)
            self.assertNotIn('_qode_diagnostics', request)
        sessions = Path(self.config.state_dir) / 'deepseek/sessions'
        for log in sessions.rglob('session.v*.jsonl*'):
            self.assertNotIn(b'_qode_model_binding', log.read_bytes())

    def test_native_terminal_rejects_tool_continuation_on_reused_name(self):
        events = []
        def output(channel, line):
            if channel == 'stdout':
                events.append(json.loads(line))
        with patch('local_harness.model_relay.ModelManager', side_effect=web_fixture_manager):
            result = launch(self.config, web=False, prompt='CHECK_MODEL_REPLACEMENT Read evidence.txt.',
                            json_events=True, output=output, workspace=str(self.root))
        self.assertNotEqual(result, 0)
        self.assertEqual(self.loaded['reference'], 'replacement-reference')
        self.assertEqual(len(self.requests), 1)
        progress = [event for event in events if event['type'] == 'qode_progress']
        self.assertEqual(progress[-1]['tools_completed'], 1)
        self.assertEqual(progress[-1]['phase'], 'failed')
        self.assert_private_metadata_removed()

    def test_native_terminal_reports_provider_usage_and_resets_per_resumed_turn(self):
        captured = []
        def output(channel, line):
            if channel == 'stdout': captured.append(json.loads(line))
        with patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(self.config)):
            self.assertEqual(launch(self.config, web=False, prompt='Read evidence.txt, then reply DIAGNOSTIC_DONE.',
                json_events=True, output=output, workspace=str(self.root)), 0)
        snapshots = [validate_snapshot(event['snapshot']) for event in captured if event['type'] == 'qode_diagnostics']
        self.assertTrue(snapshots)
        final = snapshots[-1]
        self.assertEqual(final['coverage']['relay'], 'available')
        self.assertEqual(final['coverage']['correlation'], 'explicit-request-identity')
        self.assertEqual(final['model_requests'], 2)
        self.assertEqual(final['tokens']['input_tokens'], 23)
        self.assertEqual(final['tokens']['output_tokens'], 7)
        self.assertEqual(final['tokens']['cached_input_tokens'], 4)
        self.assertEqual(final['tokens']['reasoning_tokens'], 2)
        self.assertEqual(final['tokens']['reported_requests'], 2)
        self.assertEqual(final['tools']['completed'], 1)
        self.assertIsNotNone(final['first_visible_output_ms'])
        self.assertLessEqual(final['model_busy_ms'], final['duration_ms'])
        session = next(event['sessionId'] for event in captured if event['type'] == 'session')
        self.assertNotIn('PRIVATE', json.dumps(snapshots))
        captured.clear()
        with patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(self.config)):
            self.assertEqual(launch(self.config, web=False, session_id=session, prompt='Continue.',
                json_events=True, output=output, workspace=str(self.root)), 0)
        final = validate_snapshot([event['snapshot'] for event in captured if event['type'] == 'qode_diagnostics'][-1])
        self.assertEqual(final['model_requests'], 1)
        self.assertEqual(final['tokens']['input_tokens'], 13)
        self.assertEqual(final['tools']['completed'], 0)
        self.assertIn('PRIVATE_DIAGNOSTIC_EVIDENCE', json.dumps(self.requests[-1]['messages']))
        self.assert_private_metadata_removed()

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated Chrome')
    def test_native_web_diagnostics_require_auth_and_render_reported_usage(self):
        from local_harness.browser import executable, runtime_directory
        from measure_efficiency import browser_driver
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0)); port = listener.getsockname()[1]
        env = {**os.environ, 'PYTHONPATH': str(ROOT / 'tests') + os.pathsep + str(ROOT)}
        log_path = self.root / 'web.log'
        with log_path.open('w') as log:
            process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--web-worker',
                str(self.root / 'config.json'), str(port)], env=env, cwd=self.root, stdout=log, stderr=log)
            try:
                deadline = time.monotonic() + 30
                url = None
                while time.monotonic() < deadline and process.poll() is None:
                    match = re.search(r'http://127.0.0.1:\d+/\?token=\S+', log_path.read_text())
                    if match: url = match.group(0); break
                    time.sleep(.1)
                self.assertIsNotNone(url, log_path.read_text()[-1500:])
                result = browser_driver([linux_node(), str(ROOT / 'tests/diagnostics_ui.mjs')], {
                    'url': url, 'package': str(runtime_directory() / 'package.json'), 'executable': executable(),
                    'profile': str(self.root / 'profile'), 'workspace': str(self.root)})
                self.assertEqual(result.returncode, 0, result.stderr[-2000:])
                report = json.loads(result.stdout)
                snapshot = validate_snapshot(report['snapshot'])
                self.assertEqual(snapshot['model_requests'], 2)
                self.assertEqual(snapshot['tokens']['input_tokens'], 23)
                self.assertEqual(snapshot['tools']['completed'], 1)
                compact = validate_snapshot(report['compaction'])
                self.assertEqual(compact['compaction']['count'], 1)
                self.assertEqual(compact['compaction']['measurement_basis'], 'native-estimate')
                self.assertTrue(compact['compaction']['durable_progress'])
                self.assertLess(compact['compaction']['after_tokens'], compact['compaction']['before_tokens'])
                self.assertEqual(len(self.requests), 6)
                self.assertEqual(self.loaded['reference'], 'replacement-reference')
                self.assertIn('CHECK_MODEL_REPLACEMENT', json.dumps(self.requests[-1]['messages']))
                self.assert_private_metadata_removed()
            finally:
                if process.poll() is None: process.send_signal(signal.SIGTERM)
                try: process.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    process.kill(); process.wait()
                    self.fail('Controlled diagnostics web fixture did not shut down')


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--web-worker':
        raise SystemExit(web_worker(sys.argv[2], sys.argv[3]))
    unittest.main()
