"""Single-row diagnostics and bounded tool activity, independent of a live model."""
import json
import unittest
from unittest.mock import Mock, patch

from local_harness.terminal_activity import tool_summary
from local_harness.terminal_chat import TerminalTurn
from local_harness.terminal_status import elapsed_text, status_fragments, worked_text
from local_harness.terminal_ui import text_width


class StatusLineTests(unittest.TestCase):
    def test_elapsed_time_retains_minutes_hours_and_actual_outcome(self):
        self.assertEqual(elapsed_text(332.9), '5m 32s')
        self.assertEqual(elapsed_text(3602), '1h 0m 2s')
        self.assertEqual(elapsed_text(86399.999), '23h 59m 59s')
        self.assertEqual(elapsed_text(86400), '1d 0h 0m 0s')
        self.assertEqual(worked_text('failed', 183845), 'Failed after 2d 3h 4m 5s')
        self.assertEqual(worked_text('completed', 332.9), 'Worked for 5m 32s')
        self.assertEqual(worked_text('interrupted', 60), 'Interrupted after 1m 0s')
        self.assertEqual(worked_text('unverified', 3), 'Completion unverified after 3s')

    def test_progress_and_elapsed_fit_one_row_at_supported_widths(self):
        progress = dict(step=2, requests=3, tools_completed=4, tools_failed=1, last_activity_at=1000)
        for width in (44, 56, 76, 96, 136):
            with self.subTest(width=width), patch('local_harness.terminal_status.time.time', return_value=5):
                text = ''.join(value for _, value in status_fragments('Waiting for model output', width,
                    elapsed=3, progress=progress, session='session-long-private-identity'))
                self.assertNotIn('\n', text)
                self.assertLessEqual(text_width(text), width)
                self.assertIn('Failed 1', text)
                self.assertIn('Step 2', text)
                self.assertIn('3s', text)
                self.assertNotIn('session-long', text)
        self.assertIn('Requests 3', text)
        self.assertIn('Last activity 4s ago', text)

    def test_idle_session_long_labels_unicode_and_zero_elapsed(self):
        idle = ''.join(value for _, value in status_fragments('Ready', 80, session='session-123456789012'))
        self.assertEqual(idle, 'Ready | Session 123456789012')
        busy = ''.join(value for _, value in status_fragments('Preparing request', 44, elapsed=0))
        self.assertEqual(busy, 'Preparing request 0s')
        value = ''.join(text for _, text in status_fragments('Waiting 界' * 20, 44, elapsed=11))
        self.assertLessEqual(text_width(value), 44)
        self.assertIn('…', value)


class ActivityTests(unittest.TestCase):
    def test_turn_duration_uses_elapsed_clock_and_is_emitted_once(self):
        view = Mock()
        with patch('local_harness.terminal_chat.time.monotonic', side_effect=[100, 432.5]):
            turn = TerminalTurn(view=view)
            turn.finish('completed')
            turn.finish('completed')
        view.turn_finished.assert_called_once_with('completed', 332.5)

    def test_known_actions_show_context_without_raw_arguments(self):
        self.assertEqual(tool_summary('read', {'file_path': '/workspace/app.py'}), 'Reading file: /workspace/app.py')
        self.assertEqual(tool_summary('web_search', {'queries': ['today basketball', 'NBA schedule']}),
                         'Searching the web: today basketball; NBA schedule')
        self.assertEqual(tool_summary('web_fetch', {'url': 'https://user:password@example.test/a?token=SECRET#secret'}),
                         'Reading page: example.test/a')
        self.assertEqual(tool_summary('bash', {'description': 'Run checks', 'command': 'PRIVATE_COMMAND'}),
                         'Running command: Run checks')
        self.assertEqual(tool_summary('custom', {'token': 'SECRET'}), 'Using custom')
        self.assertEqual(tool_summary('browser', {'action': 'open', 'url': 'https://example.test/'}),
                         'Browser: open: example.test/')
        self.assertNotIn('\x1b', tool_summary('read', {'file_path': '\x1b[2J/fixture'}))
        self.assertLess(text_width(tool_summary('web_search', {'queries': ['界' * 500]})), 130)

    def test_result_identity_survives_concurrent_calls_and_retains_details(self):
        view = Mock()
        turn = TerminalTurn(view=view)
        for event in [dict(type='tool_call', callId='read-1', tool='read', input={'file_path': '/a'}),
                      dict(type='tool_call', callId='search-2', tool='web_search', input={'queries': ['basketball']}),
                      dict(type='tool_result', callId='search-2', status='completed'),
                      dict(type='tool_result', callId='read-1', status='error', result='Missing file')]:
            turn.output('stdout', json.dumps(event))
        values = [call.args[0] for call in view.activity.call_args_list if not call.kwargs.get('detail')]
        self.assertEqual(values, ['Reading file: /a', 'Searching the web: basketball',
                                  'web_search: completed', 'read: error'])
        view.say.assert_called_with('Missing file')
        self.assertTrue(any(call.kwargs.get('detail') for call in view.activity.call_args_list))
        self.assertEqual(turn.tool_calls, {})
