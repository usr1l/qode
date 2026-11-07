#!/usr/bin/env python3
"""Explicit controlled-provider measurement; never uses installed model weights.

PYTHONPATH=tests:. python3 tests/measure_efficiency.py --output /private/result.json --web
Requires the already installed pinned native runtime; --web also requires Chrome.
Raw synthetic captures remain in memory/temporary state and are deleted on exit.
"""
import argparse
from contextlib import nullcontext
import json
import os
from pathlib import Path
import re
import signal
import socket
import statistics
import subprocess
import sys
import time
from unittest.mock import patch

from local_harness.browser import executable, runtime_directory
from local_harness.config import RuntimeConfig
from local_harness.deepseek_launch import launch, launch_patch
from local_harness.executables import linux_node
from local_harness.model_observation import observe_requests
from local_harness.request_metrics import RequestMetrics
from test_deepseek import fixture_manager
from test_tool_discovery import NativeToolDiscoveryTests

ROOT = Path(__file__).resolve().parents[1]


def browser_driver(command, options, *, timeout=45):
    # Allow Puppeteer's SIGTERM handler to close its detached Chrome before
    # forcing the private driver group down. SIGKILL alone skips that cleanup.
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, start_new_session=True) as child:
        try:
            stdout, stderr = child.communicate(json.dumps(options), timeout=timeout)
        except BaseException:
            try: os.killpg(child.pid, signal.SIGTERM)
            except ProcessLookupError: pass
            try: child.communicate(timeout=5)
            except subprocess.TimeoutExpired: pass
            finally:
                try: os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError: pass
                child.communicate()
            raise
        return subprocess.CompletedProcess(command, child.returncode, stdout, stderr)


def overlay(path):
    def apply(*args, **kwargs):
        return launch_patch(*args, **kwargs) + [{'insert': [{'id': 'fixture-efficiency-metrics',
            'name': str(ROOT / 'tests/fixtures/efficiency_metrics.mjs'), 'config': {'path': str(path)}}]}]
    return apply


def web_worker(config_path, port, enabled, destination):
    config = RuntimeConfig.from_env(config_path)
    metrics = RequestMetrics()
    destination = Path(destination)
    with observe_requests(metrics if enabled else None), \
            patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(config)), \
            patch('local_harness.deepseek_launch.launch_patch', side_effect=overlay(destination.with_suffix('.jsonl'))) if enabled else nullcontext():
        try:
            return launch(config, web=True, port=int(port), no_open=True)
        finally:
            destination.write_text(json.dumps(metrics.snapshot()), encoding='utf-8')


def run_web(fixture, enabled, *, worker_script=None, prompt=None, prompts=None):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    result = fixture.root / 'measurements.json'
    env = {**os.environ, 'PYTHONPATH': str(ROOT / 'tests') + os.pathsep + str(ROOT)}
    with (fixture.root / 'web.log').open('w') as log:
        process = subprocess.Popen([sys.executable, str(worker_script or Path(__file__).resolve()), '--worker',
                                    str(fixture.root / 'config.json'), str(port), str(int(enabled)), str(result)],
                                   env=env, cwd=fixture.root, stdout=log, stderr=log)
        try:
            deadline = time.monotonic() + 30
            url = None
            while time.monotonic() < deadline and process.poll() is None:
                found = re.search(r'http://127.0.0.1:\d+/\?token=\S+', (fixture.root / 'web.log').read_text())
                if found:
                    url = found.group(0)
                    break
                time.sleep(.1)
            if url is None:
                raise RuntimeError('Private web fixture did not start')
            options = {'url': url, 'package': str(runtime_directory() / 'package.json'),
                       'executable': executable(), 'profile': str(fixture.root / 'viewer'),
                       'workspace': str(fixture.root), 'prompt': prompt or 'Read evidence.txt, then reply DISCOVERY_DONE.'}
            if prompts is not None:
                if not enabled:
                    raise ValueError('Multi-turn fixture requires native completion observations')
                options.update(prompts=prompts, nativeEvents=str(result.with_suffix('.jsonl')))
            completed = browser_driver([linux_node(), str(ROOT / 'tests/measure_efficiency_ui.mjs')], options)
            if completed.returncode:
                raise RuntimeError('Private web fixture failed: ' + completed.stderr[-1500:])
            timing = json.loads(completed.stdout)
        finally:
            process.send_signal(signal.SIGTERM)
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise RuntimeError('Private web fixture failed graceful shutdown')
    return timing, json.loads(result.read_text()), result.with_suffix('.jsonl')


