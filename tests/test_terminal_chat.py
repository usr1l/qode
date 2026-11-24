"""Terminal interaction and owned event transport without a model or user state."""

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import pty
import select
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.deepseek_launch import run_child
from local_harness.terminal_chat import run_terminal, TerminalTurn

ROOT = Path(__file__).resolve().parents[1]


class TerminalChatTests(unittest.TestCase):
    def run_chat(self, entries, launch, *, user_skill_lookup=None):
        entries = iter(entries)
        def ask(_):
            entry = next(entries)
            if isinstance(entry, BaseException):
                raise entry
            return entry
        with tempfile.TemporaryDirectory() as d, redirect_stdout(io.StringIO()) as output, patch(
                'local_harness.terminal_chat.launch', side_effect=launch) as mocked, patch(
                'local_harness.skill_preflight.user_invocable_filesystem_skill', side_effect=user_skill_lookup,
                return_value=False), patch.dict(
                os.environ, {'LOCAL_HARNESS_CONFIG': str(Path(d) / 'config.json')}):
            result = run_terminal(RuntimeConfig(state_dir=d), ask=ask)
        return result, output.getvalue(), mocked

    @staticmethod
    def successful_turn(config, **kwargs):
        session = kwargs['session_id'] or 'session-fixture'
        kwargs['output']('stdout', json.dumps({'type': 'session', 'sessionId': session}))
        kwargs['output']('stdout', json.dumps({'type': 'text', 'text': 'ANSWER'}))
        kwargs['output']('stdout', json.dumps({'type': 'final', 'text': 'ANSWER'}))
        return 0

    def test_user_invocable_skill_goes_to_the_native_turn_as_typed(self):
        prompts = ['/research Compare these sources.', '/unknown skip this', '/help bad', '/exit']
        checked = []
        def lookup(config, name, *, workspace):
            checked.append(name)
            return name == 'research'
        result, output, launch = self.run_chat(prompts, self.successful_turn, user_skill_lookup=lookup)
        self.assertEqual(result, 0)
        self.assertEqual(checked, ['research', 'unknown'])
        self.assertEqual([call.kwargs['prompt'] for call in launch.call_args_list], [prompts[0]])
        self.assertIn('Unknown command.', output)
        self.assertIn('Usage: /help', output)

    def test_followups_new_and_resume_use_native_identity(self):
        result, output, launch = self.run_chat(
            ['/help', 'first', 'second', '/new', 'third', '/resume session-old', 'fourth', '/exit'],
            self.successful_turn)
        self.assertEqual(result, 0)
        self.assertEqual([call.kwargs['session_id'] for call in launch.call_args_list],
                         [None, 'session-fixture', None, 'session-old'])
        self.assertTrue(all(not call.kwargs['web'] and call.kwargs['json_events'] for call in launch.call_args_list))
        self.assertEqual(output.count('ANSWER'), 4)
        self.assertIn('History is preserved', output)

    def test_interrupted_and_failed_tasks_keep_prompt_and_session(self):
        calls = []
        def task(config, **kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                kwargs['output']('stdout', '{"type":"session","sessionId":"session-partial"}')
                return 130
            if len(calls) == 2:
                raise OSError('provider unavailable')
            return self.successful_turn(config, **kwargs)
        result, output, _ = self.run_chat(['first', 'second', 'third', EOFError()], task)
        self.assertEqual(result, 0)
        self.assertEqual(calls[2]['session_id'], 'session-partial')
        self.assertIn('Task interrupted', output)
        self.assertIn('provider unavailable', output)
        self.assertIn('ANSWER', output)
        self.assertIn('Interrupted after ', output)
        self.assertIn('Failed after ', output)
        self.assertIn('Worked for ', output)

    def test_native_blocked_outcome_has_a_duration_without_claiming_completion(self):
        def task(config, **kwargs):
            kwargs['output']('stdout', json.dumps(dict(type='qode_progress', sessionId='session-fixture',
                phase='blocked', label='Task blocked', step=1, requests=1, tools_completed=0,
                tools_failed=0, active_tools=0, started_at=1000, last_activity_at=2000)))
            return self.successful_turn(config, **kwargs)
        result, output, _ = self.run_chat(['a task', '/exit'], task)
        self.assertEqual(result, 0)
        self.assertIn('Blocked after ', output)
        self.assertNotIn('Worked for ', output)

    def test_signal_exit_keeps_interrupted_timing_and_propagates_exit(self):
        def task(_config, **_kwargs):
            raise SystemExit(143)
        with patch('local_harness.terminal_chat.PlainTerminal.turn_finished') as finished:
            with self.assertRaises(SystemExit) as exit:
                self.run_chat(['a task'], task)
            self.assertEqual(exit.exception.code, 143)
            self.assertEqual(finished.call_args.args[0], 'interrupted')
            self.assertGreaterEqual(finished.call_args.args[1], 0)

    def test_invalid_commands_and_idle_interrupt_do_not_generate(self):
        result, output, launch = self.run_chat(
            [KeyboardInterrupt(), '', '/resume ../bad', '/unknown', '/session', '/exit'], self.successful_turn)
        self.assertEqual(result, 0)
        launch.assert_not_called()
        self.assertIn('Input cleared', output)
        self.assertIn('Invalid DeepSeek session ID', output)

    def test_unsettled_live_response_closes_before_reporting_interruption(self):
        def task(config, **kwargs):
            for event in [dict(type='session', sessionId='session-partial'),
                          dict(type='qode_stream', phase='start', attempt='attempt'),
                          dict(type='qode_stream', phase='delta', attempt='attempt', text='PARTIAL_REPLY')]:
                kwargs['output']('stdout', json.dumps({'sessionId': 'session-partial', **event}))
            return 130
        result, output, _ = self.run_chat(['first', '/exit'], task)
        self.assertEqual(result, 0)
        self.assertIn('PARTIAL_REPLY\n[Unfinished response discarded]\nTask interrupted.', output)
        self.assertEqual(output.count('Unfinished response discarded'), 1)

    def test_menu_commands_dispatch_locally_and_validate_arguments(self):
        with patch('local_harness.model_picker.choose_model', return_value=None) as models:
            result, output, launch = self.run_chat(
                ['/help', '/new', '/resume session-existing', '/session', '/status', '/models',
                 '/resume', '/new extra', '/plan', '/help\nunwanted task', '/quit'], self.successful_turn)
        self.assertEqual(result, 0)
        launch.assert_not_called()
        models.assert_called_once()
        self.assertEqual(models.call_args.args[1], RuntimeConfig().model)
        self.assertIn('Commands and keyboard help', output)
        self.assertIn('History is preserved', output)
        self.assertIn('Session: session-existing', output)
        self.assertIn('Chat context budget:', output)
        self.assertIn('Usage: /resume ID', output)
        self.assertIn('Usage: /new', output)
        self.assertIn('Usage: /help', output)
        self.assertIn('Unknown command.', output)

    def test_noninteractive_input_requires_explicit_task(self):
        with patch('sys.stdin', io.StringIO('dangerous task\n')):
            with self.assertRaisesRegex(ValueError, 'interactive terminal'):
                run_terminal(RuntimeConfig())

    def test_chat_selection_routes_followup_and_cancel_preserves_selection(self):
        chosen = {'id': 'saved-session', 'cwd': '/saved/workspace', 'title': 'Saved title',
                  'messages': [{'role': 'assistant', 'text': 'Prior answer'}], 'truncated': False}
        with patch('local_harness.conversation_history.choose_chat', side_effect=[chosen, None, ValueError('unavailable')]):
            result, output, calls = self.run_chat(
                ['/chats', '/chats', '/chats', 'Continue', '/exit'], self.successful_turn)
        self.assertEqual(result, 0)
        calls.assert_called_once()
        self.assertEqual(calls.call_args.kwargs['session_id'], 'saved-session')
        self.assertEqual(calls.call_args.kwargs['workspace'], '/saved/workspace')
        self.assertEqual(calls.call_args.kwargs['model_override'], RuntimeConfig().model)
        self.assertIn('Prior answer', output)
        self.assertIn('unavailable', output)

    def test_multiline_message_keeps_indentation(self):
        prompt = '    first line\n        second line\n'
        _, _, launch = self.run_chat([prompt, '/exit'], self.successful_turn)
        self.assertEqual(launch.call_args.kwargs['prompt'], prompt)

    def test_model_picker_switches_next_request_and_preserves_session_identity(self):
        settings = {'context_tokens': 65536, 'max_output_tokens': 2048, 'temperature': .2, 'model_load_options': {}}
        with patch('local_harness.model_picker.choose_model', return_value=('second-instance', 'Second model', settings)):
            result, output, launch = self.run_chat(['first', '/models', 'second', '/status', '/exit'], self.successful_turn)
        self.assertEqual(result, 0)
        self.assertEqual(launch.call_args.kwargs['model_override'], 'second-instance')
        self.assertEqual(launch.call_args.kwargs['session_id'], 'session-fixture')
        self.assertIn('Model: Second model', output)
        self.assertIn('Chat context budget: 32,768 tokens', output)
        self.assertIn('Maximum output: 4,096 tokens | Temperature: 0.1', output)
        self.assertNotIn('GiB', output)

    def test_thread_preferences_survive_new_resume_and_model_switch(self):
        from local_harness.thread_settings import ensure_thread
        from copy import deepcopy
        calls = []
        def task(config, **kwargs):
            identifier = kwargs['session_id'] or ('session-a' if not calls else 'session-b')
            saved = ensure_thread(config, identifier, kwargs['thread_settings'])
            calls.append((identifier, deepcopy(saved['settings'])))
            kwargs['output']('stdout', json.dumps({'type': 'session', 'sessionId': identifier}))
            kwargs['output']('stdout', '{"type":"final","text":"ok"}')
            return 0
        chosen = {'context_tokens': 8192, 'max_output_tokens': 512, 'temperature': .7}
        with patch('local_harness.thread_editor.edit_thread', return_value=chosen), patch(
                'local_harness.model_picker.choose_model', return_value=('other', 'Other',
                    {'context_tokens': 65536, 'max_output_tokens': 8192, 'temperature': 1})):
            result, _, _ = self.run_chat(['/settings', 'a', '/new', 'b', '/resume session-a',
                                          '/models', 'a again', '/exit'], task)
        self.assertEqual(result, 0)
        self.assertEqual(calls[0], ('session-a', chosen))
        self.assertEqual(calls[2], ('session-a', chosen))
        self.assertEqual(calls[1][1], {'context_tokens': 32768, 'max_output_tokens': 4096, 'temperature': .1,
                                     'tool_catalog': 'auto'})

    def test_sigterm_exits_loop_and_incomplete_success_is_not_claimed(self):
        result, _, launch = self.run_chat(['task'], lambda *args, **kwargs: 143)
        self.assertEqual(result, 143)
        launch.assert_called_once()
        result, output, _ = self.run_chat(['task', '/exit'], lambda *args, **kwargs: 0)
        self.assertIn('completion is unverified', output)

    def test_events_sanitize_controls_and_restore_truncated_final(self):
        turn = TerminalTurn()
        with redirect_stdout(io.StringIO()) as output:
            turn.output('stdout', json.dumps({'type': 'text', 'text': 'short', 'truncated': True}))
            turn.output('stdout', json.dumps({'type': 'final', 'text': 'short full\x1b[2J\x07'}))
            turn.output('stderr', 'diagnostic\x1b]52;c;secret\x07')
        self.assertIn('complete answer', output.getvalue())
        self.assertNotIn('\x1b', output.getvalue())
        self.assertNotIn('\x07', output.getvalue())
        for line in ('not json', '[]', '{"type":"session","sessionId":"../bad"}'):
            with self.subTest(line=line), self.assertRaises(ValueError):
                turn.output('stdout', line)
        with self.assertRaisesRegex(ValueError, 'different session'):
            TerminalTurn('session-a').output('stdout', '{"type":"session","sessionId":"session-b"}')

    def test_process_output_drains_both_pipes_and_split_utf8(self):
        lines = []
        code = "import os; os.write(1, b'hel'); os.write(2, b'warning\\n'); os.write(1, 'lo \\u03bb\\nlast'.encode())"
        self.assertEqual(run_child([sys.executable, '-c', code], os.environ.copy(),
                                  output=lambda *row: lines.append(row)), 0)
        self.assertEqual([text for channel, text in lines if channel == 'stdout'], ['hello λ', 'last'])
        self.assertIn(('stderr', 'warning'), lines)

    def test_process_output_failure_reaps_child(self):
        with tempfile.TemporaryDirectory() as d:
            pid_file = Path(d) / 'pid'
            code = 'import os, pathlib, sys, time; pathlib.Path(sys.argv[1]).write_text(str(os.getpid())); print("x"*1100000, flush=True); time.sleep(60)'
            with self.assertRaisesRegex(ValueError, '1 MiB'):
                run_child([sys.executable, '-c', code, str(pid_file)], os.environ.copy(), output=lambda *row: None)
            with self.assertRaises(ProcessLookupError):
                os.kill(int(pid_file.read_text()), 0)

    def test_process_output_interrupt_forwards_signal_and_restores_handler(self):
        previous = signal.getsignal(signal.SIGINT)
        received = []
        def output(channel, line):
            received.append(line)
            if line == 'ready':
                os.kill(os.getpid(), signal.SIGINT)
        code = 'import signal, time; signal.signal(signal.SIGINT, lambda *args: exit(0)); print("ready", flush=True); time.sleep(60)'
        self.assertEqual(run_child([sys.executable, '-c', code], os.environ.copy(), output=output), 130)
        self.assertEqual(received, ['ready'])
        self.assertEqual(signal.getsignal(signal.SIGINT), previous)

    def test_initial_interface_in_real_terminal(self):
        with tempfile.TemporaryDirectory() as d:
            from local_harness.config import save_settings
            config = Path(d) / 'config.json'
            save_settings(RuntimeConfig(state_dir=str(Path(d) / 'state')), config)
            master, slave = pty.openpty()
            script = '''import sys
sys.path[:0] = [sys.argv[1], sys.argv[1] + '/tests']
import cli
from test_deepseek import fixture_manager
import local_harness.model_monitor as monitor
monitor.ModelManager = fixture_manager
raise SystemExit(cli.main(['--plain', '--no-web', '--config', sys.argv[2]]))
'''
            process = subprocess.Popen([sys.executable, '-c', script, str(ROOT), str(config)],
                                       stdin=slave, stdout=slave, stderr=slave, cwd=d)
            os.close(slave)
            transcript = bytearray()
            def until(marker, offset=0):
                end = time.monotonic() + 10
                while marker not in transcript[offset:] and time.monotonic() < end:
                    if select.select([master], [], [], .1)[0]:
                        transcript.extend(os.read(master, 65536))
                self.assertIn(marker, transcript[offset:])
            try:
                until(b'qode> ')
                offset = len(transcript)
                os.write(master, b'/help\n')
                until(b'qode> ', offset)  # Interrupt idle input, not the preceding help print.
                self.assertIn(b'/resume ID', transcript[offset:])
                process.send_signal(signal.SIGINT)
                until(b'Input cleared')
                os.write(master, b'/new\n/session\n/exit\n')
                self.assertEqual(process.wait(timeout=5), 0)
                self.assertIn(b'Qode | DeepSeek Harness', transcript)
                self.assertFalse((Path(d) / 'state/deepseek').exists())
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                os.close(master)
