"""Opt-in native PTC catalog experiment with controlled providers."""
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import test_tool_discovery as discovery


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
class SelectivePtcTests(unittest.TestCase):
    def setUp(self):
        self.fixture = discovery.NativeToolDiscoveryTests('runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def turn(self, mode, allow=None):
        f = self.fixture
        self.selection_path = f.root / ('selection-' + str(len(f.requests)) + '.jsonl')
        original = discovery.launch_patch
        def overlay(*args, **kwargs):
            return original(*args, **kwargs) + [{'insert': [{
                'id': 'fixture-selective-ptc',
                'name': str(Path(__file__).parent / 'fixtures/selective_ptc.mjs'),
                'config': {'mode': mode, 'allow': allow, 'path': str(self.selection_path)},
            }]}]
        with patch.object(discovery, 'launch_patch', side_effect=overlay):
            f.run_turn()
        return json.loads(self.selection_path.read_text().splitlines()[-1])

    def test_selected_ptc_uses_native_sdk_and_dispatch_restrictions(self):
        f = self.fixture
        f.responses = [[('run_code', {'description': 'Read selected evidence',
            'code': 'return await tools.read({file_path: "evidence.txt"});'})],
            [('run_code', {'description': 'Try an unselected write',
            'code': 'return await tools.write({path: "forbidden.txt", content: "no"});'})]]
        (f.root / 'evidence.txt').write_text('SELECTIVE_EVIDENCE=31\n')
        selected = self.turn('ptc', ['read'])
        self.assertEqual(selected['selected'], ['read'])
        self.assertGreater(len(selected['full']), 10)
        self.assertEqual(f.names(f.requests[0]), {'run_code'})
        self.assertIn('SELECTIVE_EVIDENCE=31', json.dumps(f.requests[1]['messages']))
        self.assertIn('interface ToolArgsMap', f.requests[0]['messages'][0]['content'])
        self.assertFalse((f.root / 'forbidden.txt').exists())
        self.assertIn('write', json.dumps(f.requests[-1]['messages']))
        self.assertTrue(any(token in json.dumps(f.requests[-1]['messages']).lower()
                            for token in ('not a function', 'unknown_tool', 'not defined')))

    def test_selected_sdk_is_smaller_than_full_ptc_without_changing_direct_schema_count(self):
        f = self.fixture
        full = self.turn('ptc')
        full_request = f.requests[-1]
        selected = self.turn('ptc', ['read'])
        selected_request = f.requests[-1]
        self.assertEqual(f.names(full_request), {'run_code'})
        self.assertEqual(f.names(selected_request), {'run_code'})
        self.assertLess(len(json.dumps(selected_request['messages'])), len(json.dumps(full_request['messages'])))
        self.assertGreater(len(full['selected']), len(selected['selected']))


if __name__ == '__main__':
    unittest.main()
