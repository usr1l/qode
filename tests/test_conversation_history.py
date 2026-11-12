"""Saved-chat discovery, safe selection and native read-only history checks."""

import hashlib
import http.server
import io
import json
import os
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.conversation_history import choose_chat, list_chats, read_chat


class View:
    def __init__(self, choice):
        self.choice = choice
        self.options = self.groups = None

    def status(self, value): pass

    def choose_chat(self, title, options, default, groups):
        self.options, self.groups = options, groups
        return self.choice


class ConversationHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.config = RuntimeConfig(state_dir=self.temporary.name)
        self.row = {'id': 'session-saved', 'cwd': self.temporary.name, 'title': 'Saved chat', 'updatedAt': 1}

    def test_empty_history_does_not_start_runtime_or_create_state(self):
        with patch('local_harness.conversation_history.subprocess.run') as run:
            self.assertEqual(list_chats(self.config), ([], False))
        run.assert_not_called()
        self.assertEqual(list(Path(self.temporary.name).iterdir()), [])

    def test_cancel_and_new_do_not_read_a_chat_or_generate(self):
        with patch('local_harness.conversation_history.list_chats', return_value=([self.row], False)), patch(
                'local_harness.conversation_history.read_chat') as read:
            view = View(None)
            self.assertIsNone(choose_chat(self.config, 'session-saved', self.temporary.name, view))
            self.assertIn('(current)', view.options[1][1])
            self.assertEqual(view.groups['session:session-saved'], self.temporary.name)
            new = choose_chat(self.config, None, self.temporary.name, View('new'))
            self.assertIsNone(new['id'])
            read.assert_not_called()

    def test_selected_history_identity_and_preview_are_preserved(self):
        messages = [{'role': 'user', 'text': 'Previous question'}]
        with patch('local_harness.conversation_history.list_chats', return_value=([self.row], False)), patch(
                'local_harness.conversation_history.read_chat', return_value=(messages, True)):
            selected = choose_chat(self.config, None, self.temporary.name, View('session:session-saved'))
        self.assertEqual(selected['id'], self.row['id'])
        self.assertEqual(selected['cwd'], self.row['cwd'])
        self.assertEqual(selected['messages'], messages)
        self.assertTrue(selected['truncated'])

    def test_invalid_list_identity_and_terminal_controls_are_handled(self):
        with patch('local_harness.conversation_history._request', return_value={'chats': [{**self.row, 'id': '../escape'}]}):
            with self.assertRaises(ValueError): list_chats(self.config)
        with patch('local_harness.conversation_history._request', return_value={'chats': [{**self.row, 'title': 'Hello\x1b[2J\nworld'}]}):
            rows, _ = list_chats(self.config)
            self.assertNotIn('\x1b', rows[0]['title'])
            self.assertNotIn('\n', rows[0]['title'])

    def test_changed_identity_and_unavailable_workspace_refuse_selection(self):
        with patch('local_harness.conversation_history._request', return_value={'id': 'different', 'cwd': self.row['cwd'], 'messages': []}):
            with self.assertRaisesRegex(ValueError, 'changed identity'): read_chat(self.config, self.row)
        missing = {**self.row, 'cwd': str(Path(self.temporary.name) / 'missing')}
        with patch('local_harness.conversation_history._request', return_value={**missing, 'messages': []}):
            with self.assertRaisesRegex(ValueError, 'unavailable'): read_chat(self.config, missing)


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'set QODE_TEST_DEEPSEEK=1 for native history checks')
class NativeConversationHistoryTests(unittest.TestCase):
    def test_compressed_native_history_is_read_without_modifying_it(self):
        from local_harness.deepseek_runtime import patch_runtime
        from local_harness.executables import default_deepseek_executable, linux_node
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first, second = root / 'first', root / 'second'
            first.mkdir(); second.mkdir()
            config = RuntimeConfig(state_dir=str(root / 'state'), executable=default_deepseek_executable())
            from local_harness.state import prepare_state_directory
            prepare_state_directory(config.state_dir)
            home = Path(config.state_dir) / 'deepseek'
            fixture = Path(__file__).parent / 'fixtures/history.mjs'
            subprocess.run([linux_node(), str(fixture), str(patch_runtime(config.executable, apply=False)),
                            str(home), str(first), str(second)], check=True, capture_output=True, timeout=10)
            def snapshot():
                return {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
                        for path in root.rglob('*') if path.is_file()}
            before = snapshot()
            rows, more = list_chats(config)
            self.assertFalse(more)
            self.assertEqual({row['id'] for row in rows}, {'session-first', 'session-second'})
            row = next(row for row in rows if row['id'] == 'session-second')
            self.assertEqual(row['title'], 'Compare local models')
            messages, truncated = read_chat(config, row)
            self.assertFalse(truncated)
            self.assertEqual(messages, [{'role': 'user', 'text': 'Remember HISTORY_MARKER'},
                                        {'role': 'assistant', 'text': 'Saved answer'}])
            self.assertEqual(before, snapshot())

            # Continue a selected chat from a different workspace through the real runner.
            from local_harness.terminal_chat import run_terminal
            from test_deepseek import fixture_manager
            requests = []
            class Handler(http.server.BaseHTTPRequestHandler):
                def log_message(self, *args): pass
                def do_POST(self):
                    data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                    requests.append(data)
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/event-stream')
                    self.end_headers()
                    for delta, finish in [({'role': 'assistant', 'content': 'RESUMED'}, None), ({}, 'stop')]:
                        event = {'id': 'test', 'object': 'chat.completion.chunk', 'created': 1,
                                 'model': data['model'], 'choices': [{'index': 0, 'delta': delta, 'finish_reason': finish}]}
                        self.wfile.write(('data: ' + json.dumps(event) + '\n\n').encode())
                    self.wfile.write(b'data: [DONE]\n\n')
                    self.wfile.flush()
            server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            config = replace(config, model='fixture', endpoint=f'http://127.0.0.1:{server.server_port}/v1')
            commands = iter(['/chats', '3', 'Continue this saved chat.', '/exit'])
            original_workspace = Path.cwd()
            with patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(config)), redirect_stdout(io.StringIO()) as output:
                self.assertEqual(run_terminal(config, ask=lambda _: next(commands)), 0)
            self.assertEqual(len(requests), 1, output.getvalue())
            self.assertIn('HISTORY_MARKER', json.dumps(requests[0]['messages']))
            self.assertIn('RESUMED', output.getvalue())
            self.assertEqual(Path.cwd(), original_workspace)
