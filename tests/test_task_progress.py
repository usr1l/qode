"""Live display lifecycle, native event metadata and delayed provider checks."""
from contextlib import redirect_stdout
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
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.deepseek_launch import launch, launch_patch
from local_harness.executables import default_deepseek_executable
from local_harness.terminal_chat import PlainTerminal, TerminalTurn
from local_harness.terminal_task_progress import progress_detail, progress_snapshot
from test_deepseek import fixture_manager

ROOT = Path(__file__).resolve().parents[1]


class TaskProgressTests(unittest.TestCase):
    def setUp(self):
        self.buffer = io.StringIO()
        self.view = PlainTerminal()
        self.turn = TerminalTurn('session-live', self.view)

    def event(self, **event):
        self.turn.output('stdout', json.dumps({'sessionId': 'session-live', **event}))

    def stream(self, phase, **data):
        self.event(type='qode_stream', phase=phase, attempt='attempt-live', **data)

    def test_text_is_visible_before_commit_without_duplicate_final(self):
        with redirect_stdout(self.buffer):
            self.stream('start')
            self.stream('delta', text='First 🙂\n    code')
            self.assertIn('First 🙂\n    code', self.buffer.getvalue())
            self.assertFalse(self.turn.final)
            self.event(type='text', text='First 🙂\n    code')
            self.stream('end', committed=True, interrupted=False)
            self.event(type='final', text='First 🙂\n    code')
        self.assertEqual(self.buffer.getvalue().count('First 🙂'), 1)
        self.assertEqual(self.buffer.getvalue().count('Assistant'), 1)

    def test_abandoned_stream_and_late_delta_cannot_replace_next_attempt(self):
        with redirect_stdout(self.buffer):
            self.stream('start')
            self.stream('delta', text='Unfinished prefix')
            self.stream('end', committed=False, interrupted=False)
            self.event(type='qode_stream', phase='start', attempt='replacement')
            self.stream('delta', text='LATE_IGNORED')
            self.event(type='qode_stream', phase='delta', attempt='replacement', text='New reply')
            self.event(type='text', text='New reply')
            self.event(type='qode_stream', phase='end', attempt='replacement', committed=True, interrupted=True)
            self.event(type='final', text='New reply')
        self.assertIn('Unfinished response discarded', self.buffer.getvalue())
        self.assertIn('Response interrupted', self.buffer.getvalue())
        self.assertNotIn('LATE_IGNORED', self.buffer.getvalue())
        self.assertEqual(self.buffer.getvalue().count('New reply'), 1)

    def test_process_exit_discards_unsettled_stream_and_controls_are_sanitized(self):
        with redirect_stdout(self.buffer):
            self.stream('start')
            self.stream('delta', text='safe\x1b[2J\x00\x07\rtext')
            self.turn.close_stream()
            self.turn.close_stream()
        self.assertNotIn('\x1b', self.buffer.getvalue())
        self.assertNotIn('\x07', self.buffer.getvalue())
        self.assertEqual(self.buffer.getvalue().count('Unfinished response discarded'), 1)
        with self.assertRaisesRegex(ValueError, 'different session'):
            self.event(type='qode_stream', phase='start', attempt='other', sessionId='foreign-session')

    def test_plain_progress_does_not_split_a_streamed_line(self):
        with redirect_stdout(self.buffer):
            self.view.start_stream()
            self.view.stream_text('prefix ')
            self.view.progress({'label': 'Preparing tool call'})
            self.view.stream_text('suffix')
            self.view.finish_stream('prefix suffix')
        self.assertIn('prefix suffix\nPreparing tool call', self.buffer.getvalue())

    def test_validation_and_elapsed_activity(self):
        data = dict(phase='waiting', label='Waiting\x1b', step=2, requests=3, tools_completed=4,
                    tools_failed=1, active_tools=0, started_at=1000, last_activity_at=2000)
        clean = progress_snapshot(data)
        self.assertEqual(clean['label'], 'Waiting')
        with patch('local_harness.terminal_task_progress.time.time', return_value=9):
            self.assertEqual(progress_detail(clean), 'Step 2 | Model requests 3 | Tools completed 4 | Failed 1 | Last activity 7s ago')
        for key, value in [('phase', 'guessed'), ('step', True), ('requests', -1), ('active_tools', 2 ** 54)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                progress_snapshot({**data, key: value})

    def test_research_checkpoints_are_sanitized_and_print_once(self):
        data = dict(type='qode_progress', phase='tools', label='Using web_fetch', step=2,
                    requests=2, tools_completed=1, tools_failed=0, active_tools=1,
                    started_at=1000, last_activity_at=2000)
        first = {'id': 1, 'text': 'Searching for sources'}
        second = {'id': 2, 'text': 'Checking example.test\x1b[2J'}
        with redirect_stdout(self.buffer):
            self.event(**data, research_checkpoints=[first])
            self.event(**data, research_checkpoints=[first, second])
            self.event(**data, research_checkpoints=[first, second])
        self.assertEqual(self.buffer.getvalue().count('Research: Searching for sources'), 1)
        self.assertEqual(self.buffer.getvalue().count('Research: Checking example.test'), 1)
        self.assertNotIn('\x1b', self.buffer.getvalue())
        with self.assertRaisesRegex(ValueError, 'Invalid research checkpoint'):
            progress_snapshot({**data, 'research_checkpoints': [second, first]})

    def test_research_plan_displays_confirmed_revisions_and_changed_items(self):
        data = dict(type='qode_progress', phase='tools', label='Working', step=2, requests=2,
                    tools_completed=1, tools_failed=0, active_tools=0, started_at=1000, last_activity_at=2000)
        date = {'id': 'date', 'question': 'Verify the\nofficial date\x1b', 'status': 'in_progress',
                'evidence': 'Private evidence details'}
        source = {'id': 'source', 'question': 'Find a second source', 'status': 'pending'}
        initial = {'revision': 16, 'items': [date, source]}
        revised = {'revision': 21, 'items': [{**date, 'status': 'supported'}, source]}
        with redirect_stdout(self.buffer):
            self.event(type='tool_call', tool='update_research_plan', callId='unconfirmed',
                       input={'items': [{'question': 'Unconfirmed draft'}]})
            self.event(**data, research_plan=initial)
            self.event(**data, research_plan=initial)
            self.event(**data, research_plan=revised)
            self.event(**data, research_plan=initial)
        shown = self.buffer.getvalue()
        self.assertEqual(shown.count('Research plan (0/2 supported)'), 1)
        self.assertEqual(shown.count('Research plan (1/2 supported)'), 1)
        self.assertEqual(shown.count('Find a second source'), 1)
        self.assertIn('In progress. Verify the official date', shown)
        self.assertIn('Supported. Verify the official date', shown)
        for excluded in ('Unconfirmed draft', 'Private evidence details', '\x1b'):
            self.assertNotIn(excluded, shown)
        with self.assertRaisesRegex(ValueError, 'Invalid research plan item'):
            progress_snapshot({**data, 'research_plan': {'revision': 22, 'items': [date, date]}})

    @unittest.skipUnless(shutil.which('node'), 'Node unavailable')
    def test_native_observer_contracts(self):
        subprocess.run(['node', str(ROOT / 'tests/test_task_progress.mjs')], check=True, capture_output=True, timeout=15)


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'set QODE_TEST_DEEPSEEK=1 for native checks')
class NativeTaskProgressTests(unittest.TestCase):
    def test_delayed_native_stream_and_tool_progress_preserve_committed_history(self):
        received, finished = threading.Event(), threading.Event()
        requests, visible_before_finish, events = [], [], []
        with tempfile.TemporaryDirectory() as directory:
            source = 'https://example.test/schedule'
            def fixture_overlay(*args, **kwargs):
                return launch_patch(*args, **kwargs) + [
                    {'id': 'web', 'config': {'fetchProvider': 'qode-fixture-http'}},
                    {'insert': [{'id': 'fixture-web-search',
                                 'name': str(ROOT/'tests/fixtures/search_provider.mjs')}]}]
            class Handler(http.server.BaseHTTPRequestHandler):
                def log_message(self, *_args): pass
                def do_POST(self):
                    request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                    requests.append(request)
                    self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.end_headers()
                    def chunk(delta, finish=None):
                        body = {'id': 'progress', 'object': 'chat.completion.chunk', 'created': 1,
                                'model': request['model'], 'choices': [{'index': 0, 'delta': delta, 'finish_reason': finish}]}
                        self.wfile.write(('data: ' + json.dumps(body) + '\n\n').encode()); self.wfile.flush()
                    if len(requests) == 1:
                        chunk({'role': 'assistant', 'tool_calls': [{'index': 0, 'id': 'fetch-fixture', 'type': 'function',
                              'function': {'name': 'web_fetch', 'arguments': json.dumps({'url': source})}}]})
                        chunk({}, 'tool_calls')
                    else:
                        chunk({'role': 'assistant', 'reasoning_content': 'PRIVATE_REASONING_MARKER'})
                        chunk({'content': 'LIVE_PREFIX 🙂'})
                        received.wait(5)
                        visible_before_finish.append(received.is_set())
                        chunk({'content': '\n    LIVE_SUFFIX'})
                        chunk({}, 'stop')
                        finished.set()
                    self.wfile.write(b'data: [DONE]\n\n'); self.wfile.flush()
            server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
            config = RuntimeConfig(state_dir=str(Path(directory) / 'state'), model='fixture',
                                   executable=default_deepseek_executable(), endpoint=f'http://127.0.0.1:{server.server_port}/v1')
            view = PlainTerminal(); turn = TerminalTurn(None, view)
            buffer = io.StringIO()
            def output(channel, line):
                turn.output(channel, line)
                if channel == 'stdout':
                    event = json.loads(line); events.append(event)
                    if event['type'] == 'qode_stream' and event.get('text') == 'LIVE_PREFIX 🙂':
                        if 'LIVE_PREFIX 🙂' in buffer.getvalue() and not finished.is_set(): received.set()
            with patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(config)), \
                    patch('local_harness.deepseek_launch.launch_patch', side_effect=fixture_overlay), redirect_stdout(buffer):
                self.assertEqual(launch(config, web=False, prompt=f'Fetch {source}, then respond.', json_events=True,
                                        output=output, workspace=directory), 0)
            self.assertEqual(visible_before_finish, [True], buffer.getvalue())
            self.assertTrue(turn.final)
            self.assertEqual(buffer.getvalue().count('LIVE_PREFIX 🙂'), 1)
            self.assertNotIn('PRIVATE_REASONING_MARKER', buffer.getvalue())
            self.assertIn('Research: Checking example.test', buffer.getvalue())
            self.assertIn('Research: Fetched example.test', buffer.getvalue())
            self.assertLess(buffer.getvalue().index('Research: Writing an update after checking sources'),
                            buffer.getvalue().index('LIVE_PREFIX 🙂'))
            progress = [event for event in events if event['type'] == 'qode_progress']
            self.assertTrue(any(event['phase'] == 'tools' and event['active_tools'] == 1 for event in progress), progress)
            self.assertEqual(progress[-1]['phase'], 'completed')
            self.assertEqual(progress[-1]['requests'], 2)
            self.assertEqual(progress[-1]['tools_completed'], 1)
            # Follow-up uses native history; the presentation stream adds no messages.
            received.clear(); finished.clear()
            with patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(config)), redirect_stdout(io.StringIO()):
                self.assertEqual(launch(config, web=False, session_id=turn.session_id, prompt='Continue.', json_events=True,
                                        output=lambda _channel, _line: received.set(), workspace=directory), 0)
            prior = [m for m in requests[-1]['messages'] if m['role'] == 'assistant' and m.get('content')]
            self.assertEqual(sum('LIVE_PREFIX 🙂' in m['content'] for m in prior), 1)
