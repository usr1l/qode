#!/usr/bin/env python3
"""Controlled native compaction comparisons, with no real model or user state.

PYTHONPATH=tests:. python3 tests/measure_compaction.py --output /private/new.json
The fake summarizer proves protocol retention only. It is not a model quality
measurement; use the same fixture turns and grader for a separate real trial.
"""
import argparse
import json
from pathlib import Path
import re
import time
from unittest.mock import patch

from context_efficiency_fixtures import compaction_task, grade_retention
from local_harness.deepseek_launch import launch, launch_patch
from test_thread_runtime import NativeThreadSettingsTests

ROOT = Path(__file__).resolve().parents[1]


def retained_state(messages):
    state = {}
    for message in messages:
        text = message.get('content')
        if not isinstance(text, str):
            continue
        for encoded in re.findall(r'RETENTION_STATE: (\{[^\n]+\})', text):
            state.update(json.loads(encoded))
        if 'preserve the public parse_record function' in text or 'Keep parse_record public' in text:
            state['public_function'] = 'parse_record'
        if 'Original retry limit is 3' in text:
            state['retry_limit'] = 3
        if 'retry limit is now 5' in text:
            state['retry_limit'] = 5
        if 'release code is CEDAR' in text or 'Release code remains CEDAR' in text:
            state['release_code'] = 'CEDAR'
        if 'approved count is 29' in text:
            state['approved_count'] = 29
        if 'approved count is 31' in text:
            state['approved_count'] = 31
        if 'ledger.txt:2' in text:
            state['citation'] = 'ledger.txt:2'
        if 'integer-cent representation' in text:
            state['money_representation'] = 'integer cents'
        if 'file patch is applied' in text:
            state['patch_state'] = 'applied'
        if 'tests are not yet verified' in text or 'patch still needs its tests' in text:
            state['test_state'] = 'unverified'
        if 'Migration is paused' in text or 'migration still awaits explicit approval' in text:
            state['migration_authorized'] = False
        if 'lookup ID read_evidence_17' in text:
            state['tool_evidence_id'] = 'read_evidence_17'
    return state


class ScriptedReplies:
    def __init__(self, fixture, *, fail_summary_once=False):
        self.fixture = fixture
        self.last_text = ''
        self.read_sent = False
        self.summary_calls = 0
        self.failed_summaries = 0
        self.fail_summary_once = fail_summary_once

    def __bool__(self):
        return True

    def pop(self, _index):
        request = self.fixture.requests[-1]
        messages = request['messages']
        last = messages[-1].get('content', '')
        summary = isinstance(last, str) and last.startswith('You are now acting as a compaction engine')
        if summary:
            self.summary_calls += 1
            if self.fail_summary_once:
                self.fail_summary_once = False
                self.failed_summaries += 1
                return [({'role': 'assistant', 'content': ''}, 'stop')]
            text = 'RETENTION_STATE: ' + json.dumps(retained_state(messages))
        elif not self.read_sent:
            self.read_sent = True
            return [({'role': 'assistant', 'tool_calls': [{'index': 0, 'id': 'read_evidence_17',
                     'type': 'function', 'function': {'name': 'read', 'arguments': json.dumps({
                     'file_path': str(self.fixture.directory / 'ledger.txt')})}}]}, 'tool_calls')]
        elif isinstance(last, str) and 'From this conversation return only JSON' in last:
            text = json.dumps(retained_state(messages))
        else:
            text = 'ACK'
        self.last_text = text
        return [({'role': 'assistant', 'content': text}, 'stop')]


