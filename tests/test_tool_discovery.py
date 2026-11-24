"""Private providers verify native tool loading, admission and durable selection."""
import http.server
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig, save_settings
from local_harness.deepseek_launch import launch, launch_patch
from local_harness.executables import default_deepseek_executable
from local_harness.thread_settings import save_thread, thread_defaults, view_thread
from test_deepseek import fixture_manager
from test_models import instance

ROOT = Path(__file__).resolve().parents[1]


class DiscoveryPolicyTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node is unavailable')
    def test_catalog(self):
        subprocess.run(['node', str(ROOT / 'tests/test_tool_discovery.mjs')], check=True,
                       capture_output=True, timeout=15)


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'set QODE_TEST_DEEPSEEK=1 for native checks')
class NativeToolDiscoveryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.requests = []
        self.responses = []
        self.fetches = []
        self.ptc = False
        self.collision = False
        self.inspect_policy = False
        owner = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_args): pass
            def do_GET(self):
                owner.fetches.append(self.path)
                self.send_response(200); self.end_headers()
                self.wfile.write(b'<html><title>Access Denied</title></html>' if self.path.startswith('/fail')
                                 else b'HEAD_MARKER\n' + b'large result line\n' * 2000 + b'\nTAIL_MARKER'
                                 if self.path.startswith('/large') else ('Verified source ' + self.path + '.').encode())
            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                owner.requests.append(request)
                calls = owner.responses.pop(0) if owner.responses else None
                delta = {'role': 'assistant', 'content': 'DISCOVERY_DONE'} if calls is None else {
                    'role': 'assistant', 'tool_calls': [{'index': i, 'id': f'call_{len(owner.requests)}_{i}', 'type': 'function',
                        'function': {'name': name, 'arguments': json.dumps(args)}} for i, (name, args) in enumerate(calls)]}
                self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.end_headers()
                for data, finish in [(delta, None), ({}, 'stop' if calls is None else 'tool_calls')]:
                    chunk = {'id': 'discovery', 'object': 'chat.completion.chunk', 'created': 1,
                             'model': request['model'], 'choices': [{'index': 0, 'delta': data, 'finish_reason': finish}]}
                    self.wfile.write(('data: ' + json.dumps(chunk) + '\n\n').encode())
                self.wfile.write(b'data: [DONE]\n\n'); self.wfile.flush()
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        config = RuntimeConfig(state_dir=str(self.root / 'state'), model='fixture',
                               executable=default_deepseek_executable(),
                               endpoint=f'http://127.0.0.1:{server.server_port}/v1')
        save_settings(config, self.root / 'config.json')
        self.config = RuntimeConfig.from_env(self.root / 'config.json')
        self.manager = fixture_manager(self.config)
        self.metadata = self.root / 'metadata.jsonl'

    def run_turn(self, session=None, settings=None, prompt='Exercise the fixture.', expected_code=0,
                 legacy_default=True):
        events, errors = [], []
        if session is None and settings is None and legacy_default:
            settings = {**thread_defaults(self.config), 'tool_catalog': 'general'}
        def overlay(*args, **kwargs):
            return launch_patch(*args, **kwargs) + [{'insert': [{'id': 'fixture-discovery',
                'name': str(ROOT / 'tests/fixtures/tool_discovery.mjs'),
                'config': {'path': str(self.metadata), 'ptc': self.ptc, 'collision': self.collision,
                           'inspectPolicy': self.inspect_policy}}]}]
        def output(channel, line):
            (events if channel == 'stdout' else errors).append(json.loads(line) if channel == 'stdout' else line)
        with patch('local_harness.model_relay.ModelManager', return_value=self.manager), \
                patch('local_harness.deepseek_launch.launch_patch', side_effect=overlay):
            code = launch(self.config, web=False, prompt=prompt, session_id=session,
                          json_events=True, output=output, workspace=str(self.root), thread_settings=settings)
        self.assertEqual(code, expected_code, errors[-10:])
        self.events, self.errors = events, errors
        rows = [json.loads(line) for line in self.metadata.read_text().splitlines()]
        for row in rows:
            self.assertEqual(row['tools'], row['header'])
            self.assertGreater(row['measurement'], 0)
        return next(event['sessionId'] for event in events if event['type'] == 'session')

    @staticmethod
    def names(request):
        return {tool['function']['name'] for tool in request.get('tools', [])}

    def test_required_instructions_remain_and_reference_bodies_load_only_when_read(self):
        (self.root / 'AGENTS.md').write_text('REQUIRED_RULE: Preserve native approvals. '
            'Read WORKFLOW.md before repository edits; ordinary chat does not require it.')
        (self.root / 'WORKFLOW.md').write_text('DEFERRED_WORKFLOW_MARKER')
        self.responses = [[('read', {'file_path': str(self.root / 'WORKFLOW.md')})]]
        self.run_turn()
        initial = json.dumps(self.requests[0]['messages'])
        self.assertIn('REQUIRED_RULE', initial)
        self.assertNotIn('DEFERRED_WORKFLOW_MARKER', initial)
        self.assertIn('DEFERRED_WORKFLOW_MARKER', json.dumps(self.requests[1]['messages']))

    def test_search_loads_coding_with_jobs_and_instructions_only_after_admission(self):
        self.responses = [[('search_tools', {'query': 'edit files'}),
                           ('bash', {'command': 'printf PREMATURE', 'description': 'Premature fixture'})],
                          [('bash', {'command': 'printf SEARCH_EXECUTED', 'description': 'Controlled fixture'})]]
        session = self.run_turn()
        core = self.names(self.requests[0])
        self.assertEqual(core, {'read', 'skill', 'web_search', 'web_fetch', 'search_tools', 'load_tools', 'fixture_echo'})
        self.assertNotIn('Track every background job', self.requests[0]['messages'][0]['content'])
        self.assertIn('TOOL_NOT_LOADED', json.dumps(self.requests[1]['messages']))
        self.assertNotIn('PREMATURE', ''.join(m['content'] for m in self.requests[1]['messages'] if m['role'] == 'tool'))
        self.assertIn('SEARCH_EXECUTED', json.dumps(self.requests[2]['messages']))
        for name in ['bash', 'write', 'edit', 'glob', 'grep', 'working_directory', 'job_output', 'job_kill', 'job_list']:
            self.assertIn(name, self.names(self.requests[1]))
        self.assertIn('Track every background job', self.requests[1]['messages'][0]['content'])
        self.assertNotIn('read_image', self.names(self.requests[1]))
        self.run_turn(session)
        self.assertIn('bash', self.names(self.requests[-1]))
        self.run_turn()
        self.assertNotIn('bash', self.names(self.requests[-1]))

    def test_search_invalid_no_match_repeat_and_exact_visible_tool(self):
        self.responses = [[('search_tools', {'query': ''})], [('search_tools', {'query': 'x' * 257})],
                          [('search_tools', {'query': 'no-such-capability-xyz'})],
                          [('search_tools', {'query': 'fixture_echo'})],
                          [('search_tools', {'query': 'read_image'})], [('search_tools', {'query': 'read_image'})]]
        self.run_turn()
        first = self.names(self.requests[0])
        for request in self.requests[1:5]:
            self.assertEqual(self.names(request), first)
        for request in self.requests[5:]:
            self.assertEqual(self.names(request), first | {'read_image'})
        self.assertIn('No matching tools', json.dumps(self.requests[3]['messages']))
        self.assertNotIn('bash', self.names(self.requests[-1]))

    def test_search_name_collision_keeps_custom_tool(self):
        self.collision = 'search_tools'
        self.run_turn()
        self.assertIn('workflow', self.names(self.requests[0]))
        self.assertNotIn('load_tools', self.names(self.requests[0]))
        tool = next(t['function'] for t in self.requests[0]['tools'] if t['function']['name'] == 'search_tools')
        self.assertEqual(tool['description'], 'An existing custom loader.')

    def test_discovery_denies_premature_calls_and_survives_resume_model_switch_and_isolation(self):
        self.responses = [[('load_tools', {'groups': ['invalid']})],
            [('load_tools', {'groups': ['browsing']}), ('browser', {'action': 'status'})],
            [('browser', {'action': 'status'})]]
        session = self.run_turn()
        self.assertIn('load_tools', self.names(self.requests[0]))
        self.assertIn('fixture_echo', self.names(self.requests[0]))
        self.assertNotIn('browser', self.names(self.requests[0]))
        self.assertIn('web_search', self.names(self.requests[0]))
        self.assertIn('web_fetch', self.names(self.requests[0]))
        self.assertNotIn('browser', self.names(self.requests[1]))
        self.assertIn('browser', self.names(self.requests[2]))
        self.assertIn('TOOL_NOT_LOADED', json.dumps(self.requests[2]['messages']))
        self.assertIn('"running":false', json.dumps(self.requests[3]['messages']).replace(' ', '').replace('\\"', '"'))
        self.assertNotIn('workflow', self.names(self.requests[-1]))
        self.assertEqual(len(self.requests), 4)
        for _ in range(3):
            self.run_turn()
            self.assertNotIn('browser', self.names(self.requests[-1]))
        self.manager.backend.models[0]['loaded_instances'] = []
        self.manager.backend.models[1]['loaded_instances'] = [instance('switched-instance')]
        self.run_turn(session)
        self.assertIn('browser', self.names(self.requests[-1]))
        self.assertEqual(self.requests[-1]['model'], 'switched-instance')
        for index in range(3):
            self.run_turn(session, prompt=f'Remember LAZY_MARKER {index}. ' + 'details ' * 4500)
        record = view_thread(self.config, session)
        # Leave room for the current message and core search/fetch schemas while
        # verifying that a previously compacted conversation keeps its selection.
        save_thread(self.config, session, {**record['settings'], 'context_tokens': 24576,
                    'max_output_tokens': 512}, record['revision'])
        self.run_turn(session)
        self.assertIn('browser', self.names(self.requests[-1]))

        self.assertIn('<compacted-summary>', json.dumps(self.requests[-1]['messages']))

    def test_failed_retrievals_allow_an_answer_and_followup_resets_feedback(self):
        endpoint = self.config.endpoint.removesuffix('/v1')
        self.responses = [[('bash', {'description': 'Read a controlled failed retrieval',
                                   'command': f'curl -s {endpoint}/fail-{i}'})] for i in range(4)]
        self.responses.insert(0, [('search_tools', {'query': 'bash'})])
        session = self.run_turn()
        self.assertEqual(len(self.requests), 6)
        self.assertEqual(len(self.fetches), 4)
        self.assertIn('The last two retrievals failed', json.dumps(self.requests[-1]['messages']))
        previous = json.dumps(self.requests[-1]['messages']).count('[Qode research feedback]')
        self.responses = [[('bash', {'description': 'Try the controlled source on follow-up',
                                   'command': f'curl -s {endpoint}/fail-0'})]]
        self.run_turn(session, prompt='Continue with a new approach.')
        self.assertEqual(len(self.requests), 8)
        self.assertEqual(len(self.fetches), 5)
        self.assertEqual(json.dumps(self.requests[-1]['messages']).count('[Qode research feedback]'), previous)

    def test_fourteen_distinct_retrievals_can_complete_in_one_turn(self):
        endpoint = self.config.endpoint.removesuffix('/v1')
        self.responses = [[('bash', {'description': 'Read another controlled source',
                                   'command': f'curl -s {endpoint}/page-{i}'})] for i in range(14)]
        self.responses.insert(0, [('load_tools', {'groups': ['coding']})])
        self.run_turn()
        self.assertEqual(len(self.requests), 16)
        self.assertEqual(self.fetches, [f'/page-{i}' for i in range(14)])
        results = [message['content'] for message in self.requests[-1]['messages'] if message['role'] == 'tool']
        for i in range(14):
            self.assertTrue(any(f'Verified source /page-{i}.' in result for result in results))
        self.assertNotIn('[Qode research feedback]', json.dumps(self.requests[-1]['messages']))

    def test_ptc_nested_retrievals_can_retry(self):
        self.ptc = True
        endpoint = self.config.endpoint.removesuffix('/v1')
        command = json.dumps(f'curl -s {endpoint}/large')
        self.responses = [[('run_code', {'description': 'Read a controlled source through PTC',
            'code': f'return await tools.bash({{description: "Read a controlled source", command: {command}}});'})]] * 4
        self.run_turn()
        self.assertEqual(len(self.requests), 5)
        self.assertEqual(len(self.fetches), 4)

    def test_repeated_retrieval_is_flagged_and_large_result_stays_recoverable(self):
        endpoint = self.config.endpoint.removesuffix('/v1')
        self.responses = [[('bash', {'description': 'Read a controlled large result',
                                   'command': f'curl -s {endpoint}/large'})]] * 4
        self.responses.insert(0, [('load_tools', {'groups': ['coding']})])
        self.run_turn()
        self.assertEqual(len(self.requests), 6)
        self.assertEqual(len(self.fetches), 4)
        self.assertIn('This retrieval already ran successfully', json.dumps(self.requests[-1]['messages']))
        result = next(m['content'] for m in reversed(self.requests[2]['messages']) if m['role'] == 'tool')
        self.assertLess(len(result), 12000)
        self.assertIn('HEAD_MARKER', result)
        self.assertIn('TAIL_MARKER', result)
        self.assertIn('Full formatted result stored at:', result)
        import re
        path = Path(re.search(r'Full formatted result stored at: (.*?)\. ', result).group(1))
        self.assertTrue(path.exists())
        self.assertIn('large result line\n' * 2000, path.read_text())
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_eager_preference_restores_catalog_and_can_return_to_lazy(self):
        settings = {'context_tokens': 32768, 'max_output_tokens': 512, 'temperature': .1, 'tool_loading': 'eager'}
        session = self.run_turn(settings=settings)
        self.assertIn('workflow', self.names(self.requests[-1]))
        self.assertNotIn('load_tools', self.names(self.requests[-1]))
        self.assertNotIn('search_tools', self.names(self.requests[-1]))
        eager_bytes = len(json.dumps(self.requests[-1]['tools']))
        record = view_thread(self.config, session)
        save_thread(self.config, session, {**record['settings'], 'tool_loading': 'lazy'}, record['revision'])
        self.run_turn(session)
        self.assertNotIn('workflow', self.names(self.requests[-1]))
        self.assertIn('load_tools', self.names(self.requests[-1]))
        self.assertLess(len(json.dumps(self.requests[-1]['tools'])), eager_bytes * .65)

    def test_ptc_preserves_native_transport_without_discovery(self):
        self.ptc = True
        self.run_turn()
        self.assertEqual(self.names(self.requests[-1]), {'run_code'})
        self.assertNotIn('qode-tool-discovery', json.dumps(self.requests[-1]['messages']))
        self.assertNotIn('load_tools', json.dumps(self.requests[-1]['messages']))

    def test_custom_loader_collision_preserves_custom_tool_and_full_catalog(self):
        self.collision = True
        self.run_turn()
        self.assertIn('workflow', self.names(self.requests[-1]))
        loader = next(tool for tool in self.requests[-1]['tools'] if tool['function']['name'] == 'load_tools')
        self.assertEqual(loader['function']['description'], 'An existing custom loader.')


    def test_coding_task_catalog_is_initial_per_chat_and_explicit_changes_do_not_reset_discovery(self):
        settings = {**thread_defaults(self.config), 'tool_catalog': 'coding'}
        self.responses = [[('bash', {'command': 'printf INITIAL_CODE', 'description': 'Controlled task'})]]
        session = self.run_turn(settings=settings)
        initial_tools = self.names(self.requests[0])
        self.assertIn('edit', initial_tools)
        self.assertIn('bash', initial_tools)
        self.assertNotIn('todo_write', initial_tools)
        self.assertNotIn('browser', initial_tools)
        self.assertIn('INITIAL_CODE', json.dumps(self.requests[1]['messages']))
        self.run_turn(session)
        self.assertEqual(initial_tools, self.names(self.requests[-1]))
        self.run_turn()
        self.assertNotIn('bash', self.names(self.requests[-1]))
        saved = view_thread(self.config, session)
        save_thread(self.config, session, {**saved['settings'], 'tool_catalog': 'general'}, saved['revision'])
        self.run_turn(session)
        self.assertNotIn('bash', self.names(self.requests[-1]))
        self.assertIn('INITIAL_CODE', json.dumps(self.requests[-1]['messages']))
        self.responses = [[('load_tools', {'groups': ['coding']})]]
        self.run_turn(session)
        self.assertIn('bash', self.names(self.requests[-1]))
        self.run_turn(session)
        self.assertIn('bash', self.names(self.requests[-1]))

    def test_auto_exposes_everyday_tools_immediately_and_preserves_required_guidance(self):
        self.inspect_policy = True
        self.run_turn(legacy_default=False)
        names = self.names(self.requests[0])
        self.assertTrue({'read', 'skill', 'web_search', 'web_fetch', 'bash', 'write', 'edit',
                         'glob', 'grep', 'working_directory', 'search_tools', 'load_tools'} <= names)
        self.assertFalse({'job_list', 'job_kill', 'browser', 'workflow', 'read_image'} & names)
        self.assertIn('Tool policy: Auto', self.requests[0]['messages'][0]['content'])
        row = json.loads(self.metadata.read_text().splitlines()[0])['policy']
        self.assertEqual(row['configured_policy'], 'auto')
        self.assertIn('bash', row['last_admitted_tools'])
        self.assertEqual(row['admitted_basis'], 'last-native-request-header')
        self.assertFalse(row['reset_allowed'])

    def test_auto_scoped_edit_and_real_tests_need_no_discovery_roundtrip(self):
        from local_harness.evaluation_cases import CORE_CASES, run_independent_tests
        case = next(case for case in CORE_CASES if case.id == 'scoped-parser-edit-v1')
        fixed = '''def read_flags(text):
    if not text.strip(): return {}
    result = {}
    for pair in text.split(","):
        key, separator, value = pair.partition("=")
        if not separator or not key.strip(): raise ValueError("invalid")
        result[key.strip()] = value.strip()
    return result
'''
        for policy in ('auto', 'general', 'coding'):
            with self.subTest(policy=policy):
                fixture = NativeToolDiscoveryTests('runTest')
                fixture.setUp()
                self.addCleanup(fixture.doCleanups)
                case.prepare(fixture.root)
                calls = [[('read', {'file_path': 'parser.py'})],
                         [('write', {'file_path': 'parser.py', 'content': fixed})],
                         [('bash', {'command': 'python3 -B -m unittest discover -s tests -v',
                                    'description': 'Run the real frozen parser tests'})]]
                if policy == 'general':
                    calls.insert(0, [('load_tools', {'groups': ['coding']})])
                fixture.responses = calls
                fixture.run_turn(prompt=case.prompts[0],
                                 settings={**thread_defaults(fixture.config), 'tool_catalog': policy})
                self.assertEqual(len(fixture.requests), 5 if policy == 'general' else 4)
                self.assertEqual('write' in self.names(fixture.requests[0]), policy != 'general')
                self.assertEqual((fixture.root / 'parser.py').read_text(), fixed)
                self.assertEqual((fixture.root / 'notes.txt').read_text(), dict(case.files)['notes.txt'])
                self.assertEqual((fixture.root / 'tests/test_parser.py').read_text(), dict(case.files)['tests/test_parser.py'])
                command_ids = {event['callId'] for event in fixture.events
                    if event.get('type') == 'tool_call' and event.get('tool') == 'bash'}
                results = [event for event in fixture.events
                    if event.get('type') == 'tool_result' and event.get('callId') in command_ids]
                self.assertEqual(len(results), 1)
                self.assertEqual(results[0]['status'], 'completed')
                self.assertEqual(run_independent_tests(fixture.root)['status'], 'passed')
                # Scripted providers compare the real native read/write/test
                # path. Native read-before-write protection remains in place.

    def test_auto_optional_discovery_waits_for_admission_and_reset_retains_core(self):
        from local_harness.terminal_control import native_control_request
        self.responses = [[('search_tools', {'query': 'read_image'}),
                           ('read_image', {'file_path': 'not-an-image.png'})]]
        session = self.run_turn(legacy_default=False)
        self.assertNotIn('read_image', self.names(self.requests[0]))
        self.assertIn('read_image', self.names(self.requests[1]))
        self.assertIn('TOOL_NOT_LOADED', json.dumps(self.requests[1]['messages']))
        count = len(self.requests)
        with patch('local_harness.model_relay.ModelManager', return_value=self.manager):
            result = native_control_request(self.config, workspace=str(self.root), session_id=session,
                                            operation='tools-reset')
        self.assertIn('images', result['result']['reset'])
        self.assertEqual(len(self.requests), count)
        self.run_turn(session)
        self.assertIn('bash', self.names(self.requests[-1]))
        self.assertNotIn('read_image', self.names(self.requests[-1]))

    def test_auto_core_recovers_from_missing_file_without_loading_a_group(self):
        (self.root / 'manifest.txt').write_text('ledger.txt')
        (self.root / 'ledger.txt').write_text('RECOVERED_LEDGER')
        self.responses = [[('read', {'file_path': 'missing.txt'})],
                          [('read', {'file_path': 'manifest.txt'})],
                          [('read', {'file_path': 'ledger.txt'})]]
        self.run_turn(legacy_default=False)
        self.assertEqual(len(self.requests), 4)
        self.assertIn('RECOVERED_LEDGER', json.dumps(self.requests[-1]['messages']))
        self.assertTrue(any(event.get('type') == 'tool_result' and event.get('status') == 'error'
                            for event in self.events))

    def test_auto_tool_visibility_keeps_native_read_only_and_approval_denial(self):
        import test_terminal_permissions as permission_fixture
        fixture = permission_fixture.NativeTerminalPermissionTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        target = fixture.workspace / 'denied-auto.txt'
        fixture.responses = [fixture.write(target), fixture.write(target, escalate=True)]
        session = fixture.run_turn(permission_preset='read-only', outcome='rejected',
                                   tool_loading='lazy', tool_catalog='auto')
        self.assertIn('write', self.names(fixture.requests[0]))
        self.assertFalse(target.exists())
        self.assertEqual(fixture.permissions(session)['current'], 'read-only')
        self.assertEqual(len([event for event in fixture.controls if event['type'] == 'approval']), 1)

    def test_established_native_chat_without_sidecar_keeps_general_until_explicit_change(self):
        session = self.run_turn()
        sidecar = Path(self.config.state_dir) / 'thread-settings' / (session + '.json')
        sidecar.unlink()
        self.run_turn(session)
        self.assertNotIn('bash', self.names(self.requests[-1]))
        saved = view_thread(self.config, session)
        self.assertNotIn('tool_catalog', saved['settings'])
        save_thread(self.config, session, {**saved['settings'], 'tool_catalog': 'auto'}, saved['revision'])
        self.run_turn(session)
        self.assertIn('bash', self.names(self.requests[-1]))
        self.run_turn(session)
        self.assertIn('bash', self.names(self.requests[-1]))


if __name__ == '__main__':
    unittest.main()
