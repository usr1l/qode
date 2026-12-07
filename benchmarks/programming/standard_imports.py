"""Apply only a diagnosed standard-library import, then grade the resulting source."""
import ast
import hashlib
import io
from pathlib import Path
import re
import tempfile
import tokenize

from local_harness.programming_checks import _read, check_python


SYMBOLS = {
    'typing': 'Any Callable DefaultDict Deque Dict FrozenSet Iterable Iterator List Mapping MutableMapping Optional Sequence Set Tuple TypeVar Union',
    'collections': 'Counter OrderedDict defaultdict deque',
    'functools': 'cache lru_cache reduce',
    'heapq': 'heapify heappop heappush heappushpop heapreplace nlargest nsmallest',
    'bisect': 'bisect_left bisect_right insort_left insort_right',
    'itertools': 'accumulate chain combinations permutations product',
    'math': 'ceil comb factorial floor gcd inf isqrt log2 sqrt',
    'operator': 'itemgetter',
    'string': 'ascii_lowercase ascii_uppercase',
}
IMPORTS = {name: f'from {module} import {name}' for module, names in SYMBOLS.items() for name in names.split()}
IMPORTS.update({module: 'import ' + module for module in SYMBOLS if module != 'bisect'})
# "bisect" can denote either the module or the function and needs the author's intent.


def _insert_import(data, statement):
    encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
    source = data.decode(encoding)
    body = ast.parse(source).body
    lines = source.splitlines(keepends=True)
    offset = 0
    if lines and lines[0].startswith('#!'):
        offset = 1
    for n, line in enumerate(lines[:2]):
        if re.match(r'^[ \t\f]*#.*?coding[:=][ \t]*[-\w.]+',line):
            offset = n+1
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
        offset = max(offset,body[0].end_lineno)
    for node in body:
        if isinstance(node,ast.ImportFrom) and node.module=='__future__':
            offset = max(offset,node.end_lineno)
    newline = '\r\n' if '\r\n' in source else '\n'
    prefix = ''.join(lines[:offset])
    if prefix and not prefix.endswith(('\r','\n')):
        prefix += newline
    return (prefix + statement + newline + ''.join(lines[offset:])).encode(encoding)


def fix_standard_imports(case, candidate, tests, original, diagnose):
    """Return a derived candidate and a separate grade, leaving the learner's file alone."""
    evidence = original.get('import_diagnostic') or original.get('runtime_diagnostic') or {}
    if evidence.get('identifier') not in IMPORTS:
        return None
    added = []
    try:
        data = _read(candidate)
        if hashlib.sha256(data).hexdigest() != original.get('candidate_sha256'):
            return None
        with tempfile.TemporaryDirectory(prefix='qode-checked-imports-') as folder:
            path = Path(folder) / 'solution.py'
            grade = original
            while evidence and evidence.get('replay_receipt_valid') and evidence.get('candidate_sha256') == grade.get('candidate_sha256'):
                statement = IMPORTS.get(evidence.get('identifier'))
                if not statement or statement in added:
                    break
                data = _insert_import(data, statement)
                added.append(statement)
                path.write_bytes(data)
                grade = check_python(path, tests)
                if (grade.get('status') not in ('passed','failed') or grade.get('tests_sha256') != original['tests_sha256']
                        or grade.get('candidate_sha256') != hashlib.sha256(data).hexdigest()):
                    return None
                if grade['status'] == 'passed':
                    if not grade.get('receipt_valid') or grade.get('tests_run') != len(case['checks']):
                        return None
                    break
                diagnostics = diagnose(case,path,tests,grade)
                evidence = diagnostics.get('import_diagnostic') or diagnostics.get('runtime_diagnostic') or {}
            if not added:
                return None
            encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
            result = {'status':grade['status'], 'imports':added, 'original_candidate_sha256':original['candidate_sha256'],
                      'candidate_sha256':grade['candidate_sha256'], 'tests_sha256':grade['tests_sha256'],
                      'tests_run':grade.get('tests_run'), 'receipt_valid':grade.get('receipt_valid')}
            if grade['status'] == 'passed':
                result['source_encoding'] = encoding
                result['source'] = data.decode(encoding)
            return result
    except (OSError, SyntaxError, UnicodeError, ValueError):
        return None
