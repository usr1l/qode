"""Preserve evaluator evidence and bound explicitly selected model work."""

from contextlib import redirect_stdout
from copy import deepcopy
import http.server
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from local_harness.capability_reports import read_report
from local_harness.config import RuntimeConfig
from local_harness.evaluation_cases import CORE_CASES, suite_cases
from local_harness.harness_evaluation import EvaluationRun, evaluate_harness
from local_harness.inference_state import InferenceReservation, InferenceUnresolved, _records
from local_harness.model_observation import current_observer, observe_requests
from test_capability_reports import report_fixture


def snapshot(requests=1):
    return {'schema': 'qode.diagnostics', 'version': 1, 'clock': 'client-monotonic',
            'duration_ms': 5, 'model_busy_ms': 4, 'model_requests': requests,
            'first_visible_output_ms': None,
            'tokens': {'input_tokens': None, 'output_tokens': None, 'cached_input_tokens': None,
                      'cache_write_tokens': None, 'reasoning_tokens': None, 'total_tokens': None,
                      'reported_requests': 0},
            'tools': {'completed': 0, 'failed': 0, 'active': 0, 'busy_ms': 0},
            'approvals': {'count': 0, 'active': 0, 'busy_ms': 0},
            'compaction': {'count': 0, 'failures': 0, 'active': 0, 'busy_ms': 0,
                           'before_tokens': None, 'after_tokens': None,
                           'measurement_basis': 'unknown', 'durable_progress': False},
            'coverage': {'relay': 'available', 'tokens': 'provider-reported',
                         'correlation': 'explicit-request-identity', 'timing': 'client-observed',
                         'backend_phases': 'unavailable'},
            'dropped': {'requests': 0, 'tools': 0, 'contexts': 0}}


