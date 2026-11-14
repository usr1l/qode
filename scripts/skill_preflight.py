#!/usr/bin/env python3
"""Bounded bridge for native-registry skill prerequisite observations."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_harness.skill_preflight import evaluate_skill, evaluate_skill_list


def request(data):
    if isinstance(data, dict) and data.get('action') == 'list':
        if set(data) - {'action', 'skills', 'complete', 'discovered_count', 'truncated', 'warnings'}:
            raise ValueError('Send a native skill discovery snapshot.')
        return evaluate_skill_list({key: value for key, value in data.items() if key != 'action'}, mode='native-session')
    if not isinstance(data, dict) or set(data) - {
            'name', 'definition', 'tools', 'identity', 'complete', 'warnings', 'report_path'}:
        raise ValueError('Send a native skill observation.')
    return evaluate_skill(data.get('definition'), name=data.get('name'), tools=data.get('tools'),
                          identity=data.get('identity'), complete=data.get('complete', True),
                          warnings=data.get('warnings', ()), report_path=data.get('report_path'),
                          mode='native-session')


if __name__ == '__main__':
    try:
        raw = sys.stdin.buffer.read(524289)
        if len(raw) > 524288:
            raise ValueError('Skill observation exceeds the inspection limit.')
        print(json.dumps({'result': request(json.loads(raw))}, allow_nan=False))
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        print(json.dumps({'error': str(exc)}))
        sys.exit(1)
