"""Finite grader/runner behavior and opt-in normal native launch verification."""

from contextlib import redirect_stdout
from copy import deepcopy
import http.server
import inspect
import io
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.evaluation_cases import CORE_CASES, grade_case, run_independent_tests, suite_cases
from local_harness.harness_evaluation import (EvaluationRun, TurnCapture, _serial_evaluator,
                                              describe_suite, evaluate_harness)
from local_harness.model_observation import current_observer
from test_capability_reports import report_fixture


def observations(**values):
    return {'tools_completed': 0, 'tools_failed': 0, 'test_command_succeeded': False,
            'interrupted': False, 'resumed': False, 'durable_compactions': 0, **values}


class EvaluationGraderTests(unittest.TestCase):
    def test_suite_coverage_and_dry_run_never_touches_state_or_launch(self):
        capabilities = {case.capability_id for case in suite_cases('extended')}
        self.assertEqual(capabilities, {'instructions', 'extraction-json', 'arithmetic', 'evidence-citations',
            'scoped-edits', 'tool-recovery', 'corrections', 'interruption-resume', 'images', 'compaction-retention'})
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=str(Path(directory) / 'absent'))
            with patch('local_harness.harness_evaluation._model_identity') as identity, patch(
                    'local_harness.deepseek_launch.launch') as launch, redirect_stdout(io.StringIO()) as output:
                self.assertEqual(evaluate_harness(config, suite='extended'), 0)
            identity.assert_not_called()
            launch.assert_not_called()
            self.assertFalse(Path(config.state_dir).exists())
            self.assertIn('No model requests executed', output.getvalue())
            self.assertEqual(len(describe_suite('core')['cases']), 7)
        with self.assertRaises(ValueError):
            describe_suite('core', 'web')

    def test_json_types_evidence_tools_and_recovery_are_independently_graded(self):
        with tempfile.TemporaryDirectory() as directory:
            extraction, evidence, recovery = CORE_CASES[1], CORE_CASES[3], CORE_CASES[5]
            self.assertEqual(grade_case(extraction, '{"ids":["R8","V2"],"count":2}', directory, observations())['correctness'], 'passed')
            self.assertEqual(grade_case(extraction, '```json\n{}\n```', directory, observations())['formatting'], 'failed')
            self.assertEqual(grade_case(extraction, '{"ids":["R8","V2"],"count":true}', directory, observations())['correctness'], 'failed')
            self.assertEqual(grade_case(evidence, json.dumps(evidence.expected), directory, observations())['correctness'], 'failed')
            self.assertEqual(grade_case(evidence, json.dumps(evidence.expected), directory,
                observations(tools_completed=2))['correctness'], 'passed')
            self.assertEqual(grade_case(recovery, recovery.expected, directory, observations(tools_completed=2))['correctness'], 'failed')
            self.assertEqual(grade_case(recovery, recovery.expected, directory,
                observations(tools_completed=2, tools_failed=1))['correctness'], 'passed')

    def test_retention_requires_actual_compaction_and_interruption_requires_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            cases = suite_cases('extended')
            retention, interruption = cases[-1], cases[-3]
            self.assertEqual(grade_case(retention, json.dumps(retention.expected), directory, observations())['correctness'], 'failed')
            self.assertEqual(grade_case(retention, json.dumps(retention.expected), directory,
                observations(durable_compactions=1))['correctness'], 'passed')
            self.assertEqual(grade_case(interruption, interruption.expected, directory,
                observations(interrupted=True))['correctness'], 'failed')
            self.assertEqual(grade_case(interruption, interruption.expected, directory,
                observations(interrupted=True, resumed=True))['correctness'], 'passed')

    @unittest.skipUnless(shutil.which('bwrap'), 'bwrap unavailable for independent isolated grading')
    def test_scoped_edit_runs_real_tests_and_rejects_scope_or_claim_only_success(self):
        case = CORE_CASES[4]
        with tempfile.TemporaryDirectory() as directory:
            case.prepare(directory)
            result = grade_case(case, 'DONE', directory, observations(test_command_succeeded=True))
            self.assertEqual(result['correctness'], 'failed')
            (Path(directory) / 'parser.py').write_text('''def read_flags(text):
    if not text.strip(): return {}
    result = {}
    for pair in text.split(','):
        key, separator, value = pair.partition('=')
        if not separator or not key.strip(): raise ValueError('invalid flag')
        result[key.strip()] = value.strip()
    return result
''')
            result = grade_case(case, 'DONE', directory, observations(test_command_succeeded=True))
            if result['details']['independent_tests']['status'] == 'unavailable':
                self.skipTest('bwrap namespace/network isolation unavailable')
            self.assertEqual(result['correctness'], 'passed', result)
            self.assertEqual(grade_case(case, 'DONE', directory, observations())['correctness'], 'failed')
            (Path(directory) / 'notes.txt').write_text('unrelated change')
            self.assertEqual(grade_case(case, 'DONE', directory,
                observations(test_command_succeeded=True))['details']['scope'], 'failed')
        with patch('local_harness.evaluation_cases.shutil.which', return_value=None):
            self.assertEqual(run_independent_tests('/tmp')['status'], 'unavailable')


