"""Explicit list/check dispatch keeps skill discovery read-only."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import cli
from local_harness.skill_preflight import evaluate_skill_list


class SkillCommandTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        self.config = Path(temporary.name) / 'config.json'
        self.config.write_text(json.dumps({'state_dir': str(Path(temporary.name) / 'state'),
                                           'model': 'fixture', 'endpoint': 'http://127.0.0.1:9/v1'}))
        self.result = evaluate_skill_list({'skills': [{'name': 'example', 'description': 'Example skill'}],
            'discovered_count': 1, 'complete': True, 'truncated': False})

    def test_filesystem_list_is_separate_from_check(self):
        output = io.StringIO()
        with patch('local_harness.skill_preflight.list_skills', return_value=self.result) as listing, \
                patch('local_harness.skill_preflight.check_skill', side_effect=AssertionError('No prerequisite check')), redirect_stdout(output):
            self.assertEqual(cli.main(['skills', 'list', '--config', str(self.config), '--json']), 0)
        listing.assert_called_once()
        self.assertEqual(json.loads(output.getvalue())['skills'][0]['prerequisites'], 'unchecked')

    def test_session_list_uses_read_only_native_operation(self):
        with patch('local_harness.terminal_control.native_control_request', return_value={'result': self.result}) as native, \
                patch('local_harness.skill_preflight.list_skills', side_effect=AssertionError('No offline substitution')), redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['skills', 'list', '--session', 'session-fixture', '--config', str(self.config)]), 0)
        self.assertEqual(native.call_args.kwargs['operation'], 'skill-list')
        self.assertIsNone(native.call_args.kwargs['skill_name'])

    def test_name_and_report_belong_only_to_explicit_check(self):
        for arguments in (['list', 'example'], ['list', '--report', 'never-read.json'], ['check']):
            with self.subTest(arguments=arguments), redirect_stdout(io.StringIO()), \
                    patch('local_harness.skill_preflight.list_skills') as listing, patch('local_harness.skill_preflight.check_skill') as check:
                self.assertNotEqual(cli.main(['skills', *arguments, '--config', str(self.config)]), 0)
                listing.assert_not_called(); check.assert_not_called()
