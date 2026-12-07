"""One bounded counterexample for a failed, identity-verified contract equality check."""
import hashlib
import json
from pathlib import Path
import re
import secrets
import tempfile

from local_harness.programming_checks import _read, check_python

from .counterexample_probe import bounded_value
from .fixtures import test_source
from .import_diagnostics import import_diagnostic
from .standard_imports import fix_standard_imports


_FAILING = re.compile(r'^test_contract_(\d{3}) \(test_solution\.ContractChecks\) \.\.\. (FAIL|ERROR)$', re.MULTILINE)
_MAX_FEEDBACK = 1000


def eligible(case):
    plain = case.get('mode') in (None, 'state') and not case.get('norm')
    unordered = case.get('mode') is None and case.get('norm') == 'sort'
    return (plain or unordered) and not any(case.get(key) for key in ('preserve','tree_args','list_args'))


def _first_failure(grade):
    if (grade.get('status') != 'failed' or grade.get('timed_out') or grade.get('returncode') != 1
            or not isinstance(grade.get('output'), str)):
        return None
    return _FAILING.search(grade['output'])


def feedback_text(grade, evidence=None):
    """Keep judge source and other fixture answers out of opt-in model feedback."""
    if evidence and evidence.get('kind') == 'candidate_import_name_error':
        return evidence['feedback']
    failure = _first_failure(grade)
    if failure:
        summary = 'Independent check test_contract_' + failure[1] + ' failed.'
    elif grade.get('reason') in ('missing Python block', 'ambiguous implementations without a unique primary label',
                                 'solution.py was not produced'):
        summary = 'Independent checks could not run: ' + grade['reason'] + '.'
    else:
        summary = 'Independent contract checks did not pass.'
    return summary + ('\n' + evidence['feedback'] if evidence else '')


def _same_primary_assertion(output, name, assertion):
    header = '\nFAIL: ' + name + ' (test_solution.ContractChecks)\n'
    if output.count(header) != 1 or not isinstance(assertion, str) or not assertion:
        return False
    group = output.split(header, 1)[1].split('\n' + '=' * 70 + '\n', 1)[0]
    group = group.split('\n' + '-' * 70 + '\nRan ', 1)[0].rstrip()
    return group.endswith('\nAssertionError: ' + assertion.rstrip())


def _call(name, args):
    if not name.isidentifier():
        raise ValueError('Invalid contract method')
    return name + '(' + ', '.join(json.dumps(value, ensure_ascii=True) for value in bounded_value(args)) + ')'


def _example(case, case_index, mismatch):
    args, expected = case['checks'][case_index]
    index = mismatch['index']
    if type(index) is not int or index < 0:
        return None
    actual = bounded_value(mismatch['actual'])
    if case.get('mode') == 'state':
        if index >= len(expected) or index >= 12:
            return None
        method, params, wanted = expected[index]
        if mismatch['method'] != method:
            return None
        prefix = [_call(case['method'], args)]
        prefix.extend(_call(op, values) for op, values, _ in expected[:index+1])
        subject = 'Reproduced failing operation prefix: ' + '; '.join(prefix) + '. The final ' + _call(method, params)
    else:
        if index != 0 or mismatch['method'] is not None:
            return None
        wanted = expected
        subject = 'Reproduced failing input: ' + _call(case['method'], args)
    wanted = bounded_value(wanted)
    if case.get('norm') == 'sort':
        # The frozen comparator sorts the outer sequence and preserves multiplicity.
        wanted = sorted(wanted)
        label = ' produced this result after sorting: '
    else:
        label = ' returned '
    if mismatch['expected'] != wanted or actual == wanted:
        return None
    text = subject + label + json.dumps(actual, ensure_ascii=True) + '. Expected ' + json.dumps(wanted, ensure_ascii=True) + '.'
    if len(text) > _MAX_FEEDBACK:
        return None
    return {'feedback':text, 'expected':wanted, 'actual':actual, 'operation_index':index if case.get('mode')=='state' else None}


