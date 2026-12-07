import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from local_harness.programming_checks import check_python


class ProgrammingChecksTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.candidate = self.root / 'candidate.py'
        self.tests = self.root / 'checks.py'
        self.candidate.write_text('def add(a,b): return a+b\n')
        self.tests.write_text('import unittest,solution\nclass Checks(unittest.TestCase):\n'
                              ' def test_add(self): self.assertEqual(solution.add(2,3),5)\n')

    def check(self, **options):
        result = check_python(self.candidate, self.tests, **options)
        if result['status'] == 'unavailable':
            self.skipTest('bubblewrap is unavailable in this environment')
        return result

    def test_correct_wrong_and_early_exit(self):
        self.assertEqual(self.check()['status'], 'passed')
        self.candidate.write_text('def add(a,b): return a-b\n')
        self.assertEqual(self.check()['status'], 'failed')
        self.candidate.write_text('import os;os._exit(0)\n')
        self.assertEqual(self.check()['status'], 'failed')

    def test_empty_or_skipped_suites_do_not_pass(self):
        self.tests.write_text('import unittest\n')
        self.assertEqual(self.check()['status'], 'failed')
        self.tests.write_text('import unittest\nclass Checks(unittest.TestCase):\n'
                             ' @unittest.skip("not executed")\n def test_skip(self): pass\n')
        self.assertEqual(self.check()['status'], 'failed')

    def test_symlinks_are_not_executed(self):
        target = self.root / 'link.py'
        target.symlink_to(self.candidate)
        self.assertEqual(check_python(target, self.tests)['status'], 'unavailable')

    def test_no_host_file_network_or_writable_workspace(self):
        secret = self.root / 'host-only.txt'
        secret.write_text('not exposed')
        self.candidate.write_text('')
        self.tests.write_text('import unittest,socket,pathlib\nclass Checks(unittest.TestCase):\n'
            ' def test_host(self): self.assertFalse(pathlib.Path('+repr(str(secret))+').exists())\n'
            ' def test_write(self):\n'
            '  with self.assertRaises(OSError): pathlib.Path("solution.py").write_text("changed")\n'
            ' def test_network(self):\n'
            '  with socket.socket() as s:\n'
            '   s.settimeout(0.2)\n'
            '   with self.assertRaises(OSError): s.connect(("1.1.1.1",443))\n')
        self.assertEqual(self.check()['status'], 'passed')

    def test_optional_trace_corresponds_to_executed_candidate(self):
        self.candidate.write_text('def add(a, b):\n    total = a + b\n    return total\n')
        result = self.check(trace_variables=['a', 'total'])
        self.assertEqual(result['status'], 'passed')
        events = result['trace']['events']
        self.assertEqual([(e['when'], e['line']) for e in events],
                         [('before_line', 2), ('before_line', 3), ('return', 3)])
        self.assertEqual(events[0]['locals'], {'a': '2'})
        self.assertEqual(events[1]['locals'], {'a': '2', 'total': '5'})
        self.assertEqual(events[-1]['value'], '5')
        self.assertFalse(result['trace']['truncated'])
        brief = self.check(trace_variables=[], trace_limit=1)
        self.assertEqual(len(brief['trace']['events']), 1)
        self.assertTrue(brief['trace']['truncated'])
        self.assertNotIn('trace', self.check())

    def test_trace_keeps_failures_and_does_not_call_object_repr(self):
        self.candidate.write_text('class Opaque:\n    def __repr__(self): raise RuntimeError()\n'
                                  'def add(a, b):\n    example = Opaque()\n    raise ValueError()\n')
        result = self.check(trace_variables=['example'])
        self.assertEqual(result['status'], 'failed')
        records = result['trace']['events']
        self.assertEqual(records[-1]['when'], 'exception_exit')
        self.assertEqual(records[-1]['locals']['example'], '<object>')
        self.assertNotIn('value', records[-1])

    def test_trace_distinguishes_finally_unwinding_and_generator_yields(self):
        self.candidate.write_text('def items():\n    yield 3\n'
                                  'def add(a,b):\n    try:\n        next(items())\n        raise ValueError()\n'
                                  '    finally:\n        done = True\n')
        result = self.check(trace_variables=[])
        events = result['trace']['events']
        self.assertTrue(any(e['function'] == 'items' and e['when'] == 'suspend' for e in events))
        self.assertEqual(events[-1]['when'], 'exception_exit')

    def test_invalid_trace_options_rejected_without_running_candidate(self):
        with self.assertRaises(ValueError):
            self.check(trace_variables=['a.b'])
        with self.assertRaises(ValueError):
            self.check(trace_variables=[], trace_limit=1000000)

    def test_missing_sandbox_fails_closed(self):
        with patch('local_harness.programming_checks.shutil.which', return_value=None):
            self.assertEqual(check_python(self.candidate, self.tests)['status'], 'unavailable')


if __name__ == '__main__':
    unittest.main()
