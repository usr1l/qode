"""Reject lexical violations independently of a semantically correct answer."""
from pathlib import Path
import tempfile
import unittest

from local_harness.evaluation_cases import CORE_CASES, grade_case


class GradingFidelityTests(unittest.TestCase):
    def test_strict_json_rejects_duplicate_fields_nonfinite_values_and_fences(self):
        case = next(case for case in CORE_CASES if case.grader == 'json')
        with tempfile.TemporaryDirectory() as directory:
            for answer in ('{"ids":["wrong"],"ids":["R8","V2"],"count":2}',
                           '{"ids":["R8","V2"],"count":NaN}',
                           '```json\n{"ids":["R8","V2"],"count":2}\n```'):
                with self.subTest(answer=answer):
                    self.assertEqual(grade_case(case, answer, Path(directory), {})['formatting'], 'failed')

    def test_exact_output_whitespace_keeps_correctness_and_formatting_separate(self):
        case = CORE_CASES[0]
        with tempfile.TemporaryDirectory() as directory:
            result = grade_case(case, ' ' + case.expected + '\n', Path(directory), {})
            self.assertEqual(result['correctness'], 'passed')
            self.assertEqual(result['formatting'], 'failed')
            self.assertEqual(grade_case(case, case.expected, Path(directory), {})['formatting'], 'passed')
