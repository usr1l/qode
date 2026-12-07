"""Verify a missing binding while loading the candidate under the frozen judge's node types."""
import hashlib
from pathlib import Path
import re
import tempfile

from local_harness.programming_checks import _read, check_python
from .fixtures import test_source


_LOADER_ERROR = 'test_solution (unittest.loader._FailedTest) ... ERROR\n'
_MISSING = re.compile(r"^NameError: name '([a-zA-Z_][a-zA-Z_0-9]{0,63})' is not defined$", re.MULTILINE)
_PROBE = '''
import dis


class CandidateImportProbe(unittest.TestCase):
    def test_missing_binding(self):
        try:
            install_tests({'checks': []})
        except NameError as exc:
            self.assertIs(type(exc), NameError)
            self.assertEqual(exc.name, EXPECTED_NAME)
            frame = exc.__traceback__
            while frame.tb_next:
                frame = frame.tb_next
            self.assertEqual(frame.tb_frame.f_code.co_filename, '/workspace/solution.py')
            instruction = next(i for i in dis.get_instructions(frame.tb_frame.f_code) if i.offset == frame.tb_lasti)
            self.assertIn(instruction.opname, ('LOAD_NAME', 'LOAD_GLOBAL'))
            self.assertEqual(instruction.argval, EXPECTED_NAME)
        else:
            self.fail('The candidate imported successfully')
'''


def import_diagnostic(case, candidate, tests, grade):
    output = grade.get('output')
    if (grade.get('status') != 'failed' or grade.get('returncode') != 1 or grade.get('timed_out')
            or grade.get('tests_run') != 1 or not isinstance(output, str) or not output.startswith(_LOADER_ERROR)):
        return None
    names = _MISSING.findall(output)
    if len(names) != 1:
        return None
    name = names[0]
    try:
        source, fixture = _read(candidate), _read(tests)
        if (hashlib.sha256(source).hexdigest() != grade.get('candidate_sha256')
                or hashlib.sha256(fixture).hexdigest() != grade.get('tests_sha256')
                or fixture != test_source(case).encode()):
            return None
        with tempfile.TemporaryDirectory(prefix='qode-import-diagnostic-') as folder:
            path = Path(folder)
            (path/'solution.py').write_bytes(source)
            probe = Path(__file__).with_name('judge.py').read_bytes() + ('\nEXPECTED_NAME = '+repr(name)+'\n'+_PROBE).encode()
            (path/'test_solution.py').write_bytes(probe)
            replay = check_python(path/'solution.py', path/'test_solution.py')
        if (replay.get('status') != 'passed' or replay.get('receipt_valid') is not True
                or replay.get('tests_run') != 1 or replay.get('candidate_sha256') != grade['candidate_sha256']
                or replay.get('tests_sha256') != hashlib.sha256(probe).hexdigest()):
            return None
        return {'kind':'candidate_import_name_error', 'identifier':name,
                'feedback':f"Loading your implementation raised NameError because '{name}' was undefined.",
                'candidate_sha256':grade['candidate_sha256'], 'tests_sha256':grade['tests_sha256'],
                'replay_tests_sha256':replay['tests_sha256'], 'replay_receipt_valid':True}
    except (OSError, ValueError):
        return None