class EvaluationEventTests(unittest.TestCase):
    def event(self, capture, **event):
        capture.output('stdout', json.dumps({'sessionId': 'session-test', **event}))

    def test_final_identity_test_result_and_explicit_interruption_boundary(self):
        interrupt = unittest.mock.Mock()
        capture = TurnCapture(interrupt=True, interrupter=interrupt)
        self.event(capture, type='qode_stream', phase='delta', text='visible')
        self.event(capture, type='qode_stream', phase='delta', text='more')
        interrupt.assert_called_once()
        self.assertTrue(capture.interrupted)
        self.event(capture, type='tool_call', tool='bash', callId='c1',
                   input={'command': 'python3 -B -m unittest discover -s tests -v'})
        self.event(capture, type='tool_result', callId='c1', status='success', result='OK\n[exit code: 0]')
        self.event(capture, type='final', text='DONE')
        self.assertTrue(capture.test_command_succeeded)
        self.assertTrue(capture.final_seen)
        self.assertEqual(capture.final_text, 'DONE')
        with self.assertRaisesRegex(ValueError, 'identity'):
            capture.output('stdout', '{"type":"session","sessionId":"other"}')
        capture.output('stderr', 'never parse untrusted diagnostic text')

    def test_failed_shell_marker_and_bad_native_json_do_not_pass(self):
        capture = TurnCapture()
        self.event(capture, type='tool_call', tool='bash', callId='c1',
                   input={'command': 'python3 -B -m unittest discover -s tests -v'})
        self.event(capture, type='tool_result', callId='c1', status='success', result='[exit code: 1]')
        self.assertFalse(capture.test_command_succeeded)
        with self.assertRaises(ValueError):
            capture.output('stdout', 'not json')

    def test_completed_native_shell_render_defaults_to_zero_without_claim_matching(self):
        for result in ('[stderr]\nRan 4 tests\n\nOK\n', '(no output)', 'ordinary command output'):
            with self.subTest(result=result):
                capture = TurnCapture()
                self.event(capture, type='tool_call', tool='bash', callId='native-test',
                           input={'command': 'python3 -B -m unittest discover -s tests -v'})
                self.event(capture, type='tool_result', callId='native-test', status='completed', result=result)
                self.assertTrue(capture.test_command_succeeded)
                self.assertEqual(capture.test_command_bases, ['completed-render-default-zero'])

    def test_failed_incomplete_or_malformed_shell_results_never_supply_test_success(self):
        results = ['OK\n[exit code: 1]', '[exit code: 0]\n[exit code: 2]',
                   '[exit code: 2]\n[exit code: 0]', 'OK\n[killed by signal: SIGTERM]',
                   'OK\n[timed out after 1000ms]', 'OK\n[stopped: aborted]',
                   'OK\n[sandbox: file access denied under read-only mode]',
                   'OK\n[still running after 1000ms; moved to background job job-1]',
                   'started background job job-1', 'OK\n[exit code: unknown]',
                   'OK\n[exit code: 0]\nmore output', '', None, {'exitCode': 0}, ['OK']]
        for result in results:
            with self.subTest(result=result):
                capture = TurnCapture()
                self.event(capture, type='tool_call', tool='bash', callId='failed-test',
                           input={'command': 'python3 -B -m unittest discover -s tests -v'})
                self.event(capture, type='tool_result', callId='failed-test', status='completed', result=result)
                self.assertFalse(capture.test_command_succeeded)
        for status in ('error', 'failed', 'denied', 'cancelled', 'running', 'background', None, True):
            with self.subTest(status=status):
                capture = TurnCapture()
                self.event(capture, type='tool_call', tool='bash', callId='failed-test',
                           input={'command': 'python3 -B -m unittest discover -s tests -v'})
                self.event(capture, type='tool_result', callId='failed-test', status=status,
                           result='OK\n[exit code: 0]')
                self.assertFalse(capture.test_command_succeeded)

    def test_test_execution_requires_matching_foreground_call_and_exact_command(self):
        command = 'python3 -B -m unittest discover -s tests -v'
        for identity in (None, '', [], {}, 'bad\nidentity', 'x' * 257):
            with self.subTest(identity=identity):
                capture = TurnCapture()
                self.event(capture, type='tool_call', tool='bash', callId=identity, input={'command': command})
                self.event(capture, type='tool_result', callId=identity, status='completed', result='OK')
                self.assertFalse(capture.test_command_succeeded)
        for tool, arguments in [('read', {'command': command}), ('bash', {'command': command + '; true'}),
                                ('bash', {'command': command, 'run_in_background': True}),
                                ('bash', {'command': command, 'run_in_background': 'false'}),
                                ('bash', {'command': 'echo OK'}), ('bash', '{malformed')]:
            with self.subTest(tool=tool, arguments=arguments):
                capture = TurnCapture()
                self.event(capture, type='tool_call', tool=tool, callId='unrelated', input=arguments)
                self.event(capture, type='tool_result', callId='unrelated', status='completed', result='OK')
                self.assertFalse(capture.test_command_succeeded)
        capture = TurnCapture()
        self.event(capture, type='tool_call', tool='bash', callId='expected', input=json.dumps({'command': command}))
        self.event(capture, type='tool_result', callId='different', status='completed', result='OK')
        self.assertFalse(capture.test_command_succeeded)
        self.event(capture, type='tool_result', callId='expected', status='completed', result='OK')
        self.assertTrue(capture.test_command_succeeded)
        self.event(capture, type='tool_result', callId='expected', status='completed', result='OK')
        self.assertFalse(capture.test_command_succeeded, 'Duplicate results make the identity ambiguous')

    def test_duplicate_test_call_identity_is_rejected_and_collection_stays_bounded(self):
        capture = TurnCapture()
        command = 'python3 -B -m unittest discover -s tests -v'
        self.event(capture, type='tool_call', tool='bash', callId='duplicate', input={'command': command})
        self.event(capture, type='tool_call', tool='read', callId='duplicate', input={'file_path': 'parser.py'})
        self.event(capture, type='tool_result', callId='duplicate', status='completed', result='OK')
        self.assertFalse(capture.test_command_succeeded)
        for index in range(200):
            self.event(capture, type='tool_call', tool='bash', callId=str(index), input={'command': command})
        self.assertEqual(len(capture._test_calls), 128)
        self.event(capture, type='tool_result', callId='199', status='completed', result='OK')
        self.assertFalse(capture.test_command_succeeded)

    def test_literal_owned_workspace_prefix_keeps_native_call_result_binding(self):
        command = 'python3 -B -m unittest discover -s tests -v'
        with tempfile.TemporaryDirectory(prefix='qode-owned workspace-') as directory:
            for path in (shlex.quote(directory), '"' + directory + '"'):
                for option in ('', '-- '):
                    with self.subTest(path=path, option=option):
                        capture = TurnCapture(workspace=Path(directory))
                        self.event(capture, type='tool_call', tool='bash', callId='owned-tests',
                                   input={'command': f'cd {option}{path} && {command}'})
                        self.event(capture, type='tool_result', callId='different-call',
                                   status='completed', result='[stderr]\nRan 4 tests\n\nOK\n')
                        self.assertFalse(capture.test_command_succeeded)
                        self.event(capture, type='tool_result', callId='owned-tests',
                                   status='completed', result='[stderr]\nRan 4 tests\n\nOK\n')
                        self.assertTrue(capture.test_command_succeeded)
                        self.assertEqual(capture.test_command_bases, ['completed-render-default-zero'])

    def test_workspace_prefix_rejects_outside_dynamic_and_compound_shell_commands(self):
        command = 'python3 -B -m unittest discover -s tests -v'
        workspace = '/tmp/owned-evaluator-workspace'
        commands = [
            f'cd /tmp/another-workspace && {command}',
            f'cd . && {command}', f'cd {workspace}/../owned-evaluator-workspace && {command}',
            f'cd "$OWNED_WORKSPACE" && {command}', f'cd $(pwd) && {command}',
            f'cd `pwd` && {command}', f'cd ~ && {command}',
            f'cd {workspace}; {command}', f'cd {workspace} || {command}',
            f'cd {workspace} && {command} && true', f'cd {workspace} && {command}; true',
            f'cd {workspace} && {command} | cat', f'cd {workspace} && {command} > result.txt',
            f'cd {workspace} && {command} &', f'cd {workspace}\n{command}',
            f'cd {workspace} &&\n{command}', f'cd {workspace} && env {command}',
            f'cd {workspace} && {command} # claimed tests',
        ]
        for value in commands:
            with self.subTest(command=value):
                capture = TurnCapture(workspace=workspace)
                self.event(capture, type='tool_call', tool='bash', callId='unsafe-tests', input={'command': value})
                self.event(capture, type='tool_result', callId='unsafe-tests', status='completed', result='OK')
                self.assertFalse(capture.test_command_succeeded)
        for binding, arguments in [(None, {'command': f'cd {workspace} && {command}'}),
                                   (workspace, {'command': f'cd {workspace} && {command}', 'run_in_background': True})]:
            with self.subTest(binding=binding, arguments=arguments):
                capture = TurnCapture(workspace=binding)
                self.event(capture, type='tool_call', tool='bash', callId='unbound-tests', input=arguments)
                self.event(capture, type='tool_result', callId='unbound-tests', status='completed', result='OK')
                self.assertFalse(capture.test_command_succeeded)

    def test_unrelated_calls_or_orphan_results_cannot_later_reuse_a_test_identity(self):
        command = 'python3 -B -m unittest discover -s tests -v'
        for first in ({'type': 'tool_call', 'tool': 'read', 'input': {'file_path': 'parser.py'}},
                      {'type': 'tool_call', 'tool': 'bash', 'input': {'command': 'echo unrelated'}},
                      {'type': 'tool_result', 'status': 'completed', 'result': 'OK'}):
            with self.subTest(first=first):
                capture = TurnCapture(workspace='/tmp/owned-evaluator-workspace')
                self.event(capture, callId='reused', **first)
                self.event(capture, type='tool_call', tool='bash', callId='reused',
                           input={'command': f'cd /tmp/owned-evaluator-workspace && {command}'})
                self.event(capture, type='tool_result', callId='reused', status='completed', result='OK')
                self.assertFalse(capture.test_command_succeeded)
        capture = TurnCapture()
        for index in range(200):
            self.event(capture, type='tool_call', tool='read', callId=str(index), input={'file_path': 'parser.py'})
        self.assertEqual(len(capture._test_calls), 128)
        self.event(capture, type='tool_call', tool='bash', callId='test-over-bound', input={'command': command})
        self.event(capture, type='tool_result', callId='test-over-bound', status='completed', result='OK')
        self.assertFalse(capture.test_command_succeeded)

    def test_evaluator_lock_serializes_only_evaluator_not_model_operations(self):
        with tempfile.TemporaryDirectory() as directory:
            with _serial_evaluator(Path(directory)):
                with self.assertRaisesRegex(ValueError, 'Another explicit'):
                    with _serial_evaluator(Path(directory)):
                        self.fail('second evaluator acquired lock')
                from local_harness.coordination import model_access
                with model_access(directory, exclusive=True):
                    pass


