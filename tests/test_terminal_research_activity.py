"""Terminal research activity from controlled native event sequences."""

from contextlib import redirect_stdout
import io
import json
import tempfile
import unittest
from unittest.mock import Mock

from local_harness.config import RuntimeConfig
from local_harness.terminal_chat import PlainTerminal, TerminalTurn
from local_harness.terminal_dependencies import enable_terminal_dependencies
from local_harness.terminal_status import status_fragments
from local_harness.terminal_task_progress import live_progress_label, progress_snapshot
from local_harness.terminal_ui import text_width


def progress(**changes):
    return dict(dict(type='qode_progress', sessionId='session-checkpoints', phase='reasoning',
                     label='Model is reasoning', step=4, requests=3, tools_completed=2,
                     tools_failed=0, active_tools=0, started_at=1000, last_activity_at=2000), **changes)


def checkpoint(identifier, kind, text):
    return {'id': identifier, 'kind': kind, 'text': text}


def deliver(turn, event):
    turn.output('stdout', json.dumps(event))


class TerminalActivityValidation(unittest.TestCase):
    def test_legacy_snapshots_and_invalid_optional_metadata(self):
        old = progress_snapshot(progress())
        self.assertEqual(live_progress_label(old), 'Model is reasoning')
        parsed = progress_snapshot(progress(phase='waiting', label='Waiting for model output',
            action='Checking\tfiles\nwhile waiting\x07', prefill_percent=41.5, turn_id=True,
            checkpoints=[checkpoint([], 'evidence', 'bad'), checkpoint(1, {}, 'bad'),
                         checkpoint(2, 'unknown', 'bad'), checkpoint(3, 'evidence', '\x1b\u202e\x07'),
                         checkpoint(4, 'evidence', 'Found\nthe passage\u202e.')]))
        self.assertEqual(live_progress_label(parsed), 'Waiting for model output 41.5% · Checking files while waiting')
        self.assertEqual(parsed['checkpoints'], [checkpoint(4, 'evidence', 'Found the passage.')])
        self.assertNotIn('turn_id', parsed)
        for percent in (True, -1, 101, float('nan'), float('inf'), '75'):
            self.assertNotIn('prefill_percent', progress_snapshot(progress(prefill_percent=percent)))
        self.assertNotIn('%', live_progress_label(progress_snapshot(progress(prefill_percent=60))))

    def test_live_status_prioritizes_phase_and_action_over_counters_at_narrow_width(self):
        activity = progress_snapshot(progress(action='Checking the cited passage in the second report'))
        for width in (44, 74, 120):
            shown = ''.join(text for _, text in status_fragments(activity['label'], width,
                elapsed=9, progress=activity))
            self.assertIn('Model is reasoning · Checking the', shown)
            self.assertIn('9s', shown)
            self.assertLessEqual(text_width(shown), width)
            self.assertNotIn('\n', shown)
        self.assertIn('Step 4', shown)
        manual = ''.join(text for _, text in status_fragments('Resuming tool execution', 120, progress=activity))
        self.assertNotIn('Checking the cited', manual)
        prefill = progress_snapshot(progress(phase='waiting', label='Waiting for model output', prefill_percent=41.5))
        shown = ''.join(text for _, text in status_fragments(prefill['label'], 44, elapsed=2, progress=prefill))
        self.assertIn('41.5%', shown)

    def test_checkpoints_are_once_per_native_turn_across_resumed_and_aborted_snapshots(self):
        cursors = {}
        view = Mock()
        approach = checkpoint(1, 'approach', 'Switched to local files.')
        evidence = checkpoint(2, 'evidence', 'Read the matching report page.')
        first = TerminalTurn(view=view, checkpoint_cursors=cursors)
        current = progress(turn_id=24, checkpoints=[approach, evidence])
        deliver(first, current)
        deliver(first, current)
        deliver(first, progress(turn_id=24, phase='interrupted', label='Task interrupted', checkpoints=[evidence]))
        self.assertEqual(first.outcome, 'interrupted')
        resumed = TerminalTurn('session-checkpoints', view, checkpoint_cursors=cursors)
        deliver(resumed, {**current, 'started_at': 1200})
        deliver(resumed, progress(turn_id=25, checkpoints=[checkpoint(1, 'rationale', 'Checking a different figure.')]))
        self.assertEqual([call.args for call in view.checkpoint.call_args_list], [
            ('Research approach', approach['text']), ('Evidence checkpoint', evidence['text']),
            ('Research decision', 'Checking a different figure.'),
        ])

    def test_timestamp_only_checkpoints_reset_for_a_new_turn_and_keep_sessions_separate(self):
        cursors = {}
        view = Mock()
        row = checkpoint(1, 'repeated', 'A local search returned the same results.')
        original = progress(checkpoints=[row])
        first = TerminalTurn(view=view, checkpoint_cursors=cursors)
        deliver(first, original)
        resumed = TerminalTurn('session-checkpoints', view, checkpoint_cursors=cursors)
        deliver(resumed, original)
        deliver(resumed, {**original, 'started_at': 3000})
        other = TerminalTurn(view=view, checkpoint_cursors=cursors)
        deliver(other, {**original, 'sessionId': 'session-other'})
        self.assertEqual(view.checkpoint.call_count, 3)

    def test_plain_progress_and_checkpoint_do_not_interrupt_a_streamed_answer(self):
        turn = TerminalTurn(view=PlainTerminal())
        action = progress(action='Checking sources')
        stream = {'type': 'qode_stream', 'sessionId': 'session-checkpoints', 'attempt': 'one'}
        evidence = checkpoint(1, 'evidence', 'Read the cited page.')
        with redirect_stdout(io.StringIO()) as captured:
            deliver(turn, action)
            deliver(turn, action)
            deliver(turn, {**stream, 'phase': 'start'})
            deliver(turn, {**stream, 'phase': 'delta', 'text': 'Partial response'})
            interrupted = progress(phase='interrupted', label='Task interrupted', checkpoints=[evidence])
            deliver(turn, interrupted)
            deliver(turn, interrupted)
            self.assertNotIn('Evidence checkpoint', captured.getvalue())
            turn.close_stream()
            turn.close_stream()
        text = captured.getvalue()
        self.assertEqual(text.count('Model is reasoning · Checking sources'), 1)
        self.assertEqual(text.count('Evidence checkpoint · Read the cited page.'), 1)
        self.assertIn('Partial response\n[Unfinished response discarded]\n', text)
        self.assertIn('Task interrupted', text)


