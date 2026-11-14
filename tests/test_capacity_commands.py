"""Capacity CLI planning and dispatch never turn into implicit model operations."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import cli


class CapacityCommandTests(unittest.TestCase):
    @staticmethod
    def config(temporary):
        path = Path(temporary) / 'config.json'
        path.write_text(json.dumps({'state_dir': str(Path(temporary) / 'absent-state'),
                                    'model': 'fixture', 'endpoint': 'http://127.0.0.1:9/v1'}))
        return path

    def test_dry_run_is_offline_and_does_not_create_state(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = self.config(temporary)
            original = path.read_bytes()
            output = io.StringIO()
            with patch('local_harness.capacity_evaluation.ModelManager', side_effect=AssertionError('No model probe')), redirect_stdout(output):
                self.assertEqual(cli.main(['harness', 'capacity', '--config', str(path),
                    '--context-tokens', '262144', '--concurrency', '4', '--fill-fraction', '.97']), 0)
            self.assertEqual(path.read_bytes(), original)
            self.assertFalse((Path(temporary) / 'absent-state').exists())
            self.assertIn('262144', output.getvalue())
            self.assertIn('4', output.getvalue())

    def test_explicit_capacity_arguments_reach_the_runner(self):
        with tempfile.TemporaryDirectory() as temporary, patch('local_harness.capacity_evaluation.evaluate_capacity', return_value=7) as run:
            self.assertEqual(cli.main(['harness', 'capacity', '--config', str(self.config(temporary)),
                '--context-tokens', '131072', '--concurrency', '2', '--workload', 'near-full',
                '--output-tokens', '512', '--fill-fraction', '.97', '--execute-live', '--output', 'new.json',
                '--backend-evidence', 'observations.json', '--reasoning-effort', 'off']), 7)
            self.assertEqual(run.call_args.kwargs, {'context_tokens': 131072, 'concurrency': 2,
                'workload': 'near-full', 'output_tokens': 512, 'fill_fraction': .97,
                'execute_live': True, 'output': 'new.json', 'backend_evidence': 'observations.json',
                'reasoning_effort': 'off'})

    def test_capacity_options_cannot_change_other_commands(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = self.config(temporary)
            for args in (['evaluate', '--concurrency', '2'], ['verify', '--context-tokens', '131072'],
                         ['capacity', '--suite', 'core'], ['capacity', '--max-case-requests', '8'],
                         ['verify', '--reasoning-effort', 'off']):
                with self.subTest(args=args), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    self.assertNotEqual(cli.main(['harness', *args, '--config', str(path)]), 0)
