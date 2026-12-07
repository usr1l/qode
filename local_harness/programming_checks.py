"""Bounded independent execution for programming exercises, never on the host."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import subprocess
import tempfile

from .evaluation_cases import _bounded_evaluation_read
from .python_sandbox import python_command

PREFIX = 'QODE_PROGRAMMING_COMPLETION:'
OUTPUT_LIMIT = 65536


def _read(path):
    path = Path(path).absolute()
    parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        return _bounded_evaluation_read(parent, path.name)
    finally:
        os.close(parent)


def _limits():
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (8, 8))
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024,) * 2)
    resource.setrlimit(resource.RLIMIT_FSIZE, (OUTPUT_LIMIT,) * 2)


def check_python(candidate, tests, *, trace_variables=None, trace_limit=32):
    """Freeze owned regular files, then run positive-count unittest checks.

    Candidate and test code share a Python interpreter. This is not a security
    boundary against deliberate unittest manipulation; the OS sandbox protects
    host files and networking. A nonce receipt rejects accidental early exits.
    """
    if trace_variables is not None:
        if (not isinstance(trace_variables, (list, tuple)) or len(trace_variables) > 4
                or any(not isinstance(name, str) or not name.isidentifier() or len(name) > 64 for name in trace_variables)
                or type(trace_limit) is not int or not 1 <= trace_limit <= 40):
            raise ValueError('Select up to four local variable names and a trace limit from 1 through 40')
    bwrap = shutil.which('bwrap')
    if not bwrap:
        return {'status': 'unavailable', 'reason': 'bubblewrap is not installed'}
    try:
        candidate_bytes, test_bytes = _read(candidate), _read(tests)
        with tempfile.TemporaryDirectory(prefix='qode-programming-') as temporary:
            snapshot = Path(temporary) / 'workspace'
            snapshot.mkdir(mode=0o700)
            (snapshot / 'solution.py').write_bytes(candidate_bytes)
            (snapshot / 'test_solution.py').write_bytes(test_bytes)
            nonce = secrets.token_hex(16)
            trace_setup = trace_stop = trace_field = ''
            if trace_variables is not None:
                tracer = Path(__file__).with_name('programming_trace.py')
                (snapshot / 'qode_trace.py').write_bytes(tracer.read_bytes())
                trace_setup = ('from qode_trace import LineTrace; '
                               f'tracer=LineTrace({list(trace_variables)!r},{trace_limit}); sys.settrace(tracer.observe); ')
                trace_stop = 'sys.settrace(None); '
                trace_field = ", 'trace':tracer.report()"
            source = (
                "import json,sys,unittest; sys.path.insert(0,'.'); "
                "suite=unittest.defaultTestLoader.discover('.',pattern='test_solution.py'); "
                + trace_setup + "result=unittest.TextTestRunner(verbosity=2).run(suite); " + trace_stop +
                "passed=result.wasSuccessful() and result.testsRun>0 and not result.skipped; "
                "print('\\n'+" + repr(PREFIX) + "+json.dumps({"
                "'nonce':" + repr(nonce) + ", 'tests_run':result.testsRun, "
                "'successful':passed, 'skipped':len(result.skipped)" + trace_field + "}),flush=True); "
                "sys.exit(0 if passed else 1)"
            )
            command = python_command(bwrap, snapshot, source)
            environment = {'PATH': os.defpath, 'LD_LIBRARY_PATH': '/python/lib'}
            probe = subprocess.run(command[:-1] + ['pass'], stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   env=environment, timeout=3)
            if probe.returncode:
                return {'status': 'unavailable', 'reason': 'sandbox startup failed'}
            with tempfile.TemporaryFile() as output:
                process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=output,
                                           stderr=subprocess.STDOUT, env=environment,
                                           cwd=temporary, start_new_session=True, preexec_fn=_limits)
                timed_out = False
                try:
                    code = process.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    code = None
                finally:
                    if process.poll() is None:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait()
                output.seek(0)
                data = output.read(OUTPUT_LIMIT + 1)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return {'status': 'unavailable', 'reason': type(exc).__name__}
    text = data.decode('utf-8', errors='replace')
    receipts = [line[len(PREFIX):] for line in text.splitlines() if line.startswith(PREFIX)]
    receipt = None
    if len(receipts) == 1 and len(data) <= OUTPUT_LIMIT:
        try:
            receipt = json.loads(receipts[0])
        except (ValueError, RecursionError):
            pass
    fields = {'nonce', 'tests_run', 'successful', 'skipped'}
    if trace_variables is not None:
        fields.add('trace')
    valid = (isinstance(receipt, dict) and set(receipt) == fields
             and receipt['nonce'] == nonce and type(receipt['tests_run']) is int
             and receipt['tests_run'] > 0 and receipt['successful'] is True
             and type(receipt['skipped']) is int and receipt['skipped'] == 0)
    result = {'status': 'passed' if code == 0 and valid and not timed_out else 'failed',
            'returncode': code, 'timed_out': timed_out,
            'tests_run': receipt.get('tests_run') if isinstance(receipt, dict) else None,
            'receipt_valid': valid,
            'candidate_sha256': hashlib.sha256(candidate_bytes).hexdigest(),
            'tests_sha256': hashlib.sha256(test_bytes).hexdigest(),
            'output': '\n'.join(line for line in text.splitlines() if not line.startswith(PREFIX))}
    if trace_variables is not None and isinstance(receipt, dict) and receipt.get('nonce') == nonce:
        result['trace'] = receipt.get('trace')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', required=True)
    parser.add_argument('--tests', required=True)
    parser.add_argument('--trace', action='store_true', help='Record executed solution lines during the supplied tests')
    parser.add_argument('--watch', action='append', default=[], metavar='LOCAL', help='Include a selected local (up to four)')
    parser.add_argument('--trace-limit', type=int, default=32, help='Maximum line and return events, 1 through 40')
    args = parser.parse_args()
    try:
        result = check_python(args.candidate, args.tests, trace_variables=args.watch if args.trace or args.watch else None,
                              trace_limit=args.trace_limit)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return {'passed': 0, 'failed': 1, 'unavailable': 2}[result['status']]
