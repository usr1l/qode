"""Versioned report validation and freshness, without models or user state."""

from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest

from local_harness.capability_reports import (capability_evidence, read_report, validate_capability_id,
                                             validate_report)


def report_fixture():
    return {'schema': 'qode.capability-report', 'version': 1, 'created_at': '2026-11-11T12:00:00+00:00',
            'suite': 'core', 'surface': 'terminal',
            'identity': {'model_key': 'fixture-key', 'model_instance_id': 'fixture-instance',
                         'runtime_version': '0.2.1-rc.5', 'profile': {'context_tokens': 32768},
                         'load_settings': {'contextLength': 32768}},
            'cases': [{'id': 'instruction-v1', 'capability_id': 'instructions', 'status': 'passed',
                       'dimensions': {key: 'passed' for key in ('correctness', 'formatting', 'permissions', 'completion', 'infrastructure')},
                       'diagnostics': []}]}


class CapabilityReportTests(unittest.TestCase):
    def test_reader_is_bounded_and_validated_result_is_independent(self):
        report = report_fixture()
        result = validate_report(report)
        result['identity']['profile']['context_tokens'] = 99
        self.assertEqual(report['identity']['profile']['context_tokens'], 32768)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'report.json'
            path.write_text(json.dumps(report))
            self.assertEqual(read_report(path), report)
            path.write_text('{"schema":"qode.capability-report","schema":"other"}')
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                read_report(path)
            path.write_bytes(b' ' * (2 * 1024 * 1024 + 1))
            with self.assertRaisesRegex(ValueError, 'size'):
                read_report(path)

    def test_rejects_version_types_duplicate_cases_and_contradictory_pass(self):
        original = report_fixture()
        variants = [
            {**original, 'version': True}, {**original, 'version': 2},
            {**original, 'created_at': '2026-11-11'}, {**original, 'cases': []},
            {**original, 'cases': original['cases'] * 2},
            {**original, 'identity': {'model_key': 'insufficient'}},
        ]
        for key, value in [('correctness', 'failed'), ('completion', 'failed'), ('formatting', 'failed'),
                           ('permissions', 'denied'), ('infrastructure', 'unavailable'),
                           ('formatting', 'not-tested'), ('permissions', 'unavailable')]:
            case = deepcopy(original['cases'][0])
            case['dimensions'][key] = value
            variants.append({**original, 'cases': [case]})
        for report in variants:
            with self.subTest(report=report), self.assertRaises(ValueError):
                validate_report(report)
        for value in ('', 'Bad_ID', '../tools', 'x' * 65, None, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_capability_id(value)
        self.assertEqual(validate_capability_id('evidence-citations'), 'evidence-citations')

    def test_missing_failed_infrastructure_and_freshness_are_distinct(self):
        report = report_fixture()
        now = datetime(2026, 11, 11, 13, tzinfo=timezone.utc)
        self.assertEqual(capability_evidence(report, 'images', now=now)['status'], 'not-tested')
        self.assertEqual(capability_evidence(report, 'instructions', now=now)['status'], 'passed')
        self.assertEqual(capability_evidence(report, 'instructions', now='2027-01-01T00:00:00Z')['status'], 'stale')
        self.assertEqual(capability_evidence(report, 'instructions', now='2026-11-10T00:00:00Z')['status'], 'stale')
        for status in ('failed', 'infrastructure-failure', 'not-tested'):
            changed = deepcopy(report)
            changed['cases'][0]['status'] = status
            changed['cases'][0]['dimensions']['correctness'] = 'not-tested'
            self.assertEqual(capability_evidence(changed, 'instructions', now=now)['status'], status)

    def test_identity_compares_runtime_profile_and_load_not_equivalent_reload_id(self):
        report = report_fixture()
        identity = {**report['identity'], 'model_instance_id': 'equivalent-reload'}
        now = '2026-11-11T13:00:00Z'
        self.assertEqual(capability_evidence(report, 'instructions', identity=identity, now=now)['status'], 'passed')
        self.assertEqual(capability_evidence(report, 'instructions', identity={}, now=now)['status'], 'stale')
        for key, value in [('model_key', 'other'), ('runtime_version', 'other'),
                           ('profile', {'context_tokens': 65536}), ('load_settings', {'contextLength': 65536}),
                           ('runtime_patch_sha256', 'different')]:
            with self.subTest(key=key):
                self.assertEqual(capability_evidence(report, 'instructions', identity={**identity, key: value}, now=now)['status'], 'stale')


if __name__ == '__main__':
    unittest.main()
