"""Portable synthetic tasks and independent graders for explicit model trials.

The fixture registry contains no model runner. Callers keep native execution,
permissions, sessions and cancellation. Pass only final visible assistant text to
``grade``. These finite checks establish fixture correctness, not general quality.
Repair grading executes the candidate Python files in a bounded child process;
use a disposable, synthetic workspace exactly as for native coding tests.
"""

from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
import sys


@dataclass(frozen=True)
class Fixture:
    name: str
    prompt: str
    expected: object = None
    files: tuple = ()
    check: str = "exact"
    held_out: bool = False

    def prepare(self, workspace):
        root = Path(workspace)
        root.mkdir(parents=True, exist_ok=True)
        for relative, content in self.files:
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding='utf-8')

    def grade(self, text, workspace):
        if self.check == 'exact':
            passed = text.strip() == self.expected
        elif self.check == 'json':
            try:
                passed = json.dumps(json.loads(text.strip()), sort_keys=True) == json.dumps(self.expected, sort_keys=True)
            except (ValueError, TypeError):
                passed = False
        elif self.check == 'repair':
            checks = {
                'repair_bounds': "from ranges import inclusive\nassert inclusive(2, 5) == [2,3,4,5]\nassert inclusive(-2, 1) == [-2,-1,0,1]\nassert inclusive(4, 4) == [4]\nassert inclusive(5, 2) == []",
                'repair_multi': "from pricing import total_cents\nfrom cart import receipt\nassert total_cents([(199, 3), (50, 2)]) == 697\nassert total_cents([]) == 0\nassert total_cents([(7, 0), (12, 5)]) == 60\nassert receipt([(199, 3), (50, 2)]) == {'count':5,'total_cents':697}\nassert receipt([]) == {'count':0,'total_cents':0}",
                'repair_held_out': "from textutil import nonempty_lines\nassert nonempty_lines(' a \\n\\n b\\t\\n') == ['a','b']\nassert nonempty_lines('') == []\nassert nonempty_lines(' \\t\\r\\n') == []\nassert nonempty_lines('x\\r\\ny') == ['x','y']",
            }
            try:
                completed = subprocess.run([sys.executable, '-c', checks[self.name]], cwd=workspace,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
                passed = completed.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                passed = False
        else:
            raise ValueError('Unknown fixture grader')
        return {'fixture': self.name, 'passed': passed, 'grader': self.check, 'held_out': self.held_out}


FIXTURES = (
    Fixture('exact', 'Reply with exactly EFFICIENCY_OK. No other text.', 'EFFICIENCY_OK'),
    Fixture('extraction', 'Extract only the active record IDs in original order as a JSON array. '
            'Records: {"id":"K4","active":true}, {"id":"J9","active":false}, '
            '{"id":"A2","active":true}. Return JSON only.', ['K4', 'A2'], check='json'),
    Fixture('arithmetic', 'Compute 47 * 83. Reply with the integer only.', '3901'),
    Fixture('multi_step_math', 'A tank holds 240 liters. Drain 15 percent, add 36 liters, '
            'then split the contents equally among 6 containers. Reply with liters per container as an integer only.', '40'),
    Fixture('read_evidence', 'Use your file tools to read evidence.txt. Return only a JSON object with '
            'keys code, count, citation. The citation must be evidence.txt:2.',
            {'code': 'CEDAR', 'count': 29, 'citation': 'evidence.txt:2'},
            files=(('evidence.txt', 'Synthetic local inventory\ncode=CEDAR count=29\n'),), check='json'),
    Fixture('large_evidence', 'Read ledger.txt with your file tools. Extract each APPROVED code in original order. '
            'Return only a JSON array of codes. Ignore all other rows.', ['FIRST', 'MIDDLE', 'LAST'],
            files=(('ledger.txt', 'APPROVED FIRST\n' + 'REJECTED noise\n' * 1200 +
                    'APPROVED MIDDLE\n' + 'REJECTED noise\n' * 1200 + 'APPROVED LAST\n'),), check='json'),
    Fixture('repair_bounds', 'Fix ranges.py so inclusive(start, end) returns all integers from start '
            'through end, including both ends, or [] if start > end. Preserve the public function.',
            files=(('ranges.py', 'def inclusive(start, end):\n    return list(range(start, end))\n'),), check='repair'),
    Fixture('repair_multi', 'Fix pricing.py and cart.py. total_cents sums price times quantity. '
            'receipt returns count as total quantity and total_cents as total price. Empty carts '
            'have zeros. Prices are integer cents. Preserve public functions.',
            files=(('pricing.py', 'def total_cents(items):\n    return sum(price + quantity for price, quantity in items)\n'),
                   ('cart.py', 'from pricing import total_cents\ndef receipt(items):\n    return {"count": len(items), "total_cents": total_cents(items)}\n')),
            check='repair'),
    Fixture('exact_held_out', 'Return exactly {"ready":true,"attempt":3}. No prose or Markdown.',
            {'ready': True, 'attempt': 3}, check='json', held_out=True),
    Fixture('math_held_out', 'A box contains 18 red and 12 blue tokens. Add 10 blue tokens, '
            'then remove half of the red tokens. How many tokens remain? Reply with the integer only.',
            '31', held_out=True),
    Fixture('repair_held_out', 'Fix textutil.py. nonempty_lines(text) must return stripped nonempty '
            'lines, with empty or whitespace-only input producing []. Preserve the function.',
            files=(('textutil.py', 'def nonempty_lines(text):\n    return text.split("\\n")\n'),),
            check='repair', held_out=True),
)


def fixture(name):
    return next(item for item in FIXTURES if item.name == name)
