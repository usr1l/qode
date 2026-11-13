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
        self.compactions = 0

    def compaction(self, *, outcome='success', confirmed=True):
        def command(config, **options):
            self.compactions += 1
            request = current_observer().start({'messages': []})
            request.event({'choices': [{'index': 0, 'delta': {}, 'finish_reason': 'stop'}]})
            request.finish(200, confirmed)
            if not confirmed:
                reservation = InferenceReservation(config.state_dir, config.endpoint, 'fixture').begin()
                reservation.unknown('Controlled unconfirmed compaction exchange')
            options['output']('stdout', json.dumps({'type': 'qode_diagnostics',
                'sessionId': options['session_id'], 'snapshot': snapshot()}))
            if outcome == 'keyboard':
                raise KeyboardInterrupt
            if outcome == 'terminate':
                raise SystemExit(143)
            if outcome == 'failed':
                raise ValueError('Controlled native compaction failure')
            if outcome == 'none':
                return None
            return {'result': {'last_compaction': {'durable_progress': True}}}
        return command

    def test_initial_identity_interrupt_does_not_invent_a_report(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=str(Path(directory) / 'state'))
            target = Path(directory) / 'requested.json'
            with patch('local_harness.harness_evaluation._model_identity', side_effect=KeyboardInterrupt) as identity, patch.object(
                    EvaluationRun, 'case') as run, redirect_stdout(io.StringIO()) as output:
                self.assertEqual(evaluate_harness(config, execute_live=True, output=target), 130)
            identity.assert_called_once()
            run.assert_not_called()
            self.assertFalse(target.exists())
            self.assertEqual(list(Path(config.state_dir).rglob('report.json')), [])
            self.assertIn('No cases executed or capability report written', output.getvalue())

    def test_identity_interrupt_checkpoints_case_and_stops_without_another_probe(self):
        for phase, failed in (('before-case', False), ('after-case', False), ('after-case', True)):
            with self.subTest(phase=phase, failed=failed), tempfile.TemporaryDirectory() as directory:
                config = RuntimeConfig(state_dir=str(Path(directory) / 'state'))
                identity = report_fixture()['identity']
                result = deepcopy(report_fixture()['cases'][0])
                result.update(id=CORE_CASES[0].id, capability_id=CORE_CASES[0].capability_id,
                              diagnostics=[snapshot()], requests=7, tools_completed=6,
                              details={'exit_codes': [0]})
                if failed:
                    result['status'] = 'infrastructure-failure'
                    result['dimensions']['infrastructure'] = 'failed'
                    result['details']['unconfirmed_request_observed'] = True
                probes = [identity, KeyboardInterrupt] if phase == 'before-case' else [identity, identity, KeyboardInterrupt]
                with patch('local_harness.harness_evaluation._model_identity', side_effect=probes) as probe, patch.object(
                        EvaluationRun, 'case', return_value=result) as run, redirect_stdout(io.StringIO()):
                    self.assertEqual(evaluate_harness(config, execute_live=True), 1)
                self.assertEqual(probe.call_count, len(probes))
                self.assertEqual(run.call_count, 0 if phase == 'before-case' else 1)
                report = read_report(next((Path(config.state_dir) / 'evaluations').rglob('report.json')))
                case = report['cases'][0]
                self.assertEqual(case['dimensions']['completion'], 'interrupted')
                self.assertEqual(case['dimensions']['infrastructure'], 'failed' if failed else 'unavailable')
                self.assertTrue(case['details']['user_interrupted'])
                self.assertEqual(case['details']['identity_check_failure']['phase'], phase)
                if phase == 'after-case':
                    self.assertEqual(case['requests'], 7)
                    self.assertEqual(case['tools_completed'], 6)
                    self.assertEqual(case['diagnostics'], [snapshot()])
                    self.assertEqual(case['details']['exit_codes'], [0])
                    self.assertEqual(case['details'].get('unconfirmed_request_observed', False), failed)
                self.assertTrue(all(row['status'] == 'not-tested' for row in report['cases'][1:]))

    def test_failed_compaction_cannot_complete_from_a_previous_seed_turn(self):
        case = suite_cases('extended')[-1]
        for outcome in ('failed', 'none'):
            with self.subTest(outcome=outcome), tempfile.TemporaryDirectory() as directory:
                self.launches = self.compactions = 0
                runner = self.runner(directory, answer=json.dumps(case.expected))
                runner.native_command = self.compaction(outcome=outcome)
                result = runner.case(case)
                self.assertEqual(self.launches, 6)
                self.assertEqual(self.compactions, 1)
                self.assertEqual(result['requests'], 7)
                self.assertEqual(len(result['diagnostics']), 7)
                self.assertEqual(result['commands'], 1)
                self.assertEqual(result['details']['exit_codes'], [0] * 6)
                self.assertIsNone(result['details']['manual_compaction'])
                self.assertEqual(result['dimensions']['completion'], 'failed')
                self.assertEqual(result['status'], 'infrastructure-failure')

    def test_retention_query_does_not_restate_the_compacted_answers(self):
        case = suite_cases('extended')[-1]
        with tempfile.TemporaryDirectory() as directory:
            runner = self.runner(directory, answer=json.dumps(case.expected))
            original = runner.launcher
            prompts = []
            def launch(config, **options):
                prompts.append(options['prompt'])
                return original(config, **options)
            runner.launcher = launch
            runner.native_command = self.compaction()
            result = runner.case(case)
            self.assertEqual(result['status'], 'passed', result)
            self.assertEqual(self.compactions, 1)
            self.assertEqual(len(prompts), 7)
            earlier = '\n'.join(prompts[:-1])
            self.assertIn('unverified', earlier)
            self.assertIn('integer cents', earlier)
            self.assertIn('read_ledger_31', earlier)
            query = prompts[-1]
            for answer in (*case.expected.values(), 'pending'):
                self.assertNotIn(str(answer).lower(), query.lower())
            for key in case.expected:
                self.assertIn(key, query)

    def test_compaction_cancel_retains_observations_and_pending_uncertainty(self):
        case = suite_cases('extended')[-1]
        for outcome in ('keyboard', 'terminate'):
            for confirmed in (True, False):
                with self.subTest(outcome=outcome, confirmed=confirmed), tempfile.TemporaryDirectory() as directory:
                    self.launches = self.compactions = 0
                    runner = self.runner(directory, answer=json.dumps(case.expected))
                    runner.native_command = self.compaction(outcome=outcome, confirmed=confirmed)
                    result = runner.case(case)
                    self.assertEqual(self.launches, 6)
                    self.assertEqual(self.compactions, 1)
                    self.assertEqual(result['requests'], 7)
                    self.assertEqual(len(result['diagnostics']), 7)
                    self.assertEqual(result['dimensions']['completion'], 'interrupted')
                    self.assertEqual(result['dimensions']['infrastructure'], 'passed' if confirmed else 'failed')
                    self.assertTrue(result['details']['user_interrupted'])
                    self.assertEqual(result['details']['manual_compaction_error'],
                                     'KeyboardInterrupt' if outcome == 'keyboard' else 'SystemExit:143')
                    reservations = _records(runner.config.state_dir)
                    self.assertEqual(len(reservations), 0 if confirmed else 1)
                    self.assertTrue(all(row['phase'] == 'unknown' for row in reservations))

    def test_post_compaction_query_interrupt_never_reports_completion(self):
        case = suite_cases('extended')[-1]
        for outcome in (130, 143, 'keyboard'):
            with self.subTest(outcome=outcome), tempfile.TemporaryDirectory() as directory:
                self.launches = self.compactions = 0
                runner = self.runner(directory, answer=json.dumps(case.expected))
                original = runner.launcher
                def launch(config, **options):
                    code = original(config, **options)
                    if self.launches == 7:
                        if outcome == 'keyboard':
                            raise KeyboardInterrupt
                        return outcome
                    return code
                runner.launcher = launch
                runner.native_command = self.compaction()
                result = runner.case(case)
                self.assertEqual(self.launches, 7)
                self.assertEqual(self.compactions, 1)
                self.assertEqual(result['requests'], 8)
                self.assertEqual(len(result['diagnostics']), 8)
                self.assertEqual(result['details']['durable_compactions'], 1)
                self.assertEqual(result['dimensions']['completion'], 'interrupted')
                self.assertEqual(result['dimensions']['infrastructure'], 'passed')
                self.assertTrue(result['details']['user_interrupted'])

    def test_post_case_identity_failure_preserves_collected_observations(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=str(Path(directory) / 'state'))
            identity = report_fixture()['identity']
            result = deepcopy(report_fixture()['cases'][0])
            result.update(id=CORE_CASES[0].id, capability_id=CORE_CASES[0].capability_id,
                          diagnostics=[snapshot()], requests=7, tools_completed=6,
                          details={'exit_codes': [0]})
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
            self.assertEqual(case['dimensions']['completion'], 'passed')
            self.assertEqual(case['details']['exit_codes'], [0])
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
                with patch('local_harness.harness_evaluation._model_identity', return_value=runner.identity) as identity, patch.object(
                        EvaluationRun, 'case', return_value=result) as run, redirect_stdout(io.StringIO()):
                    self.assertEqual(evaluate_harness(runner.config, execute_live=True), 1)
                run.assert_called_once()
                self.assertEqual(identity.call_count, 2)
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