def _verified_replay(case, candidate, tests, grade, name, probe_file):
    try:
        candidate_bytes, tests_bytes = _read(candidate), _read(tests)
        if (hashlib.sha256(candidate_bytes).hexdigest() != grade.get('candidate_sha256') or hashlib.sha256(tests_bytes).hexdigest() != grade.get('tests_sha256')
                or tests_bytes != test_source(case).encode()):
            return None
        marker = 'QODE_COUNTEREXAMPLE_' + secrets.token_hex(16) + ':'
        header = '\n_FROZEN_CHECK = ContractChecks.' + name + '\ndel ContractChecks\n_WITNESS_MARKER = ' + repr(marker) + '\n'
        probe = Path(__file__).with_name(probe_file).read_bytes()
        with tempfile.TemporaryDirectory(prefix='qode-counterexample-') as folder:
            path = Path(folder)
            (path/'solution.py').write_bytes(candidate_bytes)
            (path/'test_solution.py').write_bytes(tests_bytes + header.encode() + probe)
            replay = check_python(path/'solution.py', path/'test_solution.py')
        if (replay['status'] != 'passed' or replay.get('receipt_valid') is not True or replay.get('tests_run') != 1
                or replay.get('candidate_sha256') != grade['candidate_sha256']
                or replay.get('tests_sha256') != hashlib.sha256(tests_bytes + header.encode() + probe).hexdigest()):
            return None
        witnesses = [line[len(marker):] for line in replay['output'].splitlines() if line.startswith(marker)]
        if len(witnesses) != 1 or len(witnesses[0]) > 2048:
            return None
        detail = json.loads(witnesses[0])
        proof = dict(test=name, candidate_sha256=grade['candidate_sha256'], tests_sha256=grade['tests_sha256'],
                     probe_sha256=hashlib.sha256(probe).hexdigest(), replay_marker=marker,
                     replay_tests_sha256=replay['tests_sha256'], replay_receipt_valid=True)
        return detail, proof
    except (OSError, ValueError, TypeError, KeyError, IndexError, RecursionError):
        return None