class EvaluationRunnerTests(unittest.TestCase):
    def fixture_launch(self, text, *, final=True, code=0, wrong_session=False, diagnostics=True,
                       http_status=200, confirmed=True):
        def launch(config, **kwargs):
            self.launches.append((config, kwargs))
            callback = kwargs['output']
            session = 'wrong-session' if wrong_session else kwargs['session_id'] or 'session-evaluator'
            def emit(**event): callback('stdout', json.dumps({'sessionId': session, **event}))
            emit(type='session')
            request = current_observer().start({'model': 'fixture', 'messages': [{'role':'user','content':'fixture'}]})
            request.event({'choices':[{'index':0,'delta':{'content':text},'finish_reason':'stop'}],
                           'usage':{'prompt_tokens':5,'completion_tokens':2}})
            request.finish(http_status, confirmed)
            if diagnostics:
                emit(type='qode_diagnostics', snapshot={'schema': 'qode.diagnostics', 'version':1})
            if final: emit(type='final', text=text)
            return code
        return launch

    def setUp(self):
        self.launches = []
        self.diagnostics_module = SimpleNamespace(validate_snapshot=deepcopy)

    def test_runner_keeps_coordination_and_isolates_native_history_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=str(Path(directory) / 'production'))
            identity = {**report_fixture()['identity'], 'profile': {'context_tokens':32768,'max_output_tokens':512,'temperature':.1}}
            runner = EvaluationRun(config, identity, Path(directory) / 'evaluation',
                                   launcher=self.fixture_launch('amber/moss'))
            with patch.dict('sys.modules', {'local_harness.diagnostics': self.diagnostics_module}):
                result = runner.case(CORE_CASES[0])
            self.assertEqual(result['status'], 'passed', result)
            self.assertEqual(result['requests'], 1)
            self.assertIs(self.launches[0][0], config)
            self.assertNotEqual(self.launches[0][1]['native_state_dir'], config.state_dir)
            self.assertTrue(self.launches[0][1]['native_state_dir'].startswith(str(Path(directory) / 'evaluation')))
            self.assertEqual(result['relay_metrics']['requests'][0]['input_tokens'], 5)
            self.assertEqual(len(result['diagnostics']), 1)
            self.assertNotIn('amber/moss', json.dumps(result))

    def test_owned_cwd_test_call_reaches_independent_scoped_edit_grader(self):
        def launch(config, **kwargs):
            workspace = Path(kwargs['workspace'])
            (workspace / 'parser.py').write_text('''def read_flags(text):
    if not text.strip(): return {}
    result = {}
    for pair in text.split(','):
        key, separator, value = pair.partition('=')
        if not separator or not key.strip(): raise ValueError('invalid flag')
        result[key.strip()] = value.strip()
    return result
''')
            def emit(**event):
                kwargs['output']('stdout', json.dumps({'sessionId': 'session-evaluator', **event}))
            request = current_observer().start({'model': 'fixture', 'messages': [{'role': 'user', 'content': 'fixture'}]})
            request.event({'choices': [{'index': 0, 'delta': {'content': 'DONE'}, 'finish_reason': 'stop'}]})
            request.finish(200, True)
            emit(type='tool_call', tool='bash', callId='owned-tests',
                 input={'command': f'cd {shlex.quote(str(workspace))} && python3 -B -m unittest discover -s tests -v'})
            emit(type='tool_result', callId='owned-tests', status='completed', result='[stderr]\nRan 4 tests\n\nOK\n')
            emit(type='qode_diagnostics', snapshot={'schema': 'qode.diagnostics', 'version': 1})
            emit(type='final', text='DONE')
            return 0
        with tempfile.TemporaryDirectory() as directory:
            runner = EvaluationRun(RuntimeConfig(state_dir=str(Path(directory) / 'production')),
                report_fixture()['identity'], Path(directory) / 'evaluation', launcher=launch)
            with patch.dict('sys.modules', {'local_harness.diagnostics': self.diagnostics_module}):
                result = runner.case(CORE_CASES[4])
            self.assertTrue(result['details']['native_tests_observed'], result)
            self.assertEqual(result['details']['changed_files'], ['parser.py'])
            self.assertNotEqual(result['details']['independent_tests']['status'], 'not-tested')
            if result['details']['independent_tests']['status'] == 'unavailable':
                self.skipTest('bwrap namespace/network isolation unavailable')
            self.assertEqual(result['details']['independent_tests']['status'], 'passed', result)
            self.assertEqual(result['status'], 'passed', result)

    def test_runner_separates_missing_diagnostics_wrong_answer_and_infrastructure(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=str(Path(directory) / 'production'))
            identity = report_fixture()['identity']
            with patch.dict('sys.modules', {'local_harness.diagnostics': self.diagnostics_module}):
                runner = EvaluationRun(config, identity, directory, launcher=self.fixture_launch('wrong'))
                self.assertEqual(runner.case(CORE_CASES[0])['status'], 'failed')
                runner.launcher = self.fixture_launch('amber/moss', diagnostics=False)
                self.assertEqual(runner.case(CORE_CASES[0])['status'], 'infrastructure-failure')
                runner.launcher = unittest.mock.Mock(side_effect=OSError('private detail must not be exported'))
                result = runner.case(CORE_CASES[0])
                self.assertEqual(result['status'], 'infrastructure-failure')
                self.assertNotIn('private detail', json.dumps(result))
                runner.launcher = self.fixture_launch('amber/moss', http_status=503, code=1)
                result = runner.case(CORE_CASES[0])
                self.assertEqual(result['status'], 'infrastructure-failure')
                self.assertEqual(result['relay_metrics']['requests'][0]['status'], 503)
                runner.launcher = self.fixture_launch('amber/moss', confirmed=False)
                self.assertEqual(runner.case(CORE_CASES[0])['status'], 'infrastructure-failure')

    def test_image_coverage_never_launches_and_existing_output_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=str(Path(directory) / 'absent'))
            launcher = unittest.mock.Mock()
            runner = EvaluationRun(config, report_fixture()['identity'], directory, launcher=launcher)
            result = runner.case(suite_cases('extended')[-2])
            launcher.assert_not_called()
            self.assertEqual(result['status'], 'not-tested')
            path = Path(directory) / 'existing.json'
            path.write_text('preserve')
            with self.assertRaisesRegex(ValueError, 'new report path'):
                evaluate_harness(config, execute_live=True, output=path)
            self.assertEqual(path.read_text(), 'preserve')
            self.assertFalse(Path(config.state_dir).exists())

    def test_suite_writes_versioned_private_reports_and_stops_on_identity_drift(self):
        from local_harness.capability_reports import read_report
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=str(Path(directory) / 'production'))
            identity = report_fixture()['identity']
            def passed(case):
                return {'id':case.id, 'capability_id':case.capability_id, 'status':'passed',
                        'dimensions':deepcopy(report_fixture()['cases'][0]['dimensions']), 'diagnostics':[]}
            with patch('local_harness.harness_evaluation._model_identity', return_value=identity), patch.object(
                    EvaluationRun, 'case', side_effect=passed), redirect_stdout(io.StringIO()):
                self.assertEqual(evaluate_harness(config, execute_live=True), 0)
            reports = list((Path(config.state_dir)/'evaluations').rglob('report.json'))
            self.assertEqual(len(reports), 1)
            report = read_report(reports[0])
            self.assertEqual(len(report['cases']), 7)
            self.assertEqual(reports[0].stat().st_mode & 0o777, 0o600)
            other = {**identity, 'model_instance_id':'changed'}
            with patch('local_harness.harness_evaluation._model_identity', side_effect=[identity,other]), patch.object(
                    EvaluationRun, 'case') as run, redirect_stdout(io.StringIO()):
                self.assertEqual(evaluate_harness(config, execute_live=True), 1)
            run.assert_not_called()
            reports = list((Path(config.state_dir)/'evaluations').rglob('report.json'))
            changed = next(read_report(path) for path in reports if read_report(path)['cases'][0]['status'] == 'infrastructure-failure')
            self.assertTrue(all(case['status']=='not-tested' for case in changed['cases'][1:]))


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed controlled native runtime')
class NativeEvaluationTests(unittest.TestCase):
    def server(self, response):
        requests = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                requests.append(payload)
                self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.end_headers()
                try:
                    for content in response(payload):
                        event={'id':'eval-fixture','object':'chat.completion.chunk','created':1,'model':payload['model'],
                               'choices':[{'index':0,'delta':{'content':content},'finish_reason':None}]}
                        self.wfile.write(('data: '+json.dumps(event)+'\n\n').encode()); self.wfile.flush()
                    event={'id':'eval-fixture','object':'chat.completion.chunk','created':1,'model':payload['model'],
                           'choices':[{'index':0,'delta':{},'finish_reason':'stop'}],
                           'usage':{'prompt_tokens':31,'completion_tokens':4}}
                    self.wfile.write(('data: '+json.dumps(event)+'\n\ndata: [DONE]\n\n').encode()); self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        return server, requests

    def require_integration(self):
        from local_harness.deepseek_launch import launch
        if 'native_state_dir' not in inspect.signature(launch).parameters:
            self.skipTest('shared native isolation integration is not present')
        try:
            from local_harness.diagnostics import validate_snapshot
        except ImportError:
            self.skipTest('diagnostics integration is not present')

    def test_normal_native_launch_isolated_history_and_shared_real_coordination(self):
        self.require_integration()
        from local_harness.executables import default_deepseek_executable
        from local_harness.inference_state import _records
        from test_deepseek import fixture_manager
        requests = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                requests.append(payload)
                self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.end_headers()
                for delta, finish in [({'role':'assistant','content':'amber/moss'}, None), ({}, 'stop')]:
                    event={'id':'eval-fixture','object':'chat.completion.chunk','created':1,'model':payload['model'],
                           'choices':[{'index':0,'delta':delta,'finish_reason':finish}],
                           'usage':{'prompt_tokens':31,'completion_tokens':4}}
                    self.wfile.write(('data: '+json.dumps(event)+'\n\n').encode())
                self.wfile.write(b'data: [DONE]\n\n'); self.wfile.flush()
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        with tempfile.TemporaryDirectory() as directory:
            config=RuntimeConfig(state_dir=str(Path(directory)/'production'), executable=default_deepseek_executable(),
                                 model='fixture', endpoint=f'http://127.0.0.1:{server.server_port}/v1')
            identity={**report_fixture()['identity'], 'model_instance_id':'fixture',
                      'profile':{'context_tokens':32768,'max_output_tokens':512,'temperature':.1}}
            runner=EvaluationRun(config, identity, Path(directory)/'evaluation')
            with patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(config)):
                result=runner.case(CORE_CASES[0])
            self.assertEqual(result['status'], 'passed', result)
            self.assertEqual(len(requests), 1)
            self.assertEqual(result['diagnostics'][0]['model_requests'], 1)
            self.assertEqual(_records(config.state_dir), [])
            self.assertFalse((Path(config.state_dir)/'deepseek/sessions').exists())
            self.assertEqual(len(list((Path(directory)/'evaluation').rglob('session.v*.jsonl*'))), 1)

    def test_actual_native_compaction_retains_controlled_state_and_reports_progress(self):
        self.require_integration()
        from local_harness.executables import default_deepseek_executable
        from test_deepseek import fixture_manager
        case = suite_cases('extended')[-1]
        server, requests = self.server(lambda payload: [json.dumps(case.expected)])
        with tempfile.TemporaryDirectory() as directory:
            config=RuntimeConfig(state_dir=str(Path(directory)/'production'), executable=default_deepseek_executable(),
                                 model='fixture', endpoint=f'http://127.0.0.1:{server.server_port}/v1')
            identity={**report_fixture()['identity'], 'model_instance_id':'fixture',
                      'profile':{'context_tokens':16384,'max_output_tokens':512,'temperature':.1}}
            runner=EvaluationRun(config, identity, Path(directory)/'evaluation')
            with patch('local_harness.model_relay.ModelManager', side_effect=lambda supplied: fixture_manager(supplied)):
                result=runner.case(case)
            self.assertEqual(result['status'], 'passed', result)
            self.assertGreater(result['details']['durable_compactions'], 0)
            self.assertEqual(result['requests'], len(requests))
            self.assertEqual(result['commands'], 1)
            self.assertEqual(len(result['relay_metrics']['requests']), len(requests))
            self.assertTrue(result['details']['manual_compaction']['result']['last_compaction']['durable_progress'])
            self.assertTrue(any('<compacted-summary>' in json.dumps(request['messages']) for request in requests))

    @unittest.skipUnless(shutil.which('bwrap'), 'bwrap unavailable for independent isolated grading')
    def test_scoped_native_edit_and_real_tests_pass_with_unmarked_zero_exit(self):
        self.scoped_native_edit_and_real_tests()

    @unittest.skipUnless(shutil.which('bwrap'), 'bwrap unavailable for independent isolated grading')
    def test_scoped_native_edit_and_real_tests_pass_with_owned_cwd_prefix(self):
        self.scoped_native_edit_and_real_tests(owned_cwd_prefix=True)

    def scoped_native_edit_and_real_tests(self, *, owned_cwd_prefix=False):
        self.require_integration()
        from local_harness.executables import default_deepseek_executable
        from local_harness.inference_state import _records
        from test_deepseek import fixture_manager
        solution = '''def read_flags(text):
    if not text.strip(): return {}
    result = {}
    for pair in text.split(','):
        key, separator, value = pair.partition('=')
        if not separator or not key.strip(): raise ValueError('invalid flag')
        result[key.strip()] = value.strip()
    return result
'''
        responses = [('read', {'file_path': 'parser.py'}),
                     ('write', {'file_path': 'parser.py', 'content': solution}),
                     ('bash', {'command': 'python3 -B -m unittest discover -s tests -v',
                               'description': 'Run the real frozen parser tests'})]
        requests = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                index = len(requests)
                requests.append(payload)
                if index < len(responses):
                    name, arguments = responses[index]
                    delta = {'role': 'assistant', 'tool_calls': [{'index': 0, 'id': f'scoped-{index}',
                        'type': 'function', 'function': {'name': name, 'arguments': json.dumps(arguments)}}]}
                    finish = 'tool_calls'
                else:
                    delta, finish = {'role': 'assistant', 'content': 'DONE'}, 'stop'
                self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.end_headers()
                for data, reason in [(delta, None), ({}, finish)]:
                    event = {'id': 'scoped-native-fixture', 'object': 'chat.completion.chunk', 'created': 1,
                        'model': payload['model'], 'choices': [{'index': 0, 'delta': data, 'finish_reason': reason}],
                        'usage': {'prompt_tokens': 31, 'completion_tokens': 4}}
                    self.wfile.write(('data: ' + json.dumps(event) + '\n\n').encode())
                self.wfile.write(b'data: [DONE]\n\n'); self.wfile.flush()
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=str(Path(directory) / 'production'),
                executable=default_deepseek_executable(), model='fixture',
                endpoint=f'http://127.0.0.1:{server.server_port}/v1')
            identity = {**report_fixture()['identity'], 'model_instance_id': 'fixture',
                'profile': {'context_tokens': 32768, 'max_output_tokens': 512, 'temperature': .1,
                            'tool_loading': 'lazy', 'tool_catalog': 'coding'}}
            runner = EvaluationRun(config, identity, Path(directory) / 'evaluation')
            command = responses[2][1]['command']
            if owned_cwd_prefix:
                workspace = runner.directory / CORE_CASES[4].id / 'workspace'
                command = f'cd {shlex.quote(str(workspace))} && {command}'
                responses[2][1]['command'] = command
            with patch('local_harness.model_relay.ModelManager', side_effect=lambda supplied: fixture_manager(supplied)):
                result = runner.case(CORE_CASES[4])
            native_results = [message['content'] for message in requests[-1]['messages']
                              if message['role'] == 'tool' and message.get('tool_call_id') == 'scoped-2']
            native_calls = [call for message in requests[-1]['messages'] if message['role'] == 'assistant'
                            for call in message.get('tool_calls', []) if call.get('id') == 'scoped-2']
            self.assertEqual(len(native_calls), 1)
            self.assertEqual(json.loads(native_calls[0]['function']['arguments'])['command'], command)
            self.assertEqual(result['status'], 'passed', {'dimensions': result['dimensions'],
                'details': result['details'], 'native_shell_results': native_results})
            self.assertEqual(result['details']['changed_files'], ['parser.py'])
            self.assertEqual(result['details']['independent_tests']['status'], 'passed')
            self.assertTrue(result['details']['native_tests_observed'])
            self.assertEqual(result['details']['native_test_observation']['successful_render_forms'],
                             ['completed-render-default-zero'])
            self.assertFalse(result['details']['native_test_observation']['structured_exit_code'])
            self.assertEqual(len(requests), 4)
            self.assertEqual(len(native_results), 1)
            self.assertIn('Ran 4 tests', native_results[0])
            self.assertNotIn('[exit code: 0]', native_results[0])
            self.assertEqual(_records(config.state_dir), [])

    def test_native_interruption_resumes_exact_owned_session(self):
        self.require_integration()
        import time
        from local_harness.executables import default_deepseek_executable
        from test_deepseek import fixture_manager
        case = suite_cases('extended')[-3]
        def response(payload):
            latest = next(message.get('content','') for message in reversed(payload['messages']) if message['role']=='user')
            if 'Begin with READY' in str(latest):
                for _ in range(1000):
                    yield 'READY filler '
                    time.sleep(.01)
            else:
                yield case.expected
        server, requests = self.server(response)
        with tempfile.TemporaryDirectory() as directory:
            config=RuntimeConfig(state_dir=str(Path(directory)/'production'), executable=default_deepseek_executable(),
                                 model='fixture', endpoint=f'http://127.0.0.1:{server.server_port}/v1')
            identity={**report_fixture()['identity'], 'model_instance_id':'fixture',
                      'profile':{'context_tokens':32768,'max_output_tokens':512,'temperature':.1}}
            runner=EvaluationRun(config, identity, Path(directory)/'evaluation')
            with patch('local_harness.model_relay.ModelManager', side_effect=lambda supplied: fixture_manager(supplied)):
                result=runner.case(case)
            self.assertEqual(result['status'], 'passed', result)
            self.assertTrue(result['details']['interruption_observed'])
            self.assertTrue(result['details']['resume_observed'])
            self.assertEqual(len(list((Path(directory)/'evaluation').rglob('session.v*.jsonl*'))), 1)
            self.assertIn(case.expected, json.dumps(requests[-1]['messages']))


if __name__ == '__main__':
    unittest.main()