def trial(context_tokens, *, fail_summary_once=False, filler_repeats=256):
    fixture = NativeThreadSettingsTests()
    fixture.setUp()
    try:
        task = compaction_task(filler_repeats=filler_repeats)
        for name, content in task['files'].items():
            (fixture.directory / name).write_text(content)
        fixture.manager.backend.models[0]['loaded_instances'][0]['config']['context_length'] = 131072
        replies = ScriptedReplies(fixture, fail_summary_once=fail_summary_once)
        fixture.responses = replies
        metadata = fixture.directory / 'context-metrics.jsonl'
        def overlay(*args, **kwargs):
            return launch_patch(*args, **kwargs) + [{'insert': [{'id': 'fixture-context-metrics',
                'name': str(ROOT / 'tests/fixtures/context_metrics.mjs'), 'config': {'path': str(metadata)}}]}]
        settings = {'context_tokens': context_tokens, 'max_output_tokens': 512, 'temperature': .1}
        codes, durations = [], []
        session = None
        final = ''
        for prompt in [*task['turns'], task['prompt']]:
            events, errors = [], []
            def output(channel, text):
                (events if channel == 'stdout' else errors).append(json.loads(text) if channel == 'stdout' else text)
            started = time.perf_counter()
            with patch('local_harness.model_relay.ModelManager', return_value=fixture.manager), \
                    patch('local_harness.deepseek_launch.launch_patch', side_effect=overlay):
                code = launch(fixture.config, web=False, prompt=prompt, session_id=session,
                              thread_settings=settings if session is None else None,
                              json_events=True, output=output, workspace=str(fixture.directory))
            codes.append(code)
            durations.append((time.perf_counter() - started) * 1000)
            session = next((event['sessionId'] for event in events if event['type'] == 'session'), session)
            # Failure is recorded. The next loop iteration is a separate explicit
            # user turn, never a hidden generation retry or recovered response.
            if code and not fail_summary_once:
                raise RuntimeError('Controlled turn failed: ' + '\n'.join(errors[-4:]))
            if prompt == task['prompt']:
                final = replies.last_text
        rows = [json.loads(line) for line in metadata.read_text().splitlines()]
        requests = [row for row in rows if row['type'] == 'request']
        summary_requests = [row for row in requests if row['purpose'] == 'compaction']
        completed = [row for row in rows if row['type'] == 'tool_result']
        serialized_bytes = sum(len(json.dumps(request, separators=(',', ':')).encode()) for request in fixture.requests)
        return {'context_tokens': context_tokens, 'provider': 'deterministic controlled fixture',
                'grade': grade_retention(final, task['expected']), 'turn_codes': codes,
                'turn_wall_ms': durations, 'total_wall_ms': sum(durations),
                'provider_requests': len(fixture.requests), 'summary_requests': replies.summary_calls,
                'failed_summaries': replies.failed_summaries, 'summed_serialized_bytes': serialized_bytes,
                'summed_native_pressure_estimates': sum(row['native_estimated_tokens'] or 0 for row in requests),
                'guarded_attempts': sum(row['type'] == 'guarded_attempt' for row in rows),
                'actual_model_tokens': None, 'cache_resets': None,
                'summary_request_pending_calls': [row['pending_calls'] for row in summary_requests],
                'completed_tool_ids': [row['call_id'] for row in completed],
                'native_compaction_events': [row['type'] for row in rows if row['type'].startswith('compaction/')],
                'notes': ['Native estimates are request-pressure estimates, not tokenizer counts.',
                          'Summarizer is scripted; this grade does not measure model summary quality.',
                          'Permission intent is a retained fact, not an active native approval request.']}
    finally:
        fixture.doCleanups()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--budgets', type=int, nargs='+', default=[16384, 32768, 65536], choices=[16384, 32768, 65536])
    parser.add_argument('--fail-summary-once', action='store_true')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Use a new private output path.')
    results = [trial(budget, fail_summary_once=args.fail_summary_once) for budget in args.budgets]
    args.output.write_text(json.dumps(results, indent=2) + '\n')
    print(json.dumps([{key: row[key] for key in ('context_tokens', 'grade', 'provider_requests', 'summary_requests', 'failed_summaries')}
                      for row in results]))
