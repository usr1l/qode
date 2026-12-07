"""Build a self-contained repair request from one verified local diagnostic."""
import hashlib
import re
from pathlib import Path

from local_harness.programming_checks import _read
from local_harness.tutor_instructions import answer_only_prompt, concise_solution_prompt

from .counterexamples import repair_evidence
from .tutor_modes import question


REFERENCE = Path(__file__).resolve().parents[2] / 'skills/programming-tutor/references/repair-patterns.md'


# Require a distinctive cue from each group. A partial or ambiguous match
# leaves the request grounded in the learner's contract and reproduced failure.
PATTERN_CUES = {
    'Copy nodes with cross-references': (('copy', 'clone'), ('random pointer', 'random pointers', 'cross references', 'random links')),
    'Reverse a chain in complete groups': (('reverse', 'reversing'), ('group', 'groups', 'blocks'), ('nodes', 'linked list')),
    'Match many words along board paths': (('board', 'grid'), ('dictionary words', 'word list', 'all words')),
    'Query recent events by author': (('feed', 'getnewsfeed', 'timeline'), ('follow', 'followed', 'followers', 'followee', 'unfollow')),
    'Reach two destinations through monotone edges': (('water', 'ocean', 'oceans'), ('both', 'two oceans'), ('grid', 'heights', 'boundaries')),
    'Infer precedence from ordered strings': (('lexicographically sorted', 'sorted dictionary', 'alien alphabet'), ('order', 'ordering', 'alphabet')),
    'Optimize an interval by choosing its last operation': (('burst', 'bursting', 'pop', 'popping'), ('balloon', 'balloons')),
}


def matching_pattern(statement):
    words = ' ' + ' '.join(re.findall(r'[a-z0-9]+', statement.casefold())) + ' '
    matches = [heading for heading, groups in PATTERN_CUES.items()
               if all(any(' ' + cue + ' ' in words for cue in group) for group in groups)]
    if len(matches) != 1:
        return None
    heading = matches[0]
    sections = REFERENCE.read_text(encoding='utf-8').split('\n## ')
    for section in sections[1:]:
        name, _, body = section.partition('\n')
        if name.strip() == heading:
            return heading + '\n' + body.strip()
    return None


def restart_prompt(case, *, code_only=False):
    request = question(case) + ' The judge supplies the node classes named in the exercise.'
    note = matching_pattern(case['statement'])
    if note:
        request += '\n\n' + note
    request += '\nAnswer directly. Do not call tools or print a partial trace as a proposed implementation.'
    return answer_only_prompt(request) if code_only else concise_solution_prompt(request)


def repair_prompt(case, candidate, result, *, style='rebuild'):
    """Return no prompt when the checker cannot reproduce a failure."""
    if style not in ('edit', 'rebuild'):
        raise ValueError('Unknown repair style')
    if result.get('standard_import_repair', {}).get('status') == 'passed':
        return None
    evidence = repair_evidence(result)
    if result.get('status') != 'failed' or not evidence or not evidence.get('replay_receipt_valid'):
        return None
    try:
        source = _read(candidate)
    except (OSError, ValueError):
        return None
    if hashlib.sha256(source).hexdigest() != evidence['candidate_sha256']:
        return None
    edit = style == 'edit'
    if edit and len(source) > 16000:
        return None
    task = ('Repair this submitted implementation. Preserve the working paths and correct the broken transition.'
            if edit else 'Write a fresh implementation.')
    parts = [
        question(case),
        'The judge supplies the node classes named in the exercise. ' + task + '\nThe previous attempt failed this independent check:',
        evidence['feedback'],
    ]
    if edit and evidence.get('kind') != 'candidate_import_name_error':
        parts.extend(['Previous submitted implementation:',source.decode('utf-8', errors='replace').strip()])
    if not edit and evidence.get('kind') == 'candidate_runtime_error':
        lines = source.decode('utf-8', errors='replace').splitlines()
        pos = evidence['line'] - 1
        if 0 <= pos < len(lines):
            parts.append(f'Previous code at line {pos + 1}: ' + lines[pos].strip()[:200])
    if evidence.get('kind') == 'candidate_import_name_error':
        if len(source) > 16000:
            return None
        parts.append('Keep the algorithm and repair its missing import. Previous implementation:')
        parts.append(source.decode('utf-8', errors='replace').strip())
    else:
        note = matching_pattern(case['statement'])
        if note:
            parts.append('Repair notes for this pattern. Apply them to the stated contract:\n' + note)
    parts.append('Check the invariant on the failing input and on one different valid input before replying. '
                 'Return one complete Python implementation, with its imports, in a single fenced block. '
                 'Answer in chat without tool calls. A separate checker will execute the returned code.')
    return '\n\n'.join(parts)
