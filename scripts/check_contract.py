#!/usr/bin/env python3
"""Check a saved answer against one frozen programming contract and reproduce one failure."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from benchmarks.programming.counterexamples import check_contract_case
from benchmarks.programming.fixtures import CASES
from benchmarks.programming.repair_prompts import repair_prompt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', required=True)
    parser.add_argument('--contract-case', required=True, metavar='ID')
    parser.add_argument('--repair-prompt', nargs='?', const='rebuild', choices=('rebuild','edit'),
                        help='Include a prompt to rebuild or edit submitted code after a verified failure')
    args = parser.parse_args()
    if args.contract_case not in CASES:
        parser.error('Unknown frozen programming contract ID')
    result = check_contract_case(args.candidate, CASES[args.contract_case])
    if args.repair_prompt:
        result['repair_prompt'] = repair_prompt(CASES[args.contract_case], args.candidate, result, style=args.repair_prompt)
    print(json.dumps(result, indent=2))
    return {'passed':0, 'failed':1, 'unavailable':2}[result['status']]


if __name__ == '__main__':
    raise SystemExit(main())
