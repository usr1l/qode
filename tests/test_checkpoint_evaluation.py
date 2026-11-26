"""A benchmark ledger can certify completion only after identity verification."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from measure_checkpoint_retention import finish_ledger


class CheckpointLedgerTests(unittest.TestCase):
    def test_failed_or_changed_final_identity_invalidates_scores(self):
        for change, reader, status in (
            (ValueError, {'return_value': {'identifier': 'another-instance'}}, 'changed'),
            (OSError, {'side_effect': OSError('snapshot unavailable')}, 'unverified'),
        ):
            with self.subTest(status=status), TemporaryDirectory() as temp:
                path = Path(temp) / 'trial.jsonl'
                path.write_text('{"phase":"scores","physical_identity_status":"awaiting-postcheck"}\n')
                with patch('measure_checkpoint_retention.physical_identity', **reader), self.assertRaises(change):
                    finish_ledger(path, {'identifier': 'trial-model'}, object())
                rows = [json.loads(line) for line in path.read_text().splitlines()]
                self.assertEqual([row['phase'] for row in rows], ['scores', 'error'])
                self.assertEqual(rows[-1]['physical_identity_status'], status)