def trial(surface, enabled, repetition):
    fixture = NativeToolDiscoveryTests()
    fixture.setUp()
    try:
        (fixture.root / 'evidence.txt').write_text('FIXTURE_EVIDENCE')
        fixture.responses = [[('read', {'file_path': str(fixture.root / 'evidence.txt')})]]
        metrics = RequestMetrics()
        native_path = fixture.root / 'native.jsonl'
        started = time.perf_counter()
        if surface == 'web':
            timing, snapshot, native_path = run_web(fixture, enabled)
            elapsed = timing['turn_ms']
        else:
            with observe_requests(metrics if enabled else None), \
                    patch('test_tool_discovery.launch_patch', side_effect=overlay(native_path)) if enabled else nullcontext():
                fixture.run_turn(prompt='Read evidence.txt, then reply DISCOVERY_DONE.')
            elapsed = (time.perf_counter() - started) * 1000
            snapshot = metrics.snapshot()
        assert len(fixture.requests) == 2, 'Expected read then final reply'
        assert any(message.get('role') == 'tool' and 'FIXTURE_EVIDENCE' in str(message.get('content'))
                   for message in fixture.requests[-1]['messages']), 'Native read failed'
        native = [json.loads(line) for line in native_path.read_text().splitlines()] if enabled else []
        if enabled:
            assert len(snapshot['requests']) == 2
            assert all(row['confirmed'] and row['text_chars'] >= 0 for row in snapshot['requests'])
            assert snapshot['requests'][-1]['text_chars'] == len('DISCOVERY_DONE')
            assert any(event['type'] == 'tool_end' and not event['failed'] for event in native)
            assert any(event['type'] == 'provider_start' and event['purpose'] == 'agent' for event in native)
            assert any(event['type'] == 'turn_end' and event['reason'] == 'completed' for event in native)
        return {'surface': surface, 'instrumented': enabled, 'repetition': repetition,
                'turn_ms': elapsed, 'quality_passed': True, 'provider_requests': len(fixture.requests),
                'request_metrics': snapshot['requests'], 'native_events': native}
    finally:
        fixture.doCleanups()


def microbenchmark(repetitions):
    payload = {'messages': [{'role': 'system', 'content': 'Synthetic instruction. ' * 200},
                             {'role': 'user', 'content': 'Synthetic input. ' * 1000}],
               'tools': [{'type': 'function', 'function': {'name': 'fixture', 'description': 'tool' * 100,
                                                           'parameters': {'type': 'object'}}}] * 25}
    event = {'choices': [{'index': 0, 'delta': {'content': 'A synthetic token'}}]}
    rows = []
    for _ in range(repetitions):
        metrics = RequestMetrics()
        started = time.perf_counter()
        for _ in range(100):
            request = metrics.start(payload)
            for _ in range(100):
                request.event(event)
            request.finish(200, True)
        rows.append((time.perf_counter() - started) * 1000 / 100)
    return {'synthetic_events_per_request': 100, 'requests_per_repetition': 100,
            'observer_ms_per_request': rows, 'median_ms': statistics.median(rows)}


def main():
    if len(sys.argv) > 1 and sys.argv[1] == '--worker':
        return web_worker(sys.argv[2], sys.argv[3], sys.argv[4] == '1', sys.argv[5])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--web', action='store_true')
    parser.add_argument('--repetitions', type=int, default=3)
    options = parser.parse_args()
    if options.repetitions < 3:
        parser.error('Use at least three repetitions')
    rows = []
    for surface in (['terminal', 'web'] if options.web else ['terminal']):
        for repetition in range(options.repetitions):
            for enabled in ([False, True] if repetition % 2 == 0 else [True, False]):
                result = trial(surface, enabled, repetition + 1)
                rows.append(result)
                print(json.dumps({key: result[key] for key in ('surface', 'instrumented', 'repetition', 'turn_ms', 'quality_passed')}), flush=True)
    result = {'kind': 'controlled-native-no-inference', 'microbenchmark': microbenchmark(options.repetitions), 'trials': rows}
    options.output.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor = os.open(options.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w') as target:
        json.dump(result, target, indent=2)
        target.write('\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
