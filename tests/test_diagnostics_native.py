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
from test_deepseek import fixture_manager

ROOT = Path(__file__).resolve().parents[1]


def web_worker(config_path, port):
    config = RuntimeConfig.from_env(config_path)
    manager = fixture_manager(config)
    manager.backend.models[0]['key'] = 'qwen3.8-9b-distill'
    with patch('local_harness.model_relay.ModelManager', return_value=manager):
        return launch(config, web=True, port=int(port), no_open=True)


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
class NativeDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / 'evidence.txt').write_text('PRIVATE_DIAGNOSTIC_EVIDENCE. Beryl remittance reference ORCHID-73.')
        self.requests = []
        self.read_arguments = {1: {'file_path': 'evidence.txt'}}
        owner = self
        class Provider(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_args): pass
            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                owner.requests.append(request)
                index = len(owner.requests)
                tool = owner.read_arguments.get(index)
                delta = {'role': 'assistant', 'tool_calls': [{'index': 0, 'id': f'controlled-read-{index}',
                    'type': 'function', 'function': {'name': 'read', 'arguments': json.dumps(tool)}}]} if tool else {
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
        self.assertTrue(all('_qode_diagnostics' not in request for request in self.requests))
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

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated Chrome')
    def test_native_web_diagnostics_require_auth_and_render_reported_usage(self):
        from local_harness.browser import executable, runtime_directory
        from measure_efficiency import browser_driver
        # The second user turn reads overlapping windows. A subsequent ordinary
        # Standard request must preserve the latest witness before /compact.
        (self.root / 'inventory.txt').write_text(''.join(f'Inventory {n}: signed transfer confirmed.\n' for n in range(50)))
        self.read_arguments.update({3: {'file_path': 'inventory.txt', 'offset': 3, 'limit': 24},
                                    4: {'file_path': 'inventory.txt', 'offset': 1, 'limit': 45}})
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
                self.assertEqual(len(self.requests), 8)
                current = [m['content'] for m in self.requests[4]['messages'] if m['role'] == 'tool']
                aged = [m['content'] for m in self.requests[5]['messages'] if m['role'] == 'tool']
                self.assertIn('Inventory 9:', current[-2])
                self.assertIn('Inventory 9:', current[-1])
                self.assertIn('All rows recur unchanged in msg:', aged[-2])
                self.assertEqual(aged[-1], current[-1])
                self.assertFalse(any('<compacted-summary>' in str(m['content']) for m in self.requests[5]['messages']))
                self.assertIn('Write a short checkpoint', self.requests[-2]['messages'][-1]['content'])
                resumed = self.requests[-1]
                self.assertIn('checkpoint_read', [tool['function']['name'] for tool in resumed['tools']])
                self.assertTrue(any('Recorded task boundaries' in str(m.get('content'))
                                    and 'scanner lost serial numbers' in str(m.get('content')) for m in resumed['messages']))
                journal = Path(self.config.state_dir) / 'deepseek/sessions'
                saved, = journal.rglob('session.v*.jsonl*')
                boundary_reader = ROOT / 'tests/fixtures/checkpoint_boundaries.mjs'
                runtime = Path(self.config.executable).absolute().parents[1]
                marks = json.loads(subprocess.check_output([linux_node(), str(boundary_reader),
                    str(runtime), str(journal), saved.parent.name]))
                self.assertTrue(any('scanner lost serial numbers' in mark['quote'] for record in marks for mark in record['marks']))
                self.assertTrue(any(all(word in str(m.get('content')) for word in ('ORCHID-73', 'msg:', 'file_path', 'evidence.txt'))
                                    for m in resumed['messages']))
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
