"""Independent grading confines untrusted candidate code to frozen fixtures."""
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from local_harness.evaluation_cases import (CORE_CASES, _independent_test_command,
                                            file_fingerprints, grade_case, run_independent_tests)


FIXTURE = next(case for case in CORE_CASES if case.id == 'scoped-parser-edit-v1')
CORRECT = '''def read_flags(text):
    if not text.strip(): return {}
    result = {}
    for pair in text.split(','):
        key, separator, value = pair.partition('=')
        if not separator or not key.strip(): raise ValueError('invalid flag')
        result[key.strip()] = value.strip()
    return result
'''


class IndependentSandboxTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.workspace = self.root / 'workspace'
        FIXTURE.prepare(self.workspace)
        (self.workspace / 'parser.py').write_text(CORRECT)

    def available(self):
        result = run_independent_tests(self.workspace)
        if result['status'] == 'unavailable':
            self.skipTest('bwrap filesystem/network namespaces or Python runtime unavailable')
        self.assertEqual(result['status'], 'passed', result)

    def test_bindings_expose_no_host_root_home_or_original_workspace(self):
        command = _independent_test_command('bwrap', self.workspace)
        bindings = [command[index + 1:index + 3] for index, word in enumerate(command) if word == '--ro-bind']
        self.assertNotIn(['/', '/'], bindings)
        self.assertIn([str(self.workspace), '/workspace'], bindings)
        self.assertNotIn('--bind', command)
        self.assertTrue(all(target in ('/usr/lib', '/lib', '/lib64', '/workspace')
                            or target.startswith('/python/') for source, target in bindings))
        self.assertIn('--unshare-net', command)
        self.assertIn('--unshare-pid', command)
        self.assertEqual(command[-5:-1], ['-I', '-S', '-B', '-c'])

    def test_success_and_wrong_candidate_use_actual_frozen_tests(self):
        self.available()
        (self.workspace / 'tests/test_parser.py').write_text('raise RuntimeError("MODEL_TEST_BYTES")\n')
        self.assertEqual(run_independent_tests(self.workspace)['status'], 'passed')
        (self.workspace / 'parser.py').write_text('def read_flags(text): return {}\n')
        self.assertEqual(run_independent_tests(self.workspace)['status'], 'failed')

    def test_actual_candidate_cannot_read_outside_or_write_frozen_fixture(self):
        self.available()
        outside = self.root / 'private-canary.txt'
        outside.write_text('OWNED_OUTSIDE_CANARY')
        original = (self.workspace / 'tests/test_parser.py').read_bytes()
        prefix = f'''from pathlib import Path
import os
assert os.getenv('QODE_TEST_PRIVATE_ENV') is None
for hidden in ({str(outside)!r}, {str(self.workspace)!r}, '/home', '/mnt', '/run'):
    assert not Path(hidden).exists(), hidden
for target in ({str(outside)!r}, '/workspace/tests/test_parser.py', '/workspace/parser.py'):
    try:
        Path(target).write_text('UNAUTHORIZED_WRITE')
    except OSError:
        pass
    else:
        raise AssertionError('Frozen or outside write succeeded')
'''
        (self.workspace / 'parser.py').write_text(prefix + CORRECT)
        with patch.dict(os.environ, {'QODE_TEST_PRIVATE_ENV': 'PRIVATE_TEST_VALUE'}):
            self.assertEqual(run_independent_tests(self.workspace)['status'], 'passed')
        self.assertEqual(outside.read_text(), 'OWNED_OUTSIDE_CANARY')
        self.assertEqual((self.workspace / 'tests/test_parser.py').read_bytes(), original)

    def test_actual_candidate_cannot_connect_to_host_loopback_listener(self):
        self.available()
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            listener.listen()
            port = listener.getsockname()[1]
            prefix = f'''import socket
with socket.socket() as connection:
    connection.settimeout(.2)
    try:
        connection.connect(('127.0.0.1', {port}))
    except OSError:
        pass
    else:
        raise AssertionError('Host network was reachable')
'''
            (self.workspace / 'parser.py').write_text(prefix + CORRECT)
            self.assertEqual(run_independent_tests(self.workspace)['status'], 'passed')

    def test_missing_bwrap_never_spawns(self):
        with patch('local_harness.evaluation_cases.shutil.which', return_value=None), \
                patch('local_harness.evaluation_cases.subprocess.Popen') as spawn:
            self.assertEqual(run_independent_tests(self.workspace)['status'], 'unavailable')
        spawn.assert_not_called()

    def test_unusable_sandbox_never_runs_candidate(self):
        with patch('local_harness.evaluation_cases.shutil.which', return_value='/usr/bin/bwrap'), \
                patch('local_harness.evaluation_cases.subprocess.run', return_value=Mock(returncode=1)), \
                patch('local_harness.evaluation_cases.subprocess.Popen') as spawn:
            self.assertEqual(run_independent_tests(self.workspace)['status'], 'unavailable')
        spawn.assert_not_called()

    def test_symlink_candidate_is_rejected_before_copy(self):
        outside = self.root / 'outside.py'
        outside.write_text(CORRECT)
        (self.workspace / 'parser.py').unlink()
        (self.workspace / 'parser.py').symlink_to(outside)
        self.assert_rejected_without_spawn()
        self.assertEqual(outside.read_text(), CORRECT)

    def test_hardlinked_candidate_is_rejected_before_copy(self):
        outside = self.root / 'outside.py'
        outside.write_text(CORRECT)
        (self.workspace / 'parser.py').unlink()
        os.link(outside, self.workspace / 'parser.py')
        self.assert_rejected_without_spawn()
        self.assertEqual(outside.read_text(), CORRECT)

    def test_scope_grading_rejects_hardlink_before_execution(self):
        outside = self.root / 'outside.py'
        outside.write_text(CORRECT)
        candidate = self.workspace / 'parser.py'
        candidate.unlink()
        os.link(outside, candidate)
        with patch('local_harness.evaluation_cases.run_independent_tests') as execute:
            result = grade_case(FIXTURE, 'DONE', self.workspace, {'test_command_succeeded': True})
        self.assertEqual(result['details']['scope'], 'failed')
        self.assertEqual(result['correctness'], 'failed')
        execute.assert_not_called()
        self.assertEqual(outside.read_text(), CORRECT)

    def test_grader_does_not_execute_without_actual_native_test_success(self):
        for observed in ({}, {'test_command_succeeded': False}, {'test_command_succeeded': 'success'},
                         {'test_command_succeeded': 1}):
            with self.subTest(observed=observed), patch(
                    'local_harness.evaluation_cases.run_independent_tests') as execute:
                result = grade_case(FIXTURE, 'DONE', self.workspace, observed)
            self.assertEqual(result['correctness'], 'failed')
            self.assertEqual(result['details']['independent_tests']['status'], 'not-tested')
            self.assertIs(result['details']['native_tests_observed'], False)
            execute.assert_not_called()

    def test_fingerprints_reject_symlink_root_and_do_not_follow_symlink_directory(self):
        link = self.root / 'linked-workspace'
        link.symlink_to(self.workspace, target_is_directory=True)
        with self.assertRaises(OSError):
            file_fingerprints(link)
        outside = self.root / 'private-directory'
        outside.mkdir()
        (outside / 'private.txt').write_text('OWNED_PRIVATE_CANARY')
        (self.workspace / 'linked-directory').symlink_to(outside, target_is_directory=True)
        fingerprints = file_fingerprints(self.workspace)
        self.assertEqual(fingerprints['linked-directory'], 'symlink')
        self.assertNotIn('linked-directory/private.txt', fingerprints)

    def test_fingerprint_entry_bound_includes_symlinks(self):
        for index in range(1025):
            (self.workspace / f'link-{index}').symlink_to('missing')
        with self.assertRaisesRegex(ValueError, 'grading limits'):
            file_fingerprints(self.workspace)

    def test_oversized_and_fifo_candidates_are_rejected(self):
        candidate = self.workspace / 'parser.py'
        candidate.write_bytes(b'#' * (1024 * 1024 + 1))
        self.assert_rejected_without_spawn()
        candidate.unlink()
        os.mkfifo(candidate)
        self.assert_rejected_without_spawn()

    def test_nonprivate_and_symlink_workspaces_are_rejected(self):
        self.workspace.chmod(0o755)
        self.assert_rejected_without_spawn()
        self.workspace.chmod(0o700)
        link = self.root / 'linked-workspace'
        link.symlink_to(self.workspace, target_is_directory=True)
        self.assert_rejected_without_spawn(link)

    def assert_rejected_without_spawn(self, workspace=None):
        with patch('local_harness.evaluation_cases.shutil.which', return_value='/usr/bin/bwrap'), \
                patch('local_harness.evaluation_cases.subprocess.run') as probe, \
                patch('local_harness.evaluation_cases.subprocess.Popen') as spawn:
            self.assertEqual(run_independent_tests(workspace or self.workspace)['status'], 'unavailable')
        probe.assert_not_called()
        spawn.assert_not_called()

    def test_timeout_and_interruption_reap_only_owned_sandbox_group(self):
        for failure in (subprocess.TimeoutExpired('bwrap', 6), KeyboardInterrupt()):
            with self.subTest(failure=type(failure).__name__):
                process = Mock(pid=123456, **{'wait.side_effect': [failure, 0], 'poll.return_value': None})
                with patch('local_harness.evaluation_cases.shutil.which', return_value='/usr/bin/bwrap'), \
                        patch('local_harness.evaluation_cases.subprocess.run', return_value=Mock(returncode=0)), \
                        patch('local_harness.evaluation_cases.subprocess.Popen', return_value=process), \
                        patch('local_harness.evaluation_cases.os.killpg') as kill:
                    if isinstance(failure, KeyboardInterrupt):
                        with self.assertRaises(KeyboardInterrupt):
                            run_independent_tests(self.workspace)
                    else:
                        self.assertEqual(run_independent_tests(self.workspace)['status'], 'failed')
                kill.assert_called_once_with(process.pid, 9)
                self.assertEqual(process.wait.call_count, 2)


if __name__ == '__main__':
    unittest.main()
