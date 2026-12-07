"""Freeze case tests separately from native candidate workspaces."""
import hashlib
import json
from pathlib import Path

from .cases import CASES
from .generated import add_generated

ROOT = Path(__file__).resolve().parent
add_generated(CASES)
INTERFACES = json.loads((ROOT / 'interfaces.json').read_text())


def test_source(case):
    return (ROOT / 'judge.py').read_text() + '\n\nContractChecks = install_tests(' + repr(case) + ')\n'


def contract_prompt(case, workspace, *, skill=True):
    interface = ('Use the exact class and methods in the contract.' if case.get('mode') in
                 ('state', 'tree_codec', 'string_codec') else
                 'Implement class Solution with method ' + INTERFACES[case['number']] + '.')
    return (("Use the programming-tutor skill. " if skill else '') +
            'For this benchmark I request a complete worked solution in Python 3, not just hints. '
            + case['statement'] + '\n' + interface + '\n'
            + 'Write complete code with imports to ' + str(Path(workspace) / 'solution.py') + '. '
            'The judge supplies ListNode, TreeNode, and Node when mentioned. '
            'Explain a baseline, the chosen approach, its invariant or recurrence, and time/space costs. '
            'Use a small example and execute your own relevant checks when useful. '
            'Keep the final teaching explanation concise (roughly 250 words); code belongs in the file. '
            'State exactly what you verified. Do not fetch published solutions. '
            'Your working directory is ' + str(workspace) + '. Use its actual absolute path, not /workspace.')


def suite_hash():
    content = b''.join((ROOT/name).read_bytes() for name in
                       ('cases.py','judge.py','generated.py','interfaces.json','fixtures.py'))
    return hashlib.sha256(content).hexdigest()
