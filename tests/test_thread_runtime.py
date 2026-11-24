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
from contextlib import redirect_stdout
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
        requests = self.requests
        self.response_text = 'Remember MARKER_NATIVE. Previous work remains available in history.'
        self.finish_reason = 'stop'
        owner = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_args): pass
            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                requests.append(data)
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.end_headers()
                content = owner.response_text
                for delta, finish in [({'role': 'assistant', 'content': content}, None), ({}, owner.finish_reason)]:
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

    def test_native_thinking_wire_values_reset_and_survive_resume(self):
        self.manager.backend.models[0]['loaded_instances'][0]['config']['reasoning_budget_message'] = ''
        self.assertEqual(self.run_turn('Remember MARKER_NATIVE.'), 0)
        self.assertNotIn('reasoning_effort', self.requests[-1])
        session = next(iter(self.session_ids()))
        for choice, budget, wire in [('off', None, 'none'), ('on', 64, 'medium'),
                                     ('auto', None, None), ('off', None, 'none')]:
            record = view_thread(self.config, session)
            settings = {**record['settings'], 'reasoning_effort': choice}
            settings.pop('reasoning_budget_tokens', None)
            if budget is not None:
                settings['reasoning_budget_tokens'] = budget
            save_thread(self.config, session, settings, record['revision'])
            self.assertEqual(self.run_turn('Continue the same conversation.', session), 0)
            self.assertEqual(self.requests[-1].get('reasoning_effort'), wire)
            self.assertEqual(self.requests[-1].get('thinking_budget_tokens'), budget)
            self.assertIn('MARKER_NATIVE', json.dumps(self.requests[-1]['messages']))

        before = len(self.requests)
        self.manager.backend.models[0]['loaded_instances'] = []
        self.manager.backend.models[1]['loaded_instances'] = [instance('replacement-instance')]
        self.manager.backend.models[1]['capabilities'] = {}
        self.assertNotEqual(self.run_turn('This choice is unavailable on the replacement model.', session), 0)
        self.assertEqual(len(self.requests), before)
        record = view_thread(self.config, session)
        self.assertEqual(record['settings']['reasoning_effort'], 'off')
        save_thread(self.config, session, {**record['settings'], 'reasoning_effort': 'auto'}, record['revision'])
        self.assertEqual(self.run_turn('Continue after resetting Thinking.', session), 0)
        self.assertEqual(self.requests[-1]['model'], 'replacement-instance')
        self.assertNotIn('reasoning_effort', self.requests[-1])

    def test_reasoning_profile_seeds_new_chats_but_preserves_native_resume_without_sidecar(self):
        self.assertEqual(self.run_turn('Remember MARKER_NATIVE.'), 0)
        session = next(iter(self.session_ids()))
        sidecar = Path(self.config.state_dir) / 'thread-settings' / (session + '.json')
        sidecar.unlink()
        path = self.directory / 'config.json'
        save_settings(replace(self.config, model_profiles={'fixture': {'reasoning_effort': 'off'}}), path)
        self.config = RuntimeConfig.from_env(path)
        self.assertEqual(self.run_turn('Continue an established native conversation.', session), 0)
        self.assertNotIn('reasoning_effort', self.requests[-1])
        self.assertNotIn('reasoning_effort', view_thread(self.config, session)['settings'])
        self.assertEqual(self.run_turn('Start a new chat with saved model defaults.'), 0)
        self.assertEqual(self.requests[-1].get('reasoning_effort'), 'none')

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
        save_thread(self.config, session, {'context_tokens': 24576, 'max_output_tokens': 4096,
                                          'temperature': .3}, record['revision'])
        self.manager.backend.models[0]['loaded_instances'] = []
        self.manager.backend.models[1]['loaded_instances'] = [instance('replacement-instance')]
        def manual_overlay(*args, **kwargs):
            return launch_patch(*args, **kwargs) + [
                {'id': 'headless-startup', 'disabled': True}, {'id': 'headless-runner', 'disabled': True},
                {'insert': [{'id': 'fixture-manual', 'name': str(ROOT / 'tests/fixtures/thread_manual.mjs'),
                             'config': {'sessionId': session}}]}]
        with patch('local_harness.deepseek_launch.launch_patch', side_effect=manual_overlay):
            self.response_text = 'INCOMPLETE_CHECKPOINT'
            self.finish_reason = 'length'
            self.assertNotEqual(self.run_turn('Fixture executes the native command.', session), 0)
            self.assertEqual(self.requests[-1]['max_tokens'], 4096)
            self.response_text = 'Completed checkpoint with MARKER_NATIVE.'
            self.finish_reason = 'stop'
            self.assertEqual(self.run_turn('Not submitted; fixture executes the native command.', session), 0)
        self.assertEqual(self.requests[-1]['model'], 'replacement-instance')
        self.assertEqual(self.requests[-1]['max_tokens'], 4096)
        retry_messages = json.dumps(self.requests[-1]['messages'])
        self.assertIn('Remember MARKER_NATIVE. details details', retry_messages)
        self.assertNotIn('INCOMPLETE_CHECKPOINT', retry_messages)
        self.assertEqual(self.run_turn('What marker remains?', session), 0)
        self.assertIn('<compacted-summary>', json.dumps(self.requests[-1]['messages']))


if __name__ == '__main__':
    unittest.main()
