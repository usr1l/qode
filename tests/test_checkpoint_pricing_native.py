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

    def test_length_archive_carries_verified_facts_and_reason_into_new_process(self):
        fixture = thread_fixture.NativeThreadSettingsTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.manager.backend.models[0]['key'] = 'qwen3.8-9b-distill'
        former = 'Former cutoff voltage was 24 V.'
        current = 'Revised cutoff voltage is 18 V.'
        reason = 'We abandoned the copper probe because it lost calibration.'
        fixture.response_text = reason
        self.assertEqual(fixture.run_turn(former + ' ' + 'Instrument log. ' * 100, settings={
            'context_tokens': 16000, 'max_output_tokens': 192, 'temperature': .1}), 0)
        session, = fixture.session_ids()
        fixture.response_text = 'Recorded.'
        self.assertEqual(fixture.run_turn(current + ' ' + 'Bench record. ' * 60, session), 0)

        def select(payload):
            directory = payload['messages'][-1]['content']
            old = re.search(r'^(msg:\d+) user "Former cutoff', directory, re.M)[1]
            new = re.search(r'^(msg:\d+) user "Revised cutoff', directory, re.M)[1]
            return f'Continue the bench review.\nEVIDENCE {new} replaces {old} "{current}" | "{former}"'

        fixture.response_text = select
        self.assertTrue(fixture.compact_with_control(session)['result']['last_compaction']['durable_progress'])
        fixture.response_text = 'Filed.'
        self.assertEqual(fixture.run_turn('Inspection register. ' + 'Bench reference checked. ' * 260, session), 0)
        first = next(m['content'] for m in fixture.requests[-1]['messages'] if '<compacted-summary>' in str(m['content']))
        self.assertIn('"previousQuote":"' + former + '"', first)
        self.assertIn(reason, first)
        calls = len(fixture.requests)
        fixture.response_text, fixture.finish_reason = 'UNCOMMITTED model prose. A new value of 414 V.', 'length'
        progress = fixture.compact_with_control(session)['result']['last_compaction']
        self.assertEqual(len(fixture.requests), calls + 1)
        self.assertGreater(progress['before_tokens'], progress['after_tokens'])
        fixture.response_text, fixture.finish_reason = 'OK.', 'stop'
        self.assertEqual(fixture.run_turn('Continue the bench review.', session), 0)
        final = next(m['content'] for m in fixture.requests[-1]['messages'] if '<compacted-summary>' in str(m['content']))
        self.assertIn('Source-backed checkpoint.', final)
        self.assertIn('checkpoint-sources.jsonl', final)
        self.assertIn('"previousQuote":"' + former + '"', final)
        self.assertIn(current, final)
        self.assertIn(reason, final)
        self.assertNotIn('UNCOMMITTED', final)
        self.assertNotIn('414 V', final)
