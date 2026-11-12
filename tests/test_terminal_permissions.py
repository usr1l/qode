"""Native terminal permission and approval behavior with isolated model fixtures."""

from contextlib import redirect_stdout
import http.server
import io
import json
import os
from pathlib import Path
import signal
import tempfile
import threading
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.deepseek_launch import launch
from local_harness.executables import default_deepseek_executable
from test_deepseek import fixture_manager


def permission_state(current='workspace-write', session_id=None):
    modes = [('read-only', 'ask'), ('workspace-write', 'ask'), ('danger-full-access', 'never')]
    return {
        'sessionId': session_id, 'current': current, 'defaultPreset': 'workspace-write',
        'sandbox': current, 'approval': dict(modes)[current],
        'options': [{'value': mode, 'name': mode, 'sandbox': mode, 'approval': approval}
                    for mode, approval in modes],
    }


class MenuView:
    def __init__(self, choices):
        self.choices = iter(choices)
        self.menus = []
        self.messages = []

    def choose(self, title, options, default=None):
        self.menus.append((title, options, default))
        return next(self.choices)

    def say(self, text, **_):
        self.messages.append(text)

    def section(self, text):
        self.messages.append(text)

    def status(self, text):
        self.messages.append(text)


class PermissionPresentationTests(unittest.TestCase):
    def test_permission_menu_uses_native_catalog_and_cancellation_keeps_choice(self):
        from local_harness.terminal_permissions import choose_permission
        state = permission_state()
        state['options'].append({'value': 'custom-native', 'name': 'Native configured mode',
                                 'description': 'Keep fixture changes inside the workspace',
                                 'sandbox': 'read-only', 'approval': 'ask'})
        view = MenuView([None])
        self.assertIsNone(choose_permission(view, state))
        self.assertEqual(state['current'], 'workspace-write')
        self.assertTrue(any(value == 'custom-native' for value, _ in view.menus[0][1]))
        self.assertEqual(view.menus[0][2], 'workspace-write')
        labels = dict(view.menus[0][1])
        self.assertIn('Native configured mode', labels['custom-native'])
        self.assertIn('Keep fixture changes inside the workspace', labels['custom-native'])
        shown = '\n'.join(view.messages)
        self.assertIn('workspace-write', shown)
        self.assertIn('ask', shown)

    def test_full_access_confirmation_can_be_cancelled(self):
        from local_harness.terminal_permissions import choose_permission
        view = MenuView(['danger-full-access', None])
        self.assertIsNone(choose_permission(view, permission_state()))
        self.assertEqual(len(view.menus), 2)

    def test_approval_defaults_to_rejection_and_displays_exact_action(self):
        from local_harness.terminal_permissions import request_approval
        request = {'type': 'approval', 'id': 'approval-fixture', 'sessionId': 'session-fixture',
                   'toolName': 'bash', 'reason': 'Need the requested access',
                   'arguments': {'command': 'printf "%s" "two words"',
                                 'sandbox_permissions': 'danger-full-access'}}
        view = MenuView(['rejected'])
        self.assertEqual(request_approval(view, request), 'rejected')
        self.assertEqual(view.menus[0][2], 'rejected')
        shown = '\n'.join(view.messages)
        self.assertIn('bash', shown)
        self.assertIn('two words', shown)
        self.assertIn('danger-full-access', shown)

    def test_cancelled_approval_does_not_prompt_or_grant(self):
        from local_harness.terminal_permissions import request_approval
        cancelled = threading.Event()
        cancelled.set()
        view = MenuView([])
        self.assertEqual(request_approval(view, {'type': 'approval', 'id': 'expired',
                                                'sessionId': 'fixture', 'toolName': 'write'},
                                          cancelled=cancelled), 'cancelled')
        self.assertEqual(view.menus, [])

    def test_native_json_arguments_are_readable_and_untrusted_controls_are_removed(self):
        from local_harness.terminal_permissions import approval_details
        command = 'printf "%s" "$(literal)"'
        shown = approval_details({'toolName': 'bash', 'sessionId': 'fixture-session',
                                  'callId': 'fixture-call', 'reason': '\x1b[31mfixture reason',
                                  'arguments': json.dumps({'command': command})})
        self.assertIn('Session: fixture-session', shown)
        self.assertIn('Call: fixture-call', shown)
        self.assertIn('\n  "command": ', shown)
        self.assertIn('$(literal)', shown)
        self.assertNotIn('\x1b', shown)
        raw = approval_details({'toolName': 'fixture', 'arguments': '{incomplete native JSON'})
        self.assertIn('{incomplete native JSON', raw)

    def test_undisplayable_action_is_unavailable_without_an_approval_menu(self):
        from local_harness.terminal_permissions import MAX_APPROVAL_DETAIL, request_approval
        for arguments in ({'command': 'x' * MAX_APPROVAL_DETAIL}, {'invalid': float('nan')}):
            with self.subTest(kind=type(arguments).__name__):
                view = MenuView([])
                self.assertEqual(request_approval(view, {'toolName': 'fixture',
                                                         'arguments': arguments}), 'unavailable')
                self.assertEqual(view.menus, [])