@unittest.skipUnless(enable_terminal_dependencies(), 'install pinned terminal dependencies with setup.sh')
class TerminalResearchScreen(unittest.TestCase):
    def test_checkpoint_uses_its_own_transcript_label_and_keeps_native_tool_details(self):
        from prompt_toolkit.data_structures import Size
        from prompt_toolkit.input import create_pipe_input
        from prompt_toolkit.output import DummyOutput
        from local_harness.terminal_screen import TerminalScreen

        class NarrowOutput(DummyOutput):
            def get_size(self):
                return Size(rows=28, columns=48)

        with tempfile.TemporaryDirectory() as directory, create_pipe_input() as pipe:
            screen = TerminalScreen(RuntimeConfig(state_dir=directory), input=pipe, output=NarrowOutput())
            self.addCleanup(screen.close)
            turn = TerminalTurn(view=screen)
            screen.status('Starting task')
            event = progress(action='Checking the cited passage', checkpoints=[
                checkpoint(1, 'compaction', 'Compacted the source history.')])
            deliver(turn, event)
            deliver(turn, event)
            deliver(turn, {'type': 'tool_call', 'tool': 'read', 'callId': 'read-1', 'input': {'file_path': '/report'}})
            deliver(turn, {'type': 'tool_result', 'callId': 'read-1', 'status': 'completed'})
            status = ''.join(text for _, text in screen.status_fragments())
            self.assertIn('Model is reasoning · Checking the', status)
            self.assertLessEqual(text_width(status), 44)
            text = screen.transcript.text
            self.assertIn('Context checkpoint\nCompacted the source history.', text)
            self.assertEqual(text.count('Compacted the source history.'), 1)
            self.assertIn('Tool activity\nReading file: /report\nread: completed', text)
            self.assertTrue(any(entry.detail and '"file_path": "/report"' in entry.text for entry in screen.entries))
