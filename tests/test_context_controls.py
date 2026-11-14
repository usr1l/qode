"""Controlled native context commands and diagnostic-state isolation."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import patch

from local_harness.context_status import format_context
from local_harness.terminal_control import native_command_result, native_control_request
import test_thread_runtime as thread_fixture

ROOT = Path(__file__).resolve().parents[1]


class ContextPolicyTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node unavailable')
    def test_lifecycle_and_idle_boundary(self):
        subprocess.run(['node', str(ROOT / 'tests/test_context_lifecycle.mjs')],
                       check=True, capture_output=True, timeout=10)

    def test_native_command_identity_and_context_format_validation(self):
        result = {'schema': 'qode.native-command', 'version': 1, 'operation': 'context',
                  'sessionId': 'fixture', 'result': {}}
        self.assertEqual(native_command_result(result), result)
        for change in ({'version': 2}, {'version': True}, {'sessionId': '../other'}, {'operation': 'approve'}, {'result': []}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                native_command_result({**result, **change})
        view = {'schema': 'qode.context', 'version': 1, 'measurement_basis': 'native-estimate',
                'total_tokens': 321, 'effective_context_tokens': 8192}
        self.assertIn('321 / 8,192', format_context(view))
        self.assertIn('unvalidated', format_context(view))
        with self.assertRaises(ValueError):
            format_context({**view, 'total_tokens': True})


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed controlled native runtime')
class NativeContextControlsTests(unittest.TestCase):
    def setUp(self):
        self.fixture = thread_fixture.NativeThreadSettingsTests('runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def command(self, session, operation):
        f = self.fixture
        with patch('local_harness.model_relay.ModelManager', return_value=f.manager):
            return native_control_request(f.config, workspace=str(ROOT),
                                          session_id=session, operation=operation)

    def test_context_and_reset_do_not_generate_and_compact_uses_native_history(self):
        f = self.fixture
        self.assertEqual(f.run_turn('Remember MARKER_NATIVE. ' + 'details ' * 4500), 0)
        session = next(iter(f.session_ids()))
        count = len(f.requests)
        context = self.command(session, 'context')['result']
        self.assertEqual(len(f.requests), count)
        self.assertEqual(context['measurement_basis'], 'native-estimate')
        self.assertGreater(context['total_tokens'], 1000)
        self.assertFalse(self.command(session, 'tools-reset')['result']['automatic_expiry'])
        self.assertEqual(len(f.requests), count)
        compacted = self.command(session, 'compact')
        self.assertGreater(len(f.requests), count)
        self.assertEqual(compacted['result']['last_compaction']['phase'], 'completed')
        self.assertTrue(compacted['result']['last_compaction']['durable_progress'])
        self.assertLess(compacted['result']['total_tokens'], compacted['before']['total_tokens'])
        self.assertEqual(f.run_turn('Which marker remains?', session), 0)
        self.assertIn('<compacted-summary>', json.dumps(f.requests[-1]['messages']))
        self.assertIn('MARKER_NATIVE', json.dumps(f.requests[-1]['messages']))

    def test_tools_inspection_preserves_history_and_does_not_generate(self):
        from local_harness.tool_status import format_tools
        f = self.fixture
        self.assertEqual(f.run_turn('Remember TOOL_INSPECTION_MARKER.'), 0)
        session = next(iter(f.session_ids()))
        count = len(f.requests)
        before = self.command(session, 'context')['result']['total_tokens']
        snapshot = self.command(session, 'tools')['result']
        self.assertEqual(snapshot['schema'], 'qode.tool-policy')
        self.assertEqual(snapshot['admitted_basis'], 'last-native-request-header')
        self.assertIn('read', snapshot['last_admitted_tools'])
        self.assertTrue(snapshot['reset_allowed'])
        self.assertIn('Native approvals still apply', format_tools(snapshot))
        self.assertEqual(self.command(session, 'context')['result']['total_tokens'], before)
        self.assertEqual(len(f.requests), count)

    def test_isolated_native_history_keeps_shared_coordination(self):
        from local_harness.deepseek_launch import launch
        from local_harness.inference_state import _records
        f = self.fixture
        isolated = f.directory / 'diagnostic-native'
        observed = []
        def manager(config):
            observed.append(config.state_dir)
            return f.manager
        with patch('local_harness.model_relay.ModelManager', side_effect=manager):
            self.assertEqual(launch(f.config, web=False, prompt='Remember MARKER_NATIVE.',
                                    native_state_dir=str(isolated), workspace=str(f.directory)), 0)
        self.assertEqual(observed, [f.config.state_dir])
        self.assertEqual(len(list((isolated / 'deepseek/sessions').rglob('session.v*.jsonl*'))), 1)
        self.assertEqual(list((Path(f.config.state_dir) / 'deepseek/sessions').rglob('session.v*.jsonl*')), [])
        self.assertEqual(_records(f.config.state_dir), [])

    def test_explicit_reset_removes_discovered_groups_and_preserves_discovery(self):
        import test_tool_discovery as discovery_fixture
        f = discovery_fixture.NativeToolDiscoveryTests('runTest')
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.responses = [[('load_tools', {'groups': ['coding']})]]
        session = f.run_turn()
        self.assertIn('bash', f.names(f.requests[-1]))
        count = len(f.requests)
        with patch('local_harness.model_relay.ModelManager', return_value=f.manager):
            result = native_control_request(f.config, workspace=str(f.root), session_id=session,
                                            operation='tools-reset')
        self.assertIn('coding', result['result']['reset'])
        self.assertEqual(len(f.requests), count)
        f.run_turn(session)
        names = f.names(f.requests[-1])
        self.assertNotIn('bash', names)
        self.assertIn('load_tools', names)
        self.assertIn('search_tools', names)

    def test_native_skill_command_reads_scoped_registry_without_running_helper(self):
        import test_tool_discovery as discovery_fixture
        f = discovery_fixture.NativeToolDiscoveryTests('runTest')
        f.setUp()
        self.addCleanup(f.doCleanups)
        bundle = f.root / '.agents/skills/context-preflight-fixture'
        bundle.mkdir(parents=True)
        (bundle / 'SKILL.md').write_text('---\nname: context-preflight-fixture\n'
            'description: Controlled dependency check\nmetadata:\n  qode_preflight:\n'
            '    version: 1\n    executables: []\n    files: [helper.sh]\n'
            '    tools: []\n    capabilities: []\n---\nRun helper.sh.\n')
        (bundle / 'helper.sh').write_text('touch MUST_NOT_EXIST\n')
        session = f.run_turn()
        count = len(f.requests)
        with patch('local_harness.model_relay.ModelManager', return_value=f.manager):
            listing = native_control_request(f.config, workspace=str(f.root), session_id=session,
                operation='skill-list')['result']
            listed = next(item for item in listing['skills'] if item['name'] == 'context-preflight-fixture')
            self.assertEqual(listed['prerequisites'], 'unchecked')
            self.assertEqual(len(f.requests), count)
            result = native_control_request(f.config, workspace=str(f.root), session_id=session,
                                            operation='skill-check', skill_name='context-preflight-fixture')['result']
        self.assertEqual(result['schema'], 'qode.skill-preflight')
        self.assertEqual(result['name'], 'context-preflight-fixture')
        self.assertIn(result['status'], ('checked', 'limited'))
        self.assertEqual(len(f.requests), count)
        self.assertFalse(list(f.root.rglob('MUST_NOT_EXIST')))

    def test_repeated_native_pressure_compaction_at_small_128k_and_256k(self):
        from dataclasses import replace
        from local_harness.config import RuntimeConfig, save_settings
        f = self.fixture
        facts = ('CORRECTION: use 23, replacing 17. Task: fix parser.py only. '
                 'TEST_FACT: tests/parser_test.py passed. EVIDENCE: notes/source.txt:8. '
                 'PENDING: inspect the second fixture. CONSTRAINT: preserve unrelated files.')
        # A controlled summary verifies lifecycle and durable retention, not a
        # real model's ability to choose what to remember at these capacities.
        f.response_text = facts
        for context in (8192, 131072, 262144):
            with self.subTest(context=context):
                save_settings(replace(f.config, context_tokens=context), f.directory / 'config.json')
                f.config = RuntimeConfig.from_env(f.directory / 'config.json')
                f.manager.config = f.config
                f.manager.backend.models[0]['max_context_length'] = context
                f.manager.backend.models[0]['loaded_instances'][0]['config']['context_length'] = context
                start = len(f.requests)
                session = None
                summaries = lambda: [row for row in f.requests[start:]
                    if 'Output only the checkpoint text' in json.dumps(row['messages'])]
                filler = ('evidence-note-23456789 ' * 5000)[:1800 if context == 8192 else 94000]
                for _ in range(30):
                    previous = f.session_ids()
                    self.assertEqual(f.run_turn(facts + '\n' + filler, session), 0)
                    if session is None:
                        session = next(iter(f.session_ids() - previous))
                    if len(summaries()) >= 2:
                        break
                self.assertGreaterEqual(len(summaries()), 2)
                for request in summaries():
                    source = json.dumps(request['messages'])
                    for marker in ('CORRECTION', '23', 'parser.py', 'TEST_FACT', 'EVIDENCE', 'PENDING', 'CONSTRAINT'):
                        self.assertIn(marker, source)
                admitted = json.dumps(f.requests[-1]['messages'])
                self.assertIn('<compacted-summary>', admitted)
                for marker in ('CORRECTION', '23', 'parser.py', 'TEST_FACT', 'EVIDENCE', 'PENDING', 'CONSTRAINT'):
                    self.assertIn(marker, admitted)
