"""Lazy PTC prototype uses real native SDK, dispatch, history and permissions."""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import measure_efficiency
import test_tool_discovery as discovery
import test_terminal_permissions as permissions
from local_harness.deepseek_launch import launch_patch
from local_harness.thread_settings import save_thread, view_thread
from test_models import instance

ROOT = Path(__file__).resolve().parents[1]


def configure_ptc(rows, config, enabled=True):
    for row in rows:
        for entry in row.get('insert', []):
            if entry['id'] == 'qode-tool-discovery':
                entry['config']['ptcLazyDiscovery'] = enabled
    return rows + [{'insert': [{'id': 'fixture-lazy-ptc-mode',
        'name': str(ROOT / 'tests/fixtures/selective_ptc.mjs'),
        'config': {'mode': 'ptc', 'observeAssembly': True,
                   'path': str(Path(config.state_dir) / 'ptc-fixture.jsonl')}}]}]


def ptc_overlay(*args, **kwargs):
    return configure_ptc(launch_patch(*args, **kwargs), args[0])


def worker(config, port, enabled, destination):
    original = measure_efficiency.overlay
    def overlay(path):
        observe = original(path)
        return lambda *args, **kwargs: configure_ptc(observe(*args, **kwargs), args[0])
    with patch.object(measure_efficiency, 'overlay', side_effect=overlay):
        return measure_efficiency.web_worker(config, port, enabled, destination)


def program(code):
    return [('run_code', {'description': 'Exercise controlled PTC discovery', 'code': code})]


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
class PtcDiscoveryRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.fixture = discovery.NativeToolDiscoveryTests('runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def sequence(self):
        self.fixture.responses = [program('const loaded = await tools.search_tools({query: "write"}); '
            'try { await tools.write({file_path: "premature.txt", content: "no"}); } '
            'catch { console.log("WAIT_FOR_NEXT_REQUEST"); } return loaded;'),
            program('return await tools.write({file_path: "restored.txt", content: "RESTORED_CAPABILITY"});')]

    def assert_sequence(self):
        f = self.fixture
        self.assertEqual(len(f.requests), 3)
        self.assertEqual(f.names(f.requests[0]), {'run_code'})
        first, following = (request['messages'][0]['content'] for request in f.requests[:2])
        metadata = (Path(f.config.state_dir) / 'ptc-fixture.jsonl').read_text()
        self.assertTrue('\n  search_tools:' in first, metadata)
        self.assertNotIn('\n  write:', first)
        self.assertNotIn('Track every background job', first)
        self.assertIn('\n  write:', following)
        self.assertIn('Track every background job', following)
        self.assertIn('WAIT_FOR_NEXT_REQUEST', json.dumps(f.requests[1]['messages']))
        self.assertFalse((f.root / 'premature.txt').exists())
        self.assertEqual((f.root / 'restored.txt').read_text(), 'RESTORED_CAPABILITY')

    def test_discovery_restores_capability_on_next_request(self):
        self.sequence()
        with patch.object(discovery, 'launch_patch', side_effect=ptc_overlay):
            self.fixture.run_turn()
        self.assert_sequence()

    def test_custom_run_code_in_native_mode_is_unchanged(self):
        f = self.fixture
        enabled = False
        def enabled_native(*args, **kwargs):
            rows = launch_patch(*args, **kwargs)
            for row in rows:
                for entry in row.get('insert', []):
                    if entry['id'] == 'qode-tool-discovery':
                        entry['config']['ptcLazyDiscovery'] = enabled
            return rows + [{'insert': [{'id': 'fixture-custom-run-code',
                'name': str(ROOT / 'tests/fixtures/custom_run_code.mjs')}]}]
        with patch.object(discovery, 'launch_patch', side_effect=enabled_native):
            f.run_turn()
            baseline = f.requests[-1]
            enabled = True
            f.run_turn()
        candidate = f.requests[-1]
        self.assertEqual(candidate, baseline)
        self.assertIn('run_code', f.names(candidate))
        self.assertNotIn('search_tools', f.names(candidate))

    def test_selection_survives_resume_model_switch_and_eager_reset(self):
        f = self.fixture
        f.responses = [program('return await tools.load_tools({groups: ["coding"]});')]
        with patch.object(discovery, 'launch_patch', side_effect=ptc_overlay):
            session = f.run_turn()
            f.manager.backend.models[0]['loaded_instances'] = []
            f.manager.backend.models[1]['loaded_instances'] = [instance('ptc-switched')]
            f.run_turn(session)
            self.assertEqual(f.requests[-1]['model'], 'ptc-switched')
            self.assertIn('\n  write:', f.requests[-1]['messages'][0]['content'])
            f.run_turn()
            self.assertNotIn('\n  write:', f.requests[-1]['messages'][0]['content'])
            record = view_thread(f.config, session)
            save_thread(f.config, session, {**record['settings'], 'tool_loading': 'eager'}, record['revision'])
            f.run_turn(session)
            self.assertNotIn('\n  search_tools:', f.requests[-1]['messages'][0]['content'])
            self.assertIn('\n  workflow:', f.requests[-1]['messages'][0]['content'])

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated Chrome')
    def test_standard_web_ptc_discovery_restores_capability(self):
        self.sequence()
        measure_efficiency.run_web(self.fixture, True, worker_script=Path(__file__).resolve(),
                                   prompt='Exercise PTC discovery, then reply DISCOVERY_DONE.')
        self.assert_sequence()


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
class PtcDiscoveryPermissionTests(unittest.TestCase):
    def test_loading_write_keeps_native_approval_rejection(self):
        f = permissions.NativeTerminalPermissionTests('runTest')
        f.setUp()
        self.addCleanup(f.doCleanups)
        target = f.workspace / 'rejected.txt'
        codes = ['return await tools.search_tools({query: "write"});',
                 'return await tools.write(' + json.dumps({'file_path': str(target), 'content': 'DENIED',
                    'sandbox_permissions': 'workspace-write', 'justification': 'Controlled denial fixture'}) + ');']
        f.responses = [({'role': 'assistant', 'tool_calls': [{'index': 0, 'id': 'ptc-' + str(index),
            'type': 'function', 'function': {'name': 'run_code', 'arguments': json.dumps(program(code)[0][1])}}]}, 'tool_calls')
            for index, code in enumerate(codes)]
        with patch('local_harness.deepseek_launch.launch_patch', side_effect=ptc_overlay):
            session = f.run_turn(permission_preset='read-only', tool_loading='lazy', outcome='rejected')
        self.assertFalse(target.exists())
        approvals = [event for event in f.controls if event['type'] == 'approval']
        self.assertEqual(len(approvals), 1)
        self.assertEqual(approvals[0]['toolName'], 'write')
        self.assertEqual(f.permissions(session)['current'], 'read-only')


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--worker':
        raise SystemExit(worker(sys.argv[2], sys.argv[3], sys.argv[4] == '1', sys.argv[5]))
    unittest.main()
