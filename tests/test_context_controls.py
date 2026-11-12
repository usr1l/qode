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
        for change in ({'version': 2}, {'sessionId': '../other'}, {'operation': 'approve'}, {'result': []}):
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
