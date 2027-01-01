"""Privacy, identity, bounded collection and explicit diagnostics exports."""
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from local_harness.diagnostics import export_snapshot, format_diagnostics, validate_snapshot
from local_harness.http_relay import LocalHTTPRelay
from local_harness.request_metrics import RequestMetrics, diagnostic_context, interval_union
import test_http_relay

ROOT = Path(__file__).resolve().parents[1]


def identity(session='first', turn='turn', request='request'):
    return {'version': 1, 'session_id': session, 'turn_id': turn, 'request_id': request, 'purpose': 'agent'}


class DiagnosticsTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node unavailable')
    def test_native_schema_overlap_scopes_and_manual_lifecycle(self):
        result = subprocess.run(['node', str(ROOT / 'tests/test_diagnostics.mjs')],
                                check=True, capture_output=True, text=True, timeout=15)
        snapshot = validate_snapshot(json.loads(result.stdout))
        self.assertEqual(snapshot['duration_ms'], 50)
        self.assertEqual(snapshot['tools']['busy_ms'], 30)
        self.assertIn('overlap retained', format_diagnostics(snapshot))
        long_turn = dict(snapshot, duration_ms=93784056.75, model_busy_ms=3599999.9, first_visible_output_ms=42)
        timings = format_diagnostics(long_turn)
        self.assertIn('Duration 1d 2h 3m 4.056s', timings)
        self.assertIn('First visible output 42ms', timings)
        self.assertIn('model 59m 59.999s', timings)
        self.assertNotIn('prefill', snapshot)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'metrics.json'
            self.assertEqual(export_snapshot(snapshot, path), snapshot)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                export_snapshot(snapshot, path)
            self.assertEqual(json.loads(path.read_text()), snapshot)
        snapshot['PRIVATE'] = 'sensitive model content'
        self.assertNotIn('sensitive', json.dumps(validate_snapshot(snapshot)))
        for path, invalid in [(('version',), True), (('duration_ms',), float('nan')),
                              (('model_requests',), True), (('tokens', 'input_tokens'), 10 ** 1000),
                              (('tools',), []), (('coverage', 'tokens'), 'estimated')]:
            value = deepcopy(snapshot)
            target = value
            for key in path[:-1]: target = target[key]
            target[path[-1]] = invalid
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate_snapshot(value)

    def test_request_identity_missing_usage_and_bounded_recent_retention(self):
        now = [0.0]
        metrics = RequestMetrics(clock=lambda: now[0], max_requests=2, collect_sizes=False)
        second = metrics.start({'messages': [{'content': 'PRIVATE'}]}, context=identity('second'))
        now[0] = 1
        first = metrics.start({}, context=identity())
        first.event({'usage': {'prompt_tokens': 30, 'completion_tokens': 8,
                              'prompt_tokens_details': {'cached_tokens': 20}}})
        now[0] = 3
        first.finish(200, True)
        now[0] = 4
        second.finish(200, True)
        self.assertEqual(metrics.summary('first', 'turn')['tokens']['input_tokens'], 30)
        self.assertEqual(metrics.summary('second', 'turn')['tokens']['input_tokens'], None)
        self.assertEqual(metrics.summary('first', 'different')['model_requests'], 0)
        self.assertEqual(metrics.summary('first', 'turn')['model_busy_ms'], 2000)
        self.assertEqual(interval_union([(0, 4), (1, 3), (5, 7), (6, 8)]), 7)
        metrics.start({}, context=identity('third'))
        self.assertEqual(metrics.summary('third', 'turn')['model_requests'], 1)
        self.assertEqual(metrics.summary('third', 'turn')['dropped_requests'], 0)
        self.assertEqual(metrics.summary('second', 'turn')['dropped_requests'], 1)
        self.assertEqual(metrics.snapshot()['dropped_requests'], 1)
        self.assertEqual(len(metrics.snapshot()['requests']), 2)
        self.assertNotIn('PRIVATE', json.dumps(metrics.snapshot()))
        self.assertNotIn('second', json.dumps(metrics.snapshot()))
        for invalid in [True, {'version': True}, {**identity(), 'session_id': '../secret'},
                        {**identity(), 'purpose': 'PRIVATE'}]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                diagnostic_context(invalid)

    def test_relay_strips_private_identity_and_inspection_never_calls_model(self):
        fixture = test_http_relay.ExternalRelayTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        body = {'model': 'instance', 'messages': [{'role': 'user', 'content': 'PRIVATE'}],
                '_qode_diagnostics': identity()}
        status, _data, _headers = fixture.request('/v1/chat/completions', fixture.bound_body(**body))
        self.assertEqual(status, 200)
        self.assertNotIn('_qode_diagnostics', json.loads(fixture.received[-1][1]))
        self.assertNotIn('_qode_model_binding', json.loads(fixture.received[-1][1]))
        before = len(fixture.received)
        path = '/v1/qode-diagnostics?session_id=first&turn_id=turn'
        status, encoded, headers = fixture.request(path)
        self.assertEqual(status, 200)
        self.assertEqual(headers['Cache-Control'], 'no-store')
        data = json.loads(encoded)
        self.assertEqual(data['model_requests'], 1)
        self.assertIsNone(data['tokens']['input_tokens'])
        self.assertEqual(len(fixture.received), before)
        self.assertEqual(fixture.request(path, headers={'Origin': 'http://evil.invalid'})[0], 403)
        self.assertEqual(fixture.request('/v1/qode-diagnostics?session_id=../bad&turn_id=turn')[0], 400)
        body['_qode_diagnostics'] = {**identity(), 'session_id': '../secret'}
        self.assertEqual(fixture.request('/v1/chat/completions', fixture.bound_body(**body))[0], 400)
        self.assertEqual(len(fixture.received), before)
        self.assertNotIn('PRIVATE', encoded.decode())

    def test_identity_stripping_serializes_once_across_prepare_and_transform_paths(self):
        fixture = test_http_relay.ExternalRelayTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        real_dumps = json.dumps
        for transform, prepare in [(False, False), (True, False), (False, True), (True, True)]:
            with self.subTest(transform=transform, prepare=prepare):
                fixture.relay.close()
                fixture.relay = LocalHTTPRelay(fixture.config.endpoint,
                    routes={('POST', '/v1/chat/completions')}, diagnostics=RequestMetrics(collect_sizes=False),
                    transform=(lambda value: {**value, 'transformed': True}) if transform else None,
                    prepare_request=(lambda value: {**value, 'prepared': True}) if prepare else None)
                for context in (identity(), None):
                    body = real_dumps({'model': 'instance', 'messages': [], '_qode_diagnostics': context}).encode()
                    with patch('local_harness.http_relay.json.dumps', side_effect=real_dumps) as encode:
                        self.assertEqual(fixture.request('/v1/chat/completions', body)[0], 200)
                        self.assertEqual(encode.call_count, 1)
                    forwarded = json.loads(fixture.received[-1][1])
                    self.assertNotIn('_qode_diagnostics', forwarded)
                    self.assertEqual(forwarded.get('transformed', False), transform)
                    self.assertEqual(forwarded.get('prepared', False), prepare)


if __name__ == '__main__': unittest.main()
