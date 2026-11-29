"""Controlled headless compaction, tool lookup and a fresh-process continuation."""
import json
import os
from pathlib import Path
import re
import subprocess
import unittest

from local_harness.executables import linux_node
import test_thread_runtime as thread_fixture
from test_models import instance


class CheckpointPolicyTests(unittest.TestCase):
    def test_matched_checkpoint_protocol(self):
        subprocess.run([linux_node(), str(Path(__file__).with_name('test_checkpoint_evaluation.mjs'))],
                       capture_output=True, check=True, timeout=15)

    def test_checkpoint_user_record_selection(self):
        subprocess.run([linux_node(), str(Path(__file__).with_name('test_checkpoint_user_records.mjs'))],
                       capture_output=True, check=True, timeout=15)

    def test_complete_checkpoint_budget(self):
        subprocess.run([linux_node(), str(Path(__file__).with_name('test_checkpoint_packing.mjs'))],
                       capture_output=True, check=True, timeout=15)

    def test_optional_semantic_checkpoint_recall(self):
        subprocess.run([linux_node(), str(Path(__file__).with_name('test_checkpoint_semantic.mjs'))],
                       capture_output=True, check=True, timeout=15)

    def test_reproducible_observations_and_model_selection(self):
        subprocess.run([linux_node(), str(Path(__file__).with_name('test_checkpoint_observations.mjs'))],
                       capture_output=True, check=True, timeout=15)


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires controlled native runtime')
class DistillContinuationTests(unittest.TestCase):
    def test_two_checkpoints_and_fresh_process_lookup(self):
        f = thread_fixture.NativeThreadSettingsTests('runTest')
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.manager.backend.models[0]['key'] = 'qwen3.8-9b-distill'
        old = 'The release deadline is June 12.'
        new = 'The release deadline is June 19.'
        original = old + ' ' + 'notes ' * 1400 + 'Beryl remittance reference ORCHID-73.'
        note = f.directory / 'verified-reading.txt'
        note.write_text('Inventory row: stable receipt.\n' * 40)
        read = ('read', {'file_path': str(note)})
        f.tool_calls = [read, read]
        self.assertEqual(f.run_turn(original), 0)
        tool_results = [m['content'] for m in f.requests[-1]['messages'] if m['role'] == 'tool']
        self.assertEqual(sum('Inventory row' in text for text in tool_results), 2)
        # Assembly also runs between tool calls. The two reads are current-turn
        # witnesses until a new user message arrives.
        for request in f.requests:
            self.assertNotIn('checkpoint_read', [t['function']['name'] for t in request['tools']])
        session, = f.session_ids()
        source_ids = []

        def summary(request):
            prompt = request['messages'][-1]['content']
            match = re.search(r'^(msg:\d+) user "The release deadline is June (12|19)\.', prompt, re.M)
            if not match:
                return 'Missing expected source directory.'
            source_ids.append(match[1])
            if len(source_ids) == 1:
                return f'Plan for June 12.\nEVIDENCE {source_ids[0]} "{old}"'
            return f'Plan for June 19.\nEVIDENCE {match[1]} replaces {source_ids[0]} "{new}" | "June 12"'

        f.response_text = summary
        self.assertTrue(f.compact_with_control(session)['result']['last_compaction']['durable_progress'])
        self.assertEqual(len(source_ids), 1)
        tool_results = [m['content'] for m in f.requests[-1]['messages'] if m['role'] == 'tool']
        self.assertEqual(sum('Inventory row' in text for text in tool_results), 1)
        self.assertIn('later tool result', tool_results[0])
        f.response_text = 'Acknowledged.'
        self.assertEqual(f.run_turn(new + ' The organizer rescheduled. ' + 'notes ' * 1000, session), 0)
        f.response_text = summary
        self.assertTrue(f.compact_with_control(session)['result']['last_compaction']['durable_progress'])
        self.assertEqual(len(source_ids), 2)
        self.assertGreater(f.requests[-1]['max_tokens'], 2048)
        f.response_text = 'Ready.'
        first = len(f.requests)
        self.assertEqual(f.run_turn('What was the beryl remittance reference?', session), 0)
        self.assertEqual(len(f.requests), first + 1)
        messages = f.requests[-1]['messages']
        checkpoint = next(m['content'] for m in messages if '<compacted-summary>' in str(m.get('content')))
        self.assertIn(old, checkpoint)
        self.assertIn(new, checkpoint)
        self.assertIn('replaces', checkpoint)
        self.assertIn('"previousQuote":' + json.dumps(old), checkpoint)
        self.assertNotIn('ORCHID-73', checkpoint)
        self.assertTrue(any('ORCHID-73' in str(m['content']) and source_ids[0] in str(m['content'])
                            for m in messages))

        f.tool_calls = [('checkpoint_read', {'ref': source_ids[0], 'offset': original.index('Beryl')})]
        self.assertEqual(f.run_turn('Open the original receipt.', session), 0)
        result = [m['content'] for m in f.requests[-1]['messages'] if m['role'] == 'tool']
        self.assertTrue(any('ORCHID-73' in text and source_ids[0] in text for text in result), result)

        f.manager.backend.models[0]['loaded_instances'] = []
        replacement = f.manager.backend.models[1]
        replacement['loaded_instances'] = [instance('replacement-instance')]
        self.assertEqual(f.run_turn('Continue with the current plan.', session), 0)
        self.assertNotIn('checkpoint_read', [t['function']['name'] for t in f.requests[-1]['tools']])

    def test_task_boundary_saved_before_pressure_and_retrievable_after_compaction(self):
        f = thread_fixture.NativeThreadSettingsTests('runTest')
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.manager.backend.models[0]['key'] = 'qwen3.8-9b-distill'
        old = 'We abandoned the mirror crawler because it lost redirects.'
        new = 'We reinstated the crawler after a redirect repair.'
        f.response_text = old
        self.assertEqual(f.run_turn('Investigate the crawler. ' + 'inventory ' * 1500), 0)
        session, = f.session_ids()
        f.tool_calls = [('checkpoint_read', {'boundary': 'mirror crawler'})]
        f.response_text = 'Recorded.'
        self.assertEqual(f.run_turn('Why did we stop that attempt?', session), 0)
        self.assertIn(old, next(m['content'] for m in f.requests[-1]['messages'] if m['role'] == 'tool'))
        reader = Path(__file__).with_name('fixtures') / 'checkpoint_boundaries.mjs'
        runtime = Path(f.config.executable).absolute().parents[1]
        journal = Path(f.config.state_dir) / 'deepseek/sessions'
        rows = json.loads(subprocess.check_output([linux_node(), str(reader), str(runtime), str(journal), session]))
        self.assertTrue(any(mark['quote'] == old for row in rows for mark in row['marks']))
        self.assertEqual(f.run_turn('Decision: ' + new, session), 0)
        f.response_text = 'Continue the inventory.'
        self.assertTrue(f.compact_with_control(session)['result']['last_compaction']['durable_progress'])
        f.tool_calls = [('checkpoint_read', {'boundary':'crawler'})]
        self.assertEqual(f.run_turn('Recover both changes of approach.', session), 0)
        results = [m['content'] for m in f.requests[-1]['messages'] if m['role'] == 'tool']
        self.assertTrue(any(old in text and new in text for text in results))