class PermissionCommandTests(unittest.TestCase):
    def run_chat(self, entries, choose):
        from local_harness.terminal_chat import run_terminal
        inputs = iter(entries)
        session_number = 0

        def task(config, **kwargs):
            nonlocal session_number
            if kwargs['session_id'] is None:
                session_number += 1
            session_id = kwargs['session_id'] or f'session-fixture-{session_number}'
            kwargs['output']('stdout', json.dumps({'type': 'session', 'sessionId': session_id}))
            kwargs['output']('stdout', json.dumps({'type': 'final', 'text': 'FIXTURE_DONE'}))
            return 0

        def inspect(config, *, workspace, session_id=None, preset=None):
            return permission_state(preset or 'workspace-write', session_id)

        with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()) as output, patch(
                'local_harness.terminal_chat.launch', side_effect=task) as launched, patch(
                'local_harness.terminal_control.permissions_request', side_effect=inspect) as inspected, patch(
                'local_harness.terminal_permissions.choose_permission', side_effect=choose), patch.dict(
                os.environ, {'LOCAL_HARNESS_CONFIG': str(Path(directory) / 'config.json')}):
            result = run_terminal(RuntimeConfig(state_dir=directory), ask=lambda _: next(inputs))
        return result, output.getvalue(), launched, inspected

    def test_command_is_discoverable_and_rejects_arguments(self):
        from local_harness.terminal_commands import command_matches, parse_command
        self.assertEqual(parse_command('/permissions'), ('/permissions', ''))
        self.assertIn('/permissions', [command.name for command in command_matches('/per')])
        with self.assertRaisesRegex(ValueError, 'Usage: /permissions'):
            parse_command('/permissions danger-full-access')

    def test_cancelled_permissions_menu_does_not_start_conversation(self):
        result, _, launched, inspected = self.run_chat(['/permissions', '/exit'], [None])
        self.assertEqual(result, 0)
        launched.assert_not_called()
        self.assertEqual(inspected.call_count, 1)
        self.assertIsNone(inspected.call_args.kwargs.get('session_id'))
        self.assertIsNone(inspected.call_args.kwargs.get('preset'))

    def test_unstarted_choice_applies_to_first_turn_and_new_discards_override(self):
        result, _, launched, inspected = self.run_chat(
            ['/permissions', 'First task', '/new', 'Second task', '/exit'], ['read-only'])
        self.assertEqual(result, 0)
        self.assertEqual(launched.call_count, 2)
        self.assertEqual(launched.call_args_list[0].kwargs.get('permission_preset'), 'read-only')
        self.assertIsNone(launched.call_args_list[1].kwargs.get('permission_preset'))
        self.assertTrue(all(call.kwargs.get('preset') is None for call in inspected.call_args_list))

    def test_existing_session_choice_is_saved_without_a_generation(self):
        result, _, launched, inspected = self.run_chat(
            ['First task', '/permissions', '/exit'], ['read-only'])
        self.assertEqual(result, 0)
        launched.assert_called_once()
        saved = [call for call in inspected.call_args_list if call.kwargs.get('preset') is not None]
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0].kwargs.get('session_id'), 'session-fixture-1')
        self.assertEqual(saved[0].kwargs.get('preset'), 'read-only')


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1',
                     'set QODE_TEST_DEEPSEEK=1 for installed-runtime checks')
class NativeTerminalPermissionTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.workspace = self.root / 'workspace'
        self.workspace.mkdir()
        self.requests = []
        self.responses = []
        self.events = []
        self.controls = []
        self.call_count = 0
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                owner.requests.append(payload)
                if owner.responses:
                    delta, finish = owner.responses.pop(0)
                else:
                    delta, finish = {'role': 'assistant', 'content': 'FIXTURE_DONE'}, 'stop'
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.end_headers()
                for chunk, reason in [(delta, None), ({}, finish)]:
                    event = {'id': 'fixture', 'object': 'chat.completion.chunk', 'created': 1,
                             'model': payload['model'],
                             'choices': [{'index': 0, 'delta': chunk, 'finish_reason': reason}]}
                    self.wfile.write(('data: ' + json.dumps(event) + '\n\n').encode())
                self.wfile.write(b'data: [DONE]\n\n')
                self.wfile.flush()

        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.config = RuntimeConfig(state_dir=str(self.root / 'state'),
                                    executable=default_deepseek_executable(), model='fixture',
                                    endpoint=f'http://127.0.0.1:{self.server.server_port}/v1')
        environment = patch.dict(os.environ, {'DSH_PERMISSION_MODE': 'workspace-write'})
        environment.start()
        self.addCleanup(environment.stop)
        manager = patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(self.config))
        manager.start()
        self.addCleanup(manager.stop)

    def permissions(self, session_id=None, preset=None):
        from local_harness.terminal_control import permissions_request
        return permissions_request(self.config, workspace=str(self.workspace),
                                   session_id=session_id, preset=preset)

    def run_turn(self, *, outcome='rejected', tool_loading='eager', tool_catalog=None, **kwargs):
        self.events = []
        self.controls = []
        diagnostics = []
        timed_out = threading.Event()

        def control(event, cancelled):
            self.controls.append(event)
            if event['type'] == 'approval':
                self.assertFalse(cancelled.is_set())
                return outcome

        def output(channel, line):
            if channel == 'stdout':
                self.events.append(json.loads(line))
            else:
                diagnostics.append(line)

        def interrupt_fixture():
            timed_out.set()
            os.kill(os.getpid(), signal.SIGINT)

        watchdog = threading.Timer(20, interrupt_fixture)
        watchdog.daemon = True
        watchdog.start()
        try:
            from local_harness.thread_settings import thread_defaults
            settings = {**thread_defaults(self.config), 'tool_loading': tool_loading}
            if tool_catalog is not None:
                settings['tool_catalog'] = tool_catalog
            result = launch(self.config, web=False, prompt='Perform the fixture task.',
                            json_events=True, output=output, workspace=str(self.workspace),
                            terminal_control=control, thread_settings=settings, **kwargs)
        finally:
            watchdog.cancel()
        evidence = json.dumps({'requests': len(self.requests), 'events': self.events,
                               'control': self.controls, 'stderr': diagnostics})[-6000:]
        self.assertFalse(timed_out.is_set(), 'Native fixture exceeded 20 seconds: ' + evidence)
        self.assertEqual(result, 0, evidence)
        sessions = [event['sessionId'] for event in self.events if event['type'] == 'session']
        self.assertEqual(len(sessions), 1)
        self.assertTrue(any(event['type'] == 'final' for event in self.events))
        return sessions[0]

    def write(self, target, *, escalate=False, content='APPROVED_FIXTURE'):
        self.call_count += 1
        arguments = {'file_path': str(target), 'content': content}
        if escalate:
            arguments.update(sandbox_permissions='workspace-write', justification='Write the test fixture')
        return ({'role': 'assistant', 'tool_calls': [{'index': 0, 'id': 'fixture-call-' + str(self.call_count),
                 'type': 'function', 'function': {'name': 'write', 'arguments': json.dumps(arguments)}}]},
                'tool_calls')

    def test_inspect_permissions_does_not_create_conversation_or_call_provider(self):
        state = self.permissions()
        self.assertIsNone(state['sessionId'])
        self.assertEqual(state['current'], 'workspace-write')
        self.assertEqual(state['sandbox'], 'workspace-write')
        self.assertEqual(state['approval'], 'ask')
        self.assertEqual({option['value'] for option in state['options']},
                         {'read-only', 'workspace-write', 'danger-full-access'})
        self.assertEqual(self.requests, [])
        self.assertEqual(list((Path(self.config.state_dir) / 'deepseek/sessions').rglob('session.v*.jsonl*')), [])

    def test_permission_changes_persist_for_resume_without_changing_new_session_default(self):
        session_id = self.run_turn(permission_preset='read-only')
        self.assertEqual(self.permissions(session_id)['current'], 'read-only')
        requests_before = len(self.requests)
        state = self.permissions(session_id, 'danger-full-access')
        self.assertEqual(state['current'], 'danger-full-access')
        self.assertEqual(state['approval'], 'never')
        self.assertEqual(len(self.requests), requests_before)
        self.assertEqual(self.permissions(session_id)['current'], 'danger-full-access')
        self.assertEqual(self.run_turn(session_id=session_id), session_id)
        observed = [event for event in self.controls if event['type'] == 'permissions']
        self.assertTrue(observed)
        self.assertEqual(observed[-1]['current'], 'danger-full-access')
        self.assertEqual(self.permissions()['current'], 'workspace-write')
        fresh_id = self.run_turn()
        self.assertNotEqual(fresh_id, session_id)
        self.assertEqual(self.permissions(fresh_id)['current'], 'workspace-write')

    def test_allow_once_executes_requested_write_without_widening_session(self):
        target = self.workspace / 'approved.txt'
        later = self.workspace / 'still-denied.txt'
        self.responses = [self.write(target), self.write(target, escalate=True), self.write(later)]
        session_id = self.run_turn(permission_preset='read-only', outcome='allowed-once')
        self.assertEqual(target.read_text(), 'APPROVED_FIXTURE')
        self.assertFalse(later.exists())
        approvals = [event for event in self.controls if event['type'] == 'approval']
        self.assertEqual(len(approvals), 1)
        self.assertEqual(approvals[0]['toolName'], 'write')
        self.assertEqual(approvals[0]['sessionId'], session_id)
        self.assertIn(str(target), json.dumps(approvals[0]))
        self.assertEqual(self.permissions(session_id)['current'], 'read-only')

    def test_rejected_and_unavailable_approvals_do_not_write(self):
        for outcome in ('rejected', 'cancelled', None):
            with self.subTest(outcome=outcome):
                target = self.workspace / ('denied-' + str(outcome) + '.txt')
                self.responses = [self.write(target), self.write(target, escalate=True)]
                session_id = self.run_turn(permission_preset='read-only', outcome=outcome)
                self.assertFalse(target.exists())
                self.assertEqual(len([event for event in self.controls if event['type'] == 'approval']), 1)
                self.assertEqual(self.permissions(session_id)['current'], 'read-only')

    def test_coding_catalog_preserves_denial_and_one_time_approval_scope(self):
        for outcome in ('rejected', 'allowed-once'):
            with self.subTest(outcome=outcome):
                target = self.workspace / (outcome + '.txt')
                later = self.workspace / (outcome + '-later.txt')
                self.responses = [self.write(target), self.write(target, escalate=True), self.write(later)]
                first_request = len(self.requests)
                session = self.run_turn(permission_preset='read-only', outcome=outcome,
                                        tool_loading='lazy', tool_catalog='coding')
                self.assertIn('write', {tool['function']['name'] for tool in self.requests[first_request]['tools']})
                self.assertEqual(target.exists(), outcome == 'allowed-once')
                if target.exists():
                    self.assertEqual(target.read_text(), 'APPROVED_FIXTURE')
                self.assertFalse(later.exists())
                self.assertEqual(len([event for event in self.controls if event['type'] == 'approval']), 1)
                self.assertEqual(self.permissions(session)['current'], 'read-only')

    def test_invalid_permission_and_missing_session_do_not_change_saved_policy(self):
        session_id = self.run_turn(permission_preset='read-only')
        requests_before = len(self.requests)
        with self.assertRaises((ValueError, RuntimeError)):
            self.permissions(session_id, 'invented-permission')
        self.assertEqual(self.permissions(session_id)['current'], 'read-only')
        with self.assertRaises((ValueError, RuntimeError)):
            self.permissions('nonexistent-fixture-session', 'danger-full-access')
        self.assertEqual(len(self.requests), requests_before)


if __name__ == '__main__':
    unittest.main()
