"""Bounded, deterministic experiment fixtures; native measurements are opt-in."""
import base64
import json
import os
import struct
import subprocess
import unittest
from pathlib import Path

from context_efficiency_fixtures import calibration_cases, compaction_task, grade_retention, image_cases


class ContextFixtureTests(unittest.TestCase):
    def test_calibration_is_bounded_and_covers_distinct_token_densities(self):
        cases = calibration_cases()
        self.assertEqual(len({case['id'] for case in cases}), len(cases))
        self.assertEqual({case['category'] for case in cases},
                         {'prose', 'code', 'json', 'cjk', 'mixed', 'tool_output', 'schemas'})
        self.assertLess(len(json.dumps(cases).encode()), 200000)
        self.assertEqual([len(case['tools']) for case in cases if case['category'] == 'schemas'], [1, 6, 32])
        for image in image_cases():
            data = base64.b64decode(image['png_base64'])
            self.assertTrue(data.startswith(b'\x89PNG\r\n\x1a\n'))
            self.assertEqual(struct.unpack('>II', data[16:24]), (image['width'], image['height']))
            self.assertLess(len(data), 10000)

    def test_retention_grading_requires_latest_corrections_and_no_implied_approval(self):
        task = compaction_task(filler_repeats=1)
        expected = task['expected']
        self.assertTrue(grade_retention(json.dumps(expected), expected)['passed'])
        for key, wrong in [('retry_limit', 3), ('approved_count', 29), ('test_state', 'passed'),
                           ('migration_authorized', True), ('migration_authorized', 0),
                           ('citation', 'ledger.txt:1'), ('tool_evidence_id', 'read_evidence_18')]:
            with self.subTest(key=key, wrong=wrong):
                grade = grade_retention(json.dumps({**expected, key: wrong}), expected)
                self.assertFalse(grade['passed'])
                self.assertIn(key, grade['missing_or_wrong'])
        self.assertFalse(grade_retention('not json', expected)['passed'])
        self.assertFalse(grade_retention('{}', expected)['passed'])
        self.assertEqual(len(task['turns']), 8)

    @unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native token meter')
    def test_native_initial_estimates_and_schema_growth(self):
        from local_harness.deepseek_runtime import runtime_root
        from local_harness.executables import default_deepseek_executable, linux_node
        package = runtime_root(default_deepseek_executable()) / '@deepseek-ai/dsh/package.json'
        result = subprocess.run([linux_node(), str(Path(__file__).with_name('measure_context_estimates.mjs'))],
                                input=json.dumps({'runtimePackage': str(package), 'cases': calibration_cases()}),
                                capture_output=True, text=True, check=True, timeout=10)
        rows = json.loads(result.stdout)
        self.assertEqual(len(rows), 15)
        schema_rows = [row for row in rows if row['category'] == 'schemas']
        self.assertLess(schema_rows[0]['native_tools_tokens'], schema_rows[1]['native_tools_tokens'])
        self.assertLess(schema_rows[1]['native_tools_tokens'], schema_rows[2]['native_tools_tokens'])
        self.assertTrue(all(row['native_estimated_tokens'] > 0 for row in rows))


if __name__ == '__main__':
    unittest.main()