def _signed(result, proof):
    result.update(proof)
    payload = json.dumps(result, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode()
    result['evidence_sha256'] = hashlib.sha256(payload).hexdigest()
    return result


def counterexample(case, candidate, tests, grade):
    """Reproduce the first reported failure only, never executing the candidate on the host."""
    failure = _first_failure(grade)
    if not failure or failure[2] != 'FAIL' or not eligible(case) or grade.get('tests_run') != len(case['checks']):
        return None
    case_index = int(failure[1])
    if case_index >= len(case['checks']):
        return None
    name = 'test_contract_' + failure[1]
    replay = _verified_replay(case, candidate, tests, grade, name, 'counterexample_probe.py')
    if replay is None:
        return None
    detail, proof = replay
    try:
        if not _same_primary_assertion(grade['output'], name, detail['assertion']):
            return None
        result = _example(case, case_index, detail)
        return _signed(result, proof) if result else None
    except (TypeError, KeyError, IndexError, ValueError, RecursionError):
        return None


def runtime_diagnostic(case, candidate, tests, grade):
    failure = _first_failure(grade)
    if not failure or failure[2] != 'ERROR' or grade.get('tests_run') != len(case['checks']):
        return None
    index = int(failure[1])
    if index >= len(case['checks']):
        return None
    name = 'test_contract_' + failure[1]
    header = '\nERROR: ' + name + ' (test_solution.ContractChecks)\n'
    output = grade['output']
    if output.count(header) != 1:
        return None
    error_group = output.split(header, 1)[1].split('\n' + '=' * 70 + '\n', 1)[0]
    frames = re.findall(r'^  File "([^"\n]+)", line (\d+), in [^\n]+$', error_group, re.M)
    if not frames or frames[-1][0] != '/workspace/solution.py':
        return None
    final_line = error_group.split('\n' + '-' * 70 + '\nRan ', 1)[0].rstrip().splitlines()[-1]
    error_name = final_line.partition(':')[0]
    if error_name not in ('AttributeError','IndexError','KeyError','NameError','TypeError','ValueError','ZeroDivisionError'):
        return None
    if case.get('mode') == 'state' and error_name != 'NameError':
        return None
    try:
        args = bounded_value(case['checks'][index][0])
        encoded = json.dumps(args, ensure_ascii=True, separators=(',', ':'))
        if len(encoded) > 600:
            return None
    except (TypeError, ValueError, RecursionError):
        return None
    replay = _verified_replay(case, candidate, tests, grade, name, 'runtime_error_probe.py')
    if replay is None:
        return None
    detail, proof = replay
    line = int(frames[-1][1])
    if not isinstance(detail, dict) or detail.get('type') != error_name or detail.get('line') != line:
        return None
    text = f'Reproduced {error_name} at line {line} of your submitted Python code.'
    attr = detail.get('none_attribute')
    if (error_name == 'AttributeError' and isinstance(attr, str) and attr.isascii()
            and attr.isidentifier() and len(attr) <= 64
            and final_line == f"AttributeError: 'NoneType' object has no attribute '{attr}'"):
        text += f' The code accessed .{attr} on None.'
    result = {'kind':'candidate_runtime_error','exception':error_name,'line':line}
    if error_name == 'NameError':
        identifier = detail.get('identifier')
        if (not isinstance(identifier, str) or not identifier.isascii() or not identifier.isidentifier()
                or len(identifier)>64 or final_line != f"NameError: name '{identifier}' is not defined"):
            return None
        result['identifier'] = identifier
        text += f" The name '{identifier}' was undefined."
    if case.get('mode') != 'state':
        result['arguments'] = args
        text += ' Input arguments in contract notation: ' + encoded + '.'
    result['feedback'] = text
    return _signed(result, proof)


def linked_result_diagnostic(case, candidate, tests, grade):
    failure = _first_failure(grade)
    if (not failure or failure[2] != 'FAIL' or case.get('mode') not in ('list','list_mutate')
            or grade.get('tests_run') != len(case['checks'])):
        return None
    index = int(failure[1])
    if index >= len(case['checks']):
        return None
    args, expected = case['checks'][index]
    try:
        wanted = bounded_value(expected)
        call = _call(case['method'], args)
    except (ValueError, TypeError, RecursionError):
        return None
    name = 'test_contract_' + failure[1]
    replay = _verified_replay(case, candidate, tests, grade, name, 'linked_result_probe.py')
    if replay is None:
        return None
    detail, proof = replay
    try:
        values = bounded_value(detail['values'])
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(values, list) or values == wanted:
        return None
    msg = f'Reproduced {call}. Reachable node values after the call were {values}. Expected {wanted}.'
    if len(msg) > _MAX_FEEDBACK:
        return None
    return _signed({'kind':'linked_result','feedback':msg,'actual':values,'expected':wanted}, proof)


def order_diagnostic(case, candidate, tests, grade):
    failure = _first_failure(grade)
    if (case.get('norm') != 'alien' or not failure or failure[2] != 'FAIL'
            or grade.get('tests_run') != len(case['checks'])):
        return None
    index = int(failure[1])
    if index >= len(case['checks']):
        return None
    args, valid_order_exists = case['checks'][index]
    try:
        call = _call(case['method'], args)
    except (TypeError, ValueError, RecursionError):
        return None
    replay = _verified_replay(case,candidate,tests,grade,'test_contract_'+failure[1],'order_result_probe.py')
    if replay is None:
        return None
    detail, proof = replay
    actual = detail.get('actual')
    if not isinstance(actual,str) or len(actual)>96:
        return None
    if valid_order_exists:
        requirement = 'a valid order containing each of ' + json.dumps(sorted(set(''.join(args[0])))) + ' exactly once'
    else:
        requirement = 'an empty string for contradictory input'
    text = f'Reproduced {call}. Returned {json.dumps(actual)}. Expected {requirement}.'
    if len(text)>_MAX_FEEDBACK:
        return None
    return _signed({'kind':'order_property','feedback':text,'actual':actual},proof)


def failure_evidence(case, candidate, tests, grade):
    equality = counterexample(case, candidate, tests, grade)
    evidence = {'counterexample': equality}
    if equality is None:
        for key, diagnose in (('import_diagnostic', import_diagnostic),
                              ('runtime_diagnostic', runtime_diagnostic),
                              ('linked_result_diagnostic', linked_result_diagnostic),
                              ('order_diagnostic', order_diagnostic)):
            result = diagnose(case, candidate, tests, grade)
            if result:
                evidence[key] = result
                break
    return evidence


def repair_evidence(result):
    return (result.get('counterexample') or result.get('import_diagnostic') or result.get('runtime_diagnostic')
            or result.get('linked_result_diagnostic') or result.get('order_diagnostic'))


def check_contract_case(candidate, case, **check_options):
    """Use a known frozen test file when a tutor does not have a local unittest file."""
    with tempfile.TemporaryDirectory(prefix='qode-contract-check-') as folder:
        tests = Path(folder)/'test_solution.py'
        tests.write_text(test_source(case))
        grade = check_python(candidate, tests, **check_options)
        if grade['status'] == 'failed':
            grade.update(failure_evidence(case, candidate, tests, grade))
            grade['failure_summary'] = feedback_text(grade, repair_evidence(grade))
            repaired = fix_standard_imports(case, candidate, tests, grade, failure_evidence)
            if repaired:
                grade['standard_import_repair'] = repaired
        grade.pop('output', None)
    grade['contract_case'] = case['number']
    return grade
