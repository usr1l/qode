"""Collect a tutor's directly returned code for independent execution."""
import ast
import re

from local_harness.screenshot_ocr import tutor_prompt

from .fixtures import INTERFACES, ROOT


def solve_prompt(case):
    interface = INTERFACES.get(case['number'])
    signature = ('Use class Solution and the exact method signature ' + interface + '.' if interface
                 else 'Use the exact classes and methods required by the problem.')
    question = ' '.join((case['statement'], signature,
                         'Use Python 3. The judge supplies ListNode, TreeNode and Node for problems '
                         'that use them. An independent judge will execute your returned code.'))
    return tutor_prompt(question, [], solve=True)


def inline_prompt(case, *, skill=True):
    parts = []
    if skill:
        path = ROOT.parents[1] / 'skills/programming-tutor/SKILL.md'
        instructions = path.read_text().split('---', 2)[-1].strip()
        parts.append('Use these programming-tutor instructions for this exercise:\n' + instructions)
    parts.append(case['statement'])
    if case['number'] in INTERFACES:
        parts.append('Use class Solution and this exact method signature: ' + INTERFACES[case['number']])
    parts.append(
        'I want a full worked solution. Return one complete runnable Python implementation in a single '
        'fenced python block with its own imports. The judge provides ListNode, TreeNode and Node where '
        'specified. Include a concise explanation of the baseline, the improvement, why it works, and '
        'time and auxiliary space. Trace one small example. The evaluator executes your returned code '
        'after this response. Answer directly in chat. Do not use tools, write files, or claim execution.'
    )
    return '\n\n'.join(parts)


_BLOCK = re.compile(r'^[ \t]*```(?:python|py)[ \t]*\r?\n(.*?)^[ \t]*```[ \t]*\r?$',
                    re.MULTILINE | re.DOTALL | re.IGNORECASE)
_HEADING = re.compile(r'^#{1,6}\s+(.+?)\s*$', re.MULTILINE)


_PLAIN_BLOCK = re.compile(r'^ {0,3}```[ \t]*\r?\n(.*?)^ {0,3}```[ \t]*\r?$', re.MULTILINE | re.DOTALL)


def matches_interface(source, expected, method):
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return False
    classes = [item for item in tree.body if isinstance(item, ast.ClassDef) and item.name == expected]
    return len(classes) == 1 and (expected != 'Solution' or any(
        isinstance(item, ast.FunctionDef) and item.name == method for item in classes[0].body))


def select_candidate(answer, case, *, allow_plain=False):
    blocks = list(_BLOCK.finditer(answer))
    reason = 'missing Python block'
    if len(blocks) == 1:
        source = blocks[0].group(1)
        if source.strip():
            return source.rstrip()+'\n', 'single Python block'
    expected = {'state':case['method'], 'tree_codec':'Codec', 'string_codec':'Codec'}.get(case.get('mode'), 'Solution')
    if allow_plain and not blocks:
        # Accept exactly one complete neutral block or one pure Python reply. An ambiguous
        # reply never gets multiple attempts at the judge to pick a winner.
        fences = re.findall(r'^ {0,3}```[^\n]*$', answer, re.MULTILINE)
        neutral = list(_PLAIN_BLOCK.finditer(answer)) if len(fences) == 2 else []
        plain = answer.strip() if not fences else ''
        if len(neutral) == 1:
            plain = neutral[0].group(1)
        if plain and matches_interface(plain, expected, case['method']):
            return plain.rstrip()+'\n', 'one plain Python implementation with matching interface'
    matches = []
    for block in blocks:
        source = block.group(1)
        if not matches_interface(source, expected, case['method']):
            continue
        headings = _HEADING.findall(answer[:block.start()])
        matches.append((source, headings[-1].strip().lower() if headings else ''))
    if len(matches) == 1:
        return matches[0][0].rstrip()+'\n', 'unique matching class among several blocks'
    if len(matches) > 1:
        primary = [source for source, heading in matches if heading in
                   {'complete solution','final solution','complete implementation','final implementation'}]
        if len(primary) == 1:
            return primary[0].rstrip()+'\n', 'explicitly labeled primary implementation'
        reason = 'ambiguous implementations without a unique primary label'
    return None, reason
