"""Actual native terminal and web compositions over a controlled tool/provider."""
import json
import os
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

import measure_efficiency
import test_tool_discovery as discovery
from local_harness.deepseek_launch import launch_patch

ROOT = Path(__file__).resolve().parents[1]


def configure_preview(rows):
    for row in rows:
        for entry in row.get('insert', []):
            if entry['id'] == 'qode-retrieval-policy':
                entry['config']['structuralPreviewTokens'] = 512
    return rows + [{'insert': [{'id': 'fixture-structural-report',
        'name': str(ROOT / 'tests/fixtures/structural_report.mjs')}]}]


def preview_overlay(*args, **kwargs):
    return configure_preview(launch_patch(*args, **kwargs))


def worker(config, port, enabled, destination):
    original = measure_efficiency.overlay
    def overlay(path):
        observe = original(path)
        return lambda *args, **kwargs: configure_preview(observe(*args, **kwargs))
    with patch.object(measure_efficiency, 'overlay', side_effect=overlay):
        return measure_efficiency.web_worker(config, port, enabled, destination)


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
class PreviewRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.fixture = discovery.NativeToolDiscoveryTests('runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.responses = [[('fixture_report', {})]]

    def assert_evidence(self):
        f = self.fixture
        self.assertEqual(len(f.requests), 2)
        result = next(message for message in f.requests[1]['messages'] if message['role'] == 'tool')
        text = result['content']
        for evidence in ('expected revision 17', 'release code is CEDAR, replacing BIRCH', 'approved count is 31'):
            self.assertIn(evidence, text)
        self.assertIn('L299:', text)
        path = Path(re.search(r'Full formatted result stored at: (.*?)\. ', text).group(1))
        self.assertTrue(path.is_file())
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        full = path.read_text()
        self.assertEqual(len(full.splitlines()), 600)
        self.assertIn('Source: ledger.txt:42. Correction: release code is CEDAR, replacing BIRCH.', full)
        call = next(message for message in f.requests[1]['messages'] if message['role'] == 'assistant')['tool_calls'][0]
        self.assertEqual(result['tool_call_id'], call['id'])

    def test_terminal_preserves_full_spill_and_middle_evidence(self):
        with patch.object(discovery, 'launch_patch', side_effect=preview_overlay):
            self.fixture.run_turn(prompt='Inspect the diagnostic report and preserve its corrections.')
        self.assert_evidence()

    def test_ptc_program_still_receives_complete_canonical_result(self):
        f = self.fixture
        f.ptc = True
        f.responses = [[('run_code', {'description': 'Extract the original report correction',
            'code': 'const report = await tools.fixture_report({}); '
                    'return {lines: report.split("\\n").length, correction: report.split("\\n")[298]};'})]]
        with patch.object(discovery, 'launch_patch', side_effect=preview_overlay):
            f.run_turn()
        self.assertEqual(len(f.requests), 2)
        text = next(message['content'] for message in f.requests[1]['messages'] if message['role'] == 'tool')
        self.assertIn('600', text)
        self.assertIn('release code is CEDAR, replacing BIRCH', text)

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated Chrome')
    def test_standard_web_preserves_full_spill_and_middle_evidence(self):
        measure_efficiency.run_web(self.fixture, True, worker_script=Path(__file__).resolve(),
                                   prompt='Inspect the diagnostic report, then reply DISCOVERY_DONE.')
        self.assert_evidence()


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--worker':
        raise SystemExit(worker(sys.argv[2], sys.argv[3], sys.argv[4] == '1', sys.argv[5]))
    unittest.main()
