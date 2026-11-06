"""Native spill retention fixture, with no runtime or provider process."""
import json
import os
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native spill module')
class SpillPreviewTests(unittest.TestCase):
    def measure(self, options=None):
        from local_harness.deepseek_runtime import runtime_root
        from local_harness.executables import default_deepseek_executable, linux_node
        package = runtime_root(default_deepseek_executable()) / '@deepseek-ai/dsh/package.json'
        result = subprocess.run([linux_node(), str(Path(__file__).with_name('measure_spill_previews.mjs'))],
                                input=json.dumps({'runtimePackage': str(package), **(options or {})}),
                                capture_output=True, text=True, check=True, timeout=10)
        return json.loads(result.stdout)

    def test_native_spill_retains_ends_and_full_evidence_at_all_budgets(self):
        rows = self.measure()
        self.assertEqual(len(rows), 30)
        for row in rows:
            with self.subTest(id=row['id'], budget=row['budget']):
                self.assertEqual(row['full_evidence'], row['evidence_total'])
                self.assertLessEqual(row['preview_estimated_tokens'], row['budget'])
                self.assertTrue(row['canonical_value_unchanged'])
                if row['id'].endswith('-middle'):
                    self.assertEqual(row['inline_evidence'], 0)
                elif row['id'] == 'combined':
                    self.assertEqual(row['inline_evidence'], 2)
                else:
                    self.assertEqual(row['inline_evidence'], 1)

    def test_additional_structure_preserves_every_native_preview_and_recovers_middle(self):
        rows = self.measure({'compare': True, 'structuralPreviewTokens': 512})
        self.assertEqual(len(rows['candidate']), 30)
        for before, after in zip(rows['baseline'], rows['candidate']):
            with self.subTest(id=after['id'], budget=after['budget']):
                self.assertTrue(after['native_preview_preserved'])
                self.assertEqual(after['inline_evidence'], after['evidence_total'])
                self.assertEqual(after['full_bytes'], before['full_bytes'])
                self.assertLessEqual(after['preview_estimated_tokens'], after['budget'] + 512)


if __name__ == '__main__':
    unittest.main()