class EvaluationCompletionTests(unittest.TestCase):
    def runner(self, directory, *, limit=None, requests=1, confirmed=True, answer='amber/moss', code=0):
        config = RuntimeConfig(state_dir=str(Path(directory) / 'production'))
        identity = deepcopy(report_fixture()['identity'])
        identity['profile'] = {'context_tokens': 16384, 'max_output_tokens': 512, 'temperature': .1}
        def launch(_config, **options):
            self.launches += 1
            output = options['output']
            def emit(**event):
                output('stdout', json.dumps({'sessionId': 'session-budget', **event}))
            emit(type='session')
            count = 0
            try:
                for _ in range(requests):
                    request = current_observer().start({'model': 'fixture', 'messages': []})
                    count += 1
                    request.event({'choices': [{'index': 0, 'delta': {}, 'finish_reason': 'stop'}]})
                    request.finish(200, confirmed)
                    if not confirmed:
                        reservation = InferenceReservation(_config.state_dir, _config.endpoint, 'fixture').begin()
                        reservation.unknown('Controlled unconfirmed provider exchange')
            except ValueError:
                emit(type='qode_diagnostics', snapshot=snapshot(count))
                return 130
            emit(type='qode_diagnostics', snapshot=snapshot(count))
            emit(type='final', text=answer)
            return code
        return EvaluationRun(config, identity, Path(directory) / 'evaluation', launcher=launch,
                             max_case_requests=limit)

    def setUp(self):
        self.launches = 0

    def test_post_case_identity_failure_preserves_collected_observations(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=str(Path(directory) / 'state'))
            identity = report_fixture()['identity']
            result = deepcopy(report_fixture()['cases'][0])
            result.update(id=CORE_CASES[0].id, capability_id=CORE_CASES[0].capability_id,
                          diagnostics=[snapshot()], requests=7, tools_completed=6,
                          details={'user_interrupted': True, 'exit_codes': [130]})
            result['dimensions']['completion'] = 'interrupted'
            result['status'] = 'failed'
            result['reason'] = 'Evaluation was interrupted by the user.'
            with patch('local_harness.harness_evaluation._model_identity',
                       side_effect=[identity, identity, InferenceUnresolved('pending')]), patch.object(
                    EvaluationRun, 'case', return_value=result) as run, redirect_stdout(io.StringIO()):
                self.assertEqual(evaluate_harness(config, execute_live=True), 1)
            run.assert_called_once()
            report = read_report(next((Path(config.state_dir) / 'evaluations').rglob('report.json')))
            case = report['cases'][0]
            self.assertEqual(case['diagnostics'], [snapshot()])
            self.assertEqual(case['requests'], 7)
            self.assertEqual(case['tools_completed'], 6)
            self.assertEqual(case['dimensions']['completion'], 'interrupted')
            self.assertTrue(case['details']['user_interrupted'])
            self.assertEqual(case['details']['exit_codes'], [130])
            self.assertEqual(case['details']['identity_check_failure']['error'], 'InferenceUnresolved')
            self.assertEqual(case['status'], 'infrastructure-failure')
            self.assertTrue(all(row['status'] == 'not-tested' for row in report['cases'][1:]))

    def test_budget_blocks_extra_requests_and_preserves_uncertainty(self):
        for confirmed, expected in ((True, 'failed'), (False, 'infrastructure-failure')):
            with self.subTest(confirmed=confirmed), tempfile.TemporaryDirectory() as directory, patch(
                    'local_harness.harness_evaluation.os.kill') as cancel:
                runner = self.runner(directory, limit=2, requests=5, confirmed=confirmed)
                case = runner.case(CORE_CASES[0])
                self.assertEqual(case['status'], expected)
                self.assertEqual(case['requests'], 2)
                self.assertEqual(case['dimensions']['completion'], 'failed')
                self.assertEqual(case['dimensions']['infrastructure'], 'passed' if confirmed else 'failed')
                self.assertEqual(case['details']['unconfirmed_request_observed'], not confirmed)
                cancel.assert_called_once()
                reservations = _records(runner.config.state_dir)
                self.assertEqual(len(reservations), 0 if confirmed else 2)
                self.assertTrue(all(row['phase'] == 'unknown' for row in reservations))
                self.assertEqual(case['details']['request_budget'],
                                 {'limit': 2, 'started_requests': 2, 'blocked_attempts': 1, 'exhausted': True})

    def test_native_signal_return_keeps_known_cleanup_and_stops_the_suite(self):
        for code in (130, 143):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as directory:
                runner = self.runner(directory, code=code)
                result = runner.case(CORE_CASES[0])
                self.assertEqual(result['status'], 'failed')
                self.assertEqual(result['dimensions']['completion'], 'interrupted')
                self.assertEqual(result['dimensions']['infrastructure'], 'passed')
                self.assertTrue(result['details']['user_interrupted'])
                self.assertEqual(result['requests'], 1)
                with patch('local_harness.harness_evaluation._model_identity', return_value=runner.identity), patch.object(
                        EvaluationRun, 'case', return_value=result) as run, redirect_stdout(io.StringIO()):
                    self.assertEqual(evaluate_harness(runner.config, execute_live=True), 1)
                run.assert_called_once()
                report = read_report(next((Path(runner.config.state_dir) / 'evaluations').rglob('report.json')))
                self.assertEqual(report['cases'][0]['dimensions']['completion'], 'interrupted')
                self.assertTrue(all(row['status'] == 'not-tested' for row in report['cases'][1:]))

    def test_budget_spans_turns_and_is_reset_between_cases(self):
        with tempfile.TemporaryDirectory() as directory, patch('local_harness.harness_evaluation.os.kill') as cancel:
            runner = self.runner(directory, limit=1, answer='ACK')
            first = runner.case(CORE_CASES[-1])
            self.assertEqual(first['status'], 'failed')
            self.assertEqual(first['turns'], 1)
            self.assertEqual(self.launches, 1)
            self.assertEqual(first['details']['request_budget']['blocked_attempts'], 0)
            second = runner.case(CORE_CASES[-1])
            self.assertEqual(second['requests'], 1)
            self.assertEqual(self.launches, 2)
            cancel.assert_not_called()

    def test_compaction_requests_share_the_case_budget(self):
        with tempfile.TemporaryDirectory() as directory:
            runner = self.runner(directory, limit=7, answer='ACK')
            commands = []
            def compact(_config, **options):
                commands.append(options)
                request = current_observer().start({'messages': []})
                request.event({'choices': [{'index': 0, 'delta': {}, 'finish_reason': 'stop'}]})
                request.finish(200, True)
                options['output']('stdout', json.dumps({'type': 'qode_diagnostics',
                    'sessionId': options['session_id'], 'snapshot': snapshot()}))
                return {'result': {'last_compaction': {'durable_progress': True}}}
            runner.native_command = compact
            result = runner.case(suite_cases('extended')[-1])
            self.assertEqual(result['requests'], 7)
            self.assertEqual(result['turns'], 6)
            self.assertEqual(result['commands'], 1)
            self.assertEqual(len(commands), 1)
            self.assertEqual(result['dimensions']['completion'], 'failed')
            self.assertEqual(result['dimensions']['infrastructure'], 'passed')
            self.assertTrue(result['details']['request_budget']['exhausted'])

    def test_default_does_not_limit_requests_and_invalid_budgets_do_not_touch_state(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.runner(directory, requests=5).case(CORE_CASES[0])
            self.assertEqual(result['status'], 'passed')
            self.assertEqual(result['requests'], 5)
            self.assertNotIn('request_budget', result['details'])
            for limit in (True, False, 0, -1, 257, 1.0, '1'):
                with self.subTest(limit=limit), self.assertRaisesRegex(ValueError, 'max_case_requests'):
                    evaluate_harness(RuntimeConfig(state_dir=str(Path(directory) / 'absent')),
                                     max_case_requests=limit)
            self.assertFalse((Path(directory) / 'absent').exists())

    def test_rejected_attempt_never_reaches_upstream_or_creates_a_reservation(self):
        from local_harness.harness_evaluation import TurnCapture, _EvaluationMetrics, _RequestBudget
        from test_http_relay import ExternalRelayTests
        budget = _RequestBudget(1)
        capture = TurnCapture(interrupter=Mock())
        metrics = _EvaluationMetrics(budget, capture)
        fixture = ExternalRelayTests('runTest')
        with observe_requests(metrics):
            fixture.setUp()
        try:
            body = b'{"model":"instance","messages":[],"stream":true}'
            self.assertEqual(fixture.request('/v1/messages', body)[0], 200)
            self.assertEqual(fixture.request('/v1/messages', body)[0], 502)
            self.assertEqual(len(fixture.received), 1)
            self.assertEqual(len(metrics.snapshot()['requests']), 1)
            self.assertEqual(_records(fixture.config.state_dir), [])
            capture.interrupter.assert_called_once()
        finally:
            fixture.tearDown()


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed controlled native runtime')
class NativeEvaluationBudgetTests(unittest.TestCase):
    def test_native_tool_loop_stops_before_an_over_budget_provider_request(self):
        from local_harness.executables import default_deepseek_executable
        from test_deepseek import fixture_manager
        requests = []
        class Provider(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass
            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                requests.append(request)
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.end_headers()
                delta = {'role': 'assistant', 'tool_calls': [{'index': 0, 'id': 'read-' + str(len(requests)),
                    'type': 'function', 'function': {'name': 'read', 'arguments': '{"file_path":"marker.txt"}'}}]}
                for value, finish in ((delta, None), ({}, 'tool_calls')):
                    event = {'id': 'budget', 'object': 'chat.completion.chunk', 'created': 1,
                        'model': request['model'], 'choices': [{'index': 0, 'delta': value, 'finish_reason': finish}]}
                    self.wfile.write(('data: ' + json.dumps(event) + '\n\n').encode())
                self.wfile.write(b'data: [DONE]\n\n')
                self.wfile.flush()
        provider = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Provider)
        threading.Thread(target=provider.serve_forever, daemon=True).start()
        self.addCleanup(provider.server_close)
        self.addCleanup(provider.shutdown)
        with tempfile.TemporaryDirectory() as directory:
            from dataclasses import replace
            case = replace(CORE_CASES[0], files=(('marker.txt', 'MARKER\n'),))
            config = RuntimeConfig(state_dir=str(Path(directory) / 'state'), model='fixture',
                executable=default_deepseek_executable(), endpoint=f'http://127.0.0.1:{provider.server_port}/v1')
            identity = {**report_fixture()['identity'], 'model_instance_id': 'fixture',
                'profile': {'context_tokens': 32768, 'max_output_tokens': 512, 'temperature': .1}}
            runner = EvaluationRun(config, identity, Path(directory) / 'evaluation', max_case_requests=2)
            with patch('local_harness.model_relay.ModelManager', side_effect=fixture_manager):
                result = runner.case(case)
            self.assertEqual(len(requests), 2)
            self.assertEqual(result['requests'], 2)
            self.assertEqual(result['details']['request_budget']['blocked_attempts'], 1)
            self.assertTrue(result['details']['request_budget']['exhausted'])
            self.assertEqual(result['dimensions']['completion'], 'failed')
            self.assertEqual(result['dimensions']['infrastructure'], 'passed', result)
            self.assertEqual(_records(config.state_dir), [])


if __name__ == '__main__':
    unittest.main()
