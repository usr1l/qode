"""Compaction retains native busy and approval ownership in actual runtime calls."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from local_harness.deepseek_launch import launch_patch
import test_deepseek


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires controlled installed native runtime')
class NativeCompactionSafetyTests(unittest.TestCase):
    def test_pending_approval_blocks_manual_compaction_and_keeps_denial(self):
        with tempfile.TemporaryDirectory() as directory:
            result = Path(directory) / 'approval.jsonl'
            def overlay(*args, **kwargs):
                return launch_patch(*args, **kwargs) + [{'insert': [{'id': 'fixture-context-approval',
                    'name': str(Path(__file__).parent / 'fixtures/context_approval.mjs'),
                    'config': {'path': str(result)}}]}]
            fixture = test_deepseek.NativeDeepSeekTests('test_terminal_refuses_write_after_rejected_approval')
            try:
                with patch('local_harness.deepseek_launch.launch_patch', side_effect=overlay):
                    fixture.test_terminal_refuses_write_after_rejected_approval()
                records = [json.loads(line) for line in result.read_text().splitlines()]
                self.assertTrue(records)
                self.assertTrue(all(record['result']['kind'] == 'error' for record in records), records)
                for record in records:
                    self.assertRegex(record['result']['text'], 'idle|busy|in progress')
                self.assertTrue(all(record['before'] == record['after'] for record in records))
            finally:
                fixture.doCleanups()


if __name__ == '__main__':
    unittest.main()
