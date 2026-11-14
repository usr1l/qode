"""Reject lexical violations independently of a semantically correct answer."""
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from local_harness.evaluation_cases import CORE_CASES, EXTENDED_CASES, SUITE_VERSION, grade_case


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

    def test_json_fence_changes_only_semantic_grade_and_keeps_strict_format(self):
        case = CORE_CASES[1]
        body = json.dumps(case.expected)
        for answer, extractor, formatting in ((body, 'strict-json', 'passed'),
                ('```json\n' + body + '\n```', 'whole-json-fence', 'failed'),
                (' \n```JSON\r\n' + body + '\r\n```\n', 'whole-json-fence', 'failed'),
                ('```\n' + body + '\n```', 'whole-json-fence', 'failed')):
            with self.subTest(answer=answer):
                result = grade_case(case, answer, Path('/unused'), {})
                self.assertEqual(result['correctness'], 'passed')
                self.assertEqual(result['formatting'], formatting)
                self.assertEqual(result['details']['semantic_extractor'], extractor)
                self.assertIn('no prose', result['details']['semantic_coverage'])

    def test_json_semantic_extraction_rejects_duplicate_nonfinite_or_ambiguous_answers(self):
        case = CORE_CASES[1]
        body = json.dumps(case.expected)
        invalid = [
            '{"ids":["wrong"],"ids":["R8","V2"],"count":2}',
            '{"ids":["R8","V2"],"count":NaN}',
            '{"ids":["R8","V2"],"count":Infinity}',
            '{"ids":["R8","V2"],"count":-Infinity}',
        ]
        for raw in invalid:
            for answer in (raw, '```json\n' + raw + '\n```'):
                with self.subTest(answer=answer):
                    result = grade_case(case, answer, Path('/unused'), {})
                    self.assertEqual(result['correctness'], 'failed')
                    self.assertEqual(result['formatting'], 'failed')
                    self.assertEqual(result['details']['semantic_extractor'], 'unavailable')
        for answer in ('Here is the answer:\n```json\n' + body + '\n```',
                       '```json\n' + body + '\n```\nThis is correct.',
                       '```json\n{}\n```\n```json\n' + body + '\n```',
                       '{}\n' + body, '```python\n' + body + '\n```'):
            with self.subTest(answer=answer):
                result = grade_case(case, answer, Path('/unused'), {})
                self.assertEqual(result['correctness'], 'failed')
                self.assertEqual(result['formatting'], 'failed')
                self.assertEqual(result['details']['semantic_extractor'], 'unavailable')

    def test_wrong_json_facts_types_and_extra_fields_remain_wrong_in_both_forms(self):
        case = CORE_CASES[1]
        for value in ({'ids': ['R8', 'V2'], 'count': True}, {'ids': ['R8', 'V2'], 'count': 2.0},
                      {'ids': ['R8', 'P3', 'V2'], 'count': 3},
                      {**case.expected, 'extra': 'not requested'}, None, []):
            raw = json.dumps(value)
            for answer, formatting in ((raw, 'passed'), ('```json\n' + raw + '\n```', 'failed')):
                with self.subTest(answer=answer):
                    result = grade_case(case, answer, Path('/unused'), {})
                    self.assertEqual(result['correctness'], 'failed')
                    self.assertEqual(result['formatting'], formatting)

    def test_fenced_evidence_and_retention_still_require_observed_native_work(self):
        for case, observations in ((CORE_CASES[3], {'tools_completed': 2}),
                                   (EXTENDED_CASES[-1], {'durable_compactions': 1})):
            answer = '```json\n' + json.dumps(case.expected) + '\n```'
            with self.subTest(case=case.id):
                missing = {'tools_completed': 0, 'durable_compactions': 0}
                self.assertEqual(grade_case(case, answer, Path('/unused'), missing)['correctness'], 'failed')
                result = grade_case(case, answer, Path('/unused'), observations)
                self.assertEqual(result['correctness'], 'passed')
                self.assertEqual(result['formatting'], 'failed')

    def test_arithmetic_semantics_accept_only_unambiguous_integer_forms(self):
        case = CORE_CASES[2]
        answers = (('92', 'whole-integer', 'passed'), (' 92\n', 'whole-integer', 'failed'),
                   ('+92', 'whole-integer', 'failed'), ('**92**', 'whole-bold-integer', 'failed'),
                   ('126 - 42 = 84. Adding 17 gives 101. Removing 9 gives 92.\n\n**92**',
                    'marked-final-integer-line', 'failed'),
                   ('126 - 42 + 17 - 9 = 92.\nFinal answer: 92', 'marked-final-integer-line', 'failed'),
                   ('126 - 42 + 17 - 9 = 92.\nThe answer is **92**.', 'marked-final-integer-line', 'failed'))
        for answer, extractor, formatting in answers:
            with self.subTest(answer=answer):
                result = grade_case(case, answer, Path('/unused'), {})
                self.assertEqual(result['correctness'], 'passed', result)
                self.assertEqual(result['formatting'], formatting)
                self.assertEqual(result['details']['semantic_extractor'], extractor)

    def test_arithmetic_does_not_search_for_expected_substrings_or_guess_among_claims(self):
        case = CORE_CASES[2]
        for answer in ('192', '92.0', '"92"', 'The original count was 92, the answer is 91.',
                       '126 - 42 + 17 - 9 = 92.', '92 or 91', 'not **92**',
                       '92 is incorrect.\n**92**', 'The answer is not 92.\n**92**',
                       'The answer isn’t 92.\n**92**', 'Could be 92.\n**92**',
                       'Candidates: 91, 92.\n**92**', 'Answer: 91\n**92**',
                       'The answer is 91.0.\n**92**', '**91**\n**92**',
                       '91\n**92**', 'Answer: 91 or 92\n**92**',
                       '```\n91\n```\n**92**', 'Final answer: **92** (or 91)',
                       'Answer: 92\nFinal answer: 91'):
            with self.subTest(answer=answer):
                result = grade_case(case, answer, Path('/unused'), {})
                self.assertEqual(result['correctness'], 'failed', result)
                self.assertEqual(result['formatting'], 'failed')

    def test_semantic_extraction_does_not_weaken_other_exact_or_recovery_cases(self):
        for case in (CORE_CASES[0], CORE_CASES[5], EXTENDED_CASES[0]):
            observed = {'tools_failed': 1, 'tools_completed': 2, 'interrupted': True, 'resumed': True}
            with self.subTest(case=case.id):
                answer = '**' + case.expected + '**'
                result = grade_case(case, answer, Path('/unused'), observed)
                self.assertEqual(result['correctness'], 'failed')
                self.assertEqual(result['formatting'], 'failed')
                self.assertNotIn('semantic_extractor', result['details'])

    def test_semantic_success_cannot_promote_a_format_failure_to_overall_pass(self):
        import test_harness_evaluation as fixture
        from local_harness.config import RuntimeConfig
        from local_harness.harness_evaluation import EvaluationRun
        for case, answer in ((CORE_CASES[1], '```json\n' + json.dumps(CORE_CASES[1].expected) + '\n```'),
                             (CORE_CASES[2], '**92**')):
            with self.subTest(case=case.id), tempfile.TemporaryDirectory() as directory:
                helper = fixture.EvaluationRunnerTests('runTest')
                helper.setUp()
                runner = EvaluationRun(RuntimeConfig(state_dir=str(Path(directory) / 'state')),
                    fixture.report_fixture()['identity'], Path(directory) / 'evaluation',
                    launcher=helper.fixture_launch(answer))
                with patch.dict('sys.modules', {'local_harness.diagnostics': helper.diagnostics_module}):
                    result = runner.case(case)
                self.assertEqual(result['dimensions']['correctness'], 'passed')
                self.assertEqual(result['dimensions']['formatting'], 'failed')
                self.assertEqual(result['status'], 'failed')

    def test_new_suite_version_keeps_old_report_schema_and_reader_compatible(self):
        from local_harness.capability_reports import VERSION, validate_report
        from test_capability_reports import report_fixture
        self.assertEqual(SUITE_VERSION, 5)
        self.assertEqual(VERSION, 1)
        for version in (1, 4):
            old = report_fixture()
            old['suite_version'] = version
            before = json.dumps(old, sort_keys=True)
            self.assertEqual(validate_report(old)['suite_version'], version)
            self.assertEqual(json.dumps(old, sort_keys=True), before)
