"""Native context admission over a controlled provider, plus dependency-free policy checks."""
import http.server
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext, redirect_stdout
from dataclasses import replace
from unittest.mock import patch

from local_harness.config import RuntimeConfig, save_settings
from local_harness.deepseek_launch import launch, launch_patch
from local_harness.executables import default_deepseek_executable
from local_harness.thread_settings import save_thread, view_thread
from test_deepseek import fixture_manager
from test_models import instance

ROOT = Path(__file__).resolve().parents[1]


class ThreadRuntimePolicyTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node is unavailable')
    def test_runtime_policy(self):
        subprocess.run(['node', str(ROOT / 'tests/test_thread_runtime.mjs')], check=True,
                       capture_output=True, text=True, timeout=15)


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'set QODE_TEST_DEEPSEEK=1 for installed-runtime checks')
class NativeThreadSettingsTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.responses = []
        owner = self
        requests = self.requests
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_args): pass
            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                requests.append(data)
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.end_headers()
                content = 'Remember MARKER_NATIVE. Previous work remains available in history.'
                chunks = owner.responses.pop(0) if owner.responses else [
                    ({'role': 'assistant', 'content': content}, None), ({}, 'stop')]
                for delta, finish in chunks:
                    event = {'id': 'thread-test', 'object': 'chat.completion.chunk', 'created': 1,
                             'model': data['model'], 'choices': [{'index': 0, 'delta': delta, 'finish_reason': finish}]}
                    self.wfile.write(('data: ' + json.dumps(event) + '\n\n').encode())
                self.wfile.write(b'data: [DONE]\n\n')
                self.wfile.flush()
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        config = RuntimeConfig(state_dir=str(self.directory / 'state'), executable=default_deepseek_executable(),
                               model='fixture', endpoint=f'http://127.0.0.1:{self.server.server_port}/v1',
                               context_tokens=32768, max_output_tokens=512, temperature=.2)
        save_settings(config, self.directory / 'config.json')
        self.config = RuntimeConfig.from_env(self.directory / 'config.json')
        self.manager = fixture_manager(self.config)

    def run_turn(self, prompt, session=None, settings=None):
        with patch('local_harness.model_relay.ModelManager', return_value=self.manager), redirect_stdout(io.StringIO()):
            return launch(self.config, web=False, prompt=prompt, session_id=session, thread_settings=settings)

    def session_ids(self):
        return {path.parent.name for path in (Path(self.config.state_dir) / 'deepseek/sessions').rglob('session.v*.jsonl*')}

    def test_thinking_wire_values_reset_resume_and_model_change(self):
        self.assertEqual(self.run_turn('Remember MARKER_NATIVE.'), 0)
        self.assertNotIn('reasoning_effort', self.requests[-1])
        session = next(iter(self.session_ids()))
        for effort, expected in [('none', 'none'), ('medium', 'medium'), ('default', None), ('none', 'none')]:
            record = view_thread(self.config, session)
            save_thread(self.config, session, {**record['settings'], 'reasoning_effort': effort}, record['revision'])
            self.assertEqual(self.run_turn('Continue the same conversation.', session), 0)
            self.assertEqual(self.requests[-1].get('reasoning_effort'), expected)
            self.assertIn('MARKER_NATIVE', json.dumps(self.requests[-1]['messages']))
        before = len(self.requests)
        self.manager.backend.models[0]['loaded_instances'] = []
        self.manager.backend.models[1]['loaded_instances'] = [instance('replacement-instance')]
        self.manager.backend.models[1]['capabilities'] = {}
        self.assertNotEqual(self.run_turn('Do not dispatch an unsupported thinking choice.', session), 0)
        self.assertEqual(len(self.requests), before)
        record = view_thread(self.config, session)
        self.assertEqual(record['settings']['reasoning_effort'], 'none')
        save_thread(self.config, session, {**record['settings'], 'reasoning_effort': 'default'}, record['revision'])
        self.assertEqual(self.run_turn('Continue after resetting Thinking.', session), 0)
        self.assertNotIn('reasoning_effort', self.requests[-1])
        self.assertEqual(self.requests[-1]['model'], 'replacement-instance')
        self.manager.backend.models[1]['capabilities'] = {'reasoning': {'allowed_options': ['low', 'high', 'xhigh']}}
        record = view_thread(self.config, session)
        save_thread(self.config, session, {**record['settings'], 'reasoning_effort': 'high'}, record['revision'])
        self.assertEqual(self.run_turn('Use the newly advertised level.', session), 0)
        self.assertEqual(self.requests[-1]['reasoning_effort'], 'high')

    def test_default_payload_matches_prior_metadata_after_reasoning_tools_and_followup(self):
        """Compare the complete payload against the pre-feature provider metadata."""
        histories = []
        fixture = self.directory / 'evidence.txt'
        fixture.write_text('EVIDENCE_MARKER\n')
        for enabled in (False, True):
            self.config = replace(self.config, state_dir=str(self.directory / ('candidate' if enabled else 'baseline')))
            self.requests.clear()
            self.responses = [
                [({'role': 'assistant', 'reasoning_content': 'Consider the file evidence.'}, None),
                 ({'tool_calls': [{'index': 0, 'id': 'read_evidence', 'type': 'function',
                    'function': {'name': 'read', 'arguments': json.dumps({'file_path': str(fixture)})}}]}, 'tool_calls')],
                [({'role': 'assistant', 'reasoning_content': 'The evidence supports this answer.'}, None),
                 ({'content': 'EVIDENCE_MARKER found.'}, 'stop')],
                [({'role': 'assistant', 'reasoning_content': 'Use the retained evidence.'}, None),
                 ({'content': 'EVIDENCE_MARKER retained.'}, 'stop')],
            ]
            with (nullcontext() if enabled else patch('local_harness.shared_model.provider_reasoning', return_value={})), \
                    (nullcontext() if enabled else patch('local_harness.model_catalog.provider_reasoning', return_value={})):
                self.assertEqual(self.run_turn('Read the evidence file.'), 0)
                session = next(iter(self.session_ids()))
                self.assertEqual(self.run_turn('What evidence remains?', session), 0)
            self.assertEqual(len(self.requests), 3)
            histories.append(json.loads(json.dumps(self.requests)))
        self.assertIn('EVIDENCE_MARKER', json.dumps(histories[0][-1]['messages']))
        self.assertEqual(histories[1], histories[0])

    def test_three_threads_retain_controls_after_resuming(self):
        import sys
        settings_rows = [{'context_tokens': context, 'max_output_tokens': 256 + index * 128,
                          'temperature': .1 + index * .1}
                         for index, context in enumerate([16384, 24576, 32768])]
        # Each process owns its native signal handler while all three share the
        # same private settings store and controlled inference provider.
        program = '''
import json, sys
from unittest.mock import patch
sys.path.insert(0, 'tests')
from test_deepseek import fixture_manager
from local_harness.config import RuntimeConfig
from local_harness.deepseek_launch import launch
c = RuntimeConfig.from_env(sys.argv[1])
with patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(c)):
    code = launch(c, web=False, prompt='Remember MARKER_NATIVE.', thread_settings=json.loads(sys.argv[2]))
sys.exit(code)
'''
        def initial(settings):
            return subprocess.run([sys.executable, '-c', program, str(self.directory / 'config.json'), json.dumps(settings)],
                                  cwd=ROOT, capture_output=True, text=True, timeout=60)
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(initial, settings_rows))
        for result in results:
            self.assertEqual(result.returncode, 0, result.stderr)
        sessions = [(session, view_thread(self.config, session)['settings']) for session in self.session_ids()]
        self.assertEqual(len(sessions), 3)
        self.assertEqual({row['context_tokens'] for _, row in sessions}, {16384, 24576, 32768})
        for session, settings in sessions:
            self.assertEqual(self.run_turn('Continue with this chat settings.', session), 0)
            self.assertEqual(self.requests[-1]['max_tokens'], settings['max_output_tokens'])
            self.assertAlmostEqual(self.requests[-1]['temperature'], settings['temperature'])
            self.assertEqual(view_thread(self.config, session)['settings'], settings)
        self.assertEqual(len(self.requests), 6)

    def test_oversized_new_prompt_is_visible_and_never_dispatched(self):
        settings = {'context_tokens': 8192, 'max_output_tokens': 512, 'temperature': .2}
        self.assertNotEqual(self.run_turn('OVERSIZED ' * 8000, settings=settings), 0)
        self.assertEqual(self.requests, [])
        session = next(iter(self.session_ids()))
        self.assertEqual(view_thread(self.config, session)['settings'], settings)

    def test_native_compaction_rebuilds_request_after_reducing_context(self):
        self.assertEqual(self.run_turn('Remember MARKER_NATIVE. ' + 'details ' * 3000), 0)
        session = next(iter(self.session_ids()))
        # Enough complete turns to overflow the reduced budget with the small
        # core catalog, while keeping the newest turn itself compactable.
        for _ in range(2):
            self.assertEqual(self.run_turn('More context. ' + 'details ' * 3000, session), 0)
        previous_size = len(json.dumps(self.requests[-1]['messages']))
        record = view_thread(self.config, session)
        save_thread(self.config, session, {'context_tokens': 16384, 'max_output_tokens': 512,
                                          'temperature': .3}, record['revision'])
        self.assertEqual(self.run_turn('What marker did I ask you to remember?', session), 0)
        self.assertGreaterEqual(len(self.requests), 5)
        self.assertEqual(self.requests[-1]['temperature'], .3)
        self.assertLess(len(json.dumps(self.requests[-1]['messages'])), previous_size)
        self.assertIn('<compacted-summary>', json.dumps(self.requests[-1]['messages']))

    def test_native_manual_compaction_uses_chat_cap_and_current_model(self):
        self.assertEqual(self.run_turn('Remember MARKER_NATIVE. ' + 'details ' * 4500), 0)
        session = next(iter(self.session_ids()))
        record = view_thread(self.config, session)
        save_thread(self.config, session, {'context_tokens': 16384, 'max_output_tokens': 384,
                                          'temperature': .3}, record['revision'])
        self.manager.backend.models[0]['loaded_instances'] = []
        self.manager.backend.models[1]['loaded_instances'] = [instance('replacement-instance')]
        def manual_overlay(*args, **kwargs):
            return launch_patch(*args, **kwargs) + [
                {'id': 'headless-startup', 'disabled': True}, {'id': 'headless-runner', 'disabled': True},
                {'insert': [{'id': 'fixture-manual', 'name': str(ROOT / 'tests/fixtures/thread_manual.mjs'),
                             'config': {'sessionId': session}}]}]
        with patch('local_harness.deepseek_launch.launch_patch', side_effect=manual_overlay):
            self.assertEqual(self.run_turn('Not submitted; fixture executes the native command.', session), 0)
        self.assertEqual(self.requests[-1]['model'], 'replacement-instance')
        self.assertLessEqual(self.requests[-1]['max_tokens'], 384)
        self.assertEqual(self.run_turn('What marker remains?', session), 0)
        self.assertIn('<compacted-summary>', json.dumps(self.requests[-1]['messages']))


if __name__ == '__main__':
    unittest.main()
