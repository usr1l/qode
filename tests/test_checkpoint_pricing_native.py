"""A packed model summary must clear the same shrink check as the native journal replacement."""
import os
from pathlib import Path
import re
import subprocess
import unittest

from local_harness.executables import linux_node
import test_thread_runtime as thread_fixture


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires controlled native runtime')
class NativeCheckpointPricingTests(unittest.TestCase):
    def test_oversized_generation_lands_with_fact_and_existing_archive_hint(self):
        fixture = thread_fixture.NativeThreadSettingsTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.manager.backend.models[0]['key'] = 'qwen3.8-9b-distill'
        fixture.response_text = 'Filed.'
        self.assertEqual(fixture.run_turn('File this earlier field log. ' + 'Observation logged. ' * 300), 0)
        session, = fixture.session_ids()
        fixture.response_text = ''
        self.assertTrue(fixture.compact_with_control(session)['result']['last_compaction']['durable_progress'])
        fact = 'Current depot deadline is July 19.'
        fixture.response_text = 'Recorded.'
        self.assertEqual(fixture.run_turn(fact + ' Check the inspection list. ' + 'Testing complete. ' * 65, session), 0)

        def summarize(payload):
            directory = payload['messages'][-1]['content']
            ref = re.search(r'^(msg:\d+) user "Current depot deadline', directory, re.M)[1]
            return 'Complete the inspection. ' + 'Routine details were reviewed. ' * 500 + f'\nEVIDENCE {ref} "{fact}"'

        fixture.response_text = summarize
        first = len(fixture.requests)
        progress = fixture.compact_with_control(session)['result']['last_compaction']
        self.assertEqual(len(fixture.requests), first + 1)
        self.assertGreater(progress['before_tokens'], progress['after_tokens'])
        directory = Path(fixture.config.state_dir) / 'deepseek'
        self.assertEqual(len(list((directory / 'compaction-sources').rglob('*.jsonl'))), 1)
        subprocess.run([linux_node(), str(Path(__file__).with_name('test_checkpoint_frame.mjs')),
                        str(Path(fixture.config.executable).absolute().parents[1]),
                        str(directory / 'sessions'), session], check=True, capture_output=True, text=True, timeout=15)
