"""Explicit serial evaluation over normal coordinated native terminal launches.

Qode still has one native agent loop and history owner. This runner submits a
finite synthetic suite, reads native results and applies independent graders.
"""

from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import threading
import time
import uuid

from .capability_reports import DIMENSIONS, SCHEMA, VERSION, validate_report
from .evaluation_cases import SUITE_VERSION, grade_case, suite_cases
from .model_observation import observe_requests
from .request_metrics import RequestMetrics
from .session_identity import validate_session_id
from .state import prepare_state_directory
from .terminal_text import terminal_text


def add_evaluation_arguments(parser):
    """Add evaluator options to the parent-owned harness command parser."""
    parser.add_argument('--suite', choices=('core', 'extended'), default='core')
    parser.add_argument('--surface', choices=('terminal',), default='terminal')
    parser.add_argument('--execute-live', action='store_true', help='Explicitly execute model requests, serially')
    parser.add_argument('--output', metavar='REPORT', help='Create a new versioned JSON report at this path')
    parser.add_argument('--max-case-requests', type=int, metavar='N',
                        help='Explicitly cap admitted model request attempts per case (1..256)')


def _request_limit(value):
    if value is not None and (type(value) is not int or not 1 <= value <= 256):
        raise ValueError('max_case_requests must be an integer between 1 and 256')
    return value


def describe_suite(suite='core', surface='terminal'):
    if surface != 'terminal':
        raise ValueError('The evaluator currently supports the terminal surface')
    cases = suite_cases(suite)
    return {'schema': 'qode.capability-plan', 'version': VERSION, 'suite_version': SUITE_VERSION,
            'suite': suite, 'surface': surface, 'execute_live': False,
            'prerequisites': [
                'One model explicitly loaded and verified through the normal shared coordinator.',
                'Pinned native runtime configured; no automatic installation, loading or profile change.',
                'Native permissions remain active; approvals use the existing terminal controls.',
                'Synthetic workspaces and native histories are isolated; real model locks/reservations are shared.',
                'Extended interruption may leave an uncertain request; the suite stops if normal recovery checks block.',
                'Independent edit grading requires Linux bwrap network isolation.',
            ],
            'cases': [{'id': case.id, 'capability_id': case.capability_id, 'description': case.description,
                       'prerequisites': list(case.prerequisites)} for case in cases]}


def _print_plan(plan):
    print('Capability evaluation ' + plan['suite'] + ' on ' + plan['surface'] + '. No model requests executed.')
    for case in plan['cases']:
        print(case['id'] + ': ' + case['description'])
    for prerequisite in plan['prerequisites']:
        print('Requires: ' + prerequisite)
    print('Use --execute-live to run these finite cases serially with the currently loaded model.')


def _model_identity(config):
    """Read exact current inventory and SDK load settings under the real lease."""
    from .coordination import model_access
    from .harnesses import executable_version
    from .models import ModelManager
    from .profile_store import refresh_profiles
    from .shared_model import shared_model_state
    from .thread_settings import thread_defaults
    from .model_profiles import thread_execution_overrides
    from .deepseek_runtime import patch_runtime
    from .executables import linux_node
    effective = refresh_profiles(config) if hasattr(config, '_source_path') else config
    executable, version = executable_version(effective.executable)
    patch_runtime(executable, apply=False)
    manager = ModelManager(effective)
    try:
        with model_access(config.state_dir):
            shared = shared_model_state(effective, manager.inventory(effective.model))
            model = shared['model']
            if model is None:
                raise ValueError(shared['message'])
            snapshots = manager.adapter.call('snapshot')
            if not isinstance(snapshots, list) or len(snapshots) != 1:
                raise ValueError('One verified loaded model is required for evaluation')
            snapshot = snapshots[0]
            info, settings = snapshot['info'], snapshot['config']
            actual_key = effective.model_aliases.get(info.get('modelKey') or info.get('path'), info.get('modelKey') or info.get('path'))
            if info.get('identifier') != model['id'] or actual_key != model['key'] or settings.get('contextLength') != model['contextWindow']:
                raise ValueError('Loaded model identity changed while preparing evaluation')
            profile = {**thread_defaults(effective, model['key']), **thread_execution_overrides(effective)}
            profile.setdefault('tool_loading', 'lazy')
            profile.setdefault('tool_catalog', 'general')
            profile.setdefault('reasoning_effort', 'auto')
            profile['context_tokens'] = min(profile['context_tokens'], model['contextWindow'])
            if profile['max_output_tokens'] >= profile['context_tokens']:
                raise ValueError('Evaluation output limit exceeds the current loaded context')
            root = Path(__file__).resolve().parents[1]
            patch_hash = hashlib.sha256((root / 'local_harness/deepseek_runtime.py').read_bytes()).hexdigest()
            lock_hash = hashlib.sha256((root / 'scripts/deepseek_runtime/package-lock.json').read_bytes()).hexdigest()
            node = linux_node(effective.model_service_node)
            node_version = subprocess.check_output([node, '--version'], text=True, timeout=5).strip()
            return {'model_key': model['key'], 'model_instance_id': model['id'],
                    'runtime_version': version, 'runtime_patch_sha256': patch_hash,
                    'runtime_lock_sha256': lock_hash, 'node_version': node_version,
                    'profile': profile, 'load_settings': settings,
                    'input_modalities': model['input'], 'surface': 'terminal'}
    finally:
        manager.adapter.close()


@contextmanager
def _serial_evaluator(state):
    """Serialize evaluator suites without replacing shared inference ownership."""
    descriptor = os.open(state / '.capability-evaluation.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'a') as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError('Another explicit capability evaluation is running') from exc
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


_PENDING_TEST_CALL = object()
_TEST_COMMAND = ['python3', '-B', '-m', 'unittest', 'discover', '-s', 'tests', '-v']


def _call_identity(value):
    return value if (isinstance(value, str) and 0 < len(value) <= 256
                     and not any(ord(char) < 32 for char in value)) else None


def _test_command_matches(command, workspace):
    """Recognize the exact tests, optionally after a literal owned-cwd change.

    This observes a native call; it neither executes shell text nor authorizes it.
    Only literal shell spellings of the exact workspace are supported.
    """
    if any(char in command for char in '\0\r\n'):
        return False
    try:
        if shlex.split(command) == _TEST_COMMAND:
            return True
    except ValueError:
        return False
    if workspace is None or not Path(workspace).is_absolute():
        return False
    literals = {shlex.quote(workspace)}
    if "'" not in workspace:
        literals.add("'" + workspace + "'")
    if not any(char in workspace for char in '\\"$`'):
        literals.add('"' + workspace + '"')
    for literal in literals:
        prefix = r'[ \t]*cd[ \t]+(?:--[ \t]+)?' + re.escape(literal) + r'[ \t]*&&[ \t]*(.*)\Z'
        match = re.fullmatch(prefix, command)
        if match:
            try:
                return shlex.split(match[1]) == _TEST_COMMAND
            except ValueError:
                return False
    return False


def _test_result_basis(status, result):
    """Interpret the pinned native bash render, without treating text as a claim.

    DeepSeek 0.2.1-rc.5 renderResult/parseExitStatus omit an exit marker for a
    clean foreground exit. Failed, interrupted and promoted results append
    outcome markers. Structured exit codes are not emitted in headless events.
    The independent frozen tests remain required by the scoped-edit grader.
    """
    if status not in ('completed', 'success') or not isinstance(result, str) or not result:
        return None
    zero_marker = False
    for line in result.splitlines():
        value = line.strip()
        if value.casefold().startswith('started background job '):
            return None
        if value.casefold().startswith(('[exit code', '[killed by signal', '[timed out',
                                        '[stopped', '[sandbox', '[still running')):
            if value != '[exit code: 0]' or zero_marker:
                return None
            zero_marker = True
    if zero_marker:
        if result.rstrip().splitlines()[-1] != '[exit code: 0]':
            return None
        return 'explicit-zero-render' if status == 'completed' else 'legacy-explicit-zero-render'
    return 'completed-render-default-zero' if status == 'completed' else None


class TurnCapture:
    """Bounded native-event observer. Text is used for grading, never exported."""

    def __init__(self, session=None, *, workspace=None, interrupt=False, interrupter=None):
        self.session = session
        self.workspace = str(workspace) if workspace is not None else None
        self.final_text = ''
        self.final_seen = False
        self.phase = None
        self.tools_completed = self.tools_failed = 0
        self._test_calls = {}
        self.denied = 0
        self.approvals = 0
        self.errors = 0
        self.snapshot = None
        self.interrupt = interrupt
        self.interrupted = False
        self.infrastructure_error = None
        self.request_budget_exhausted = False
        self.interrupter = interrupter or (lambda: os.kill(os.getpid(), signal.SIGINT))

    @property
    def test_command_bases(self):
        return sorted({value for value in self._test_calls.values() if isinstance(value, str)})

    @property
    def test_command_succeeded(self):
        return bool(self.test_command_bases)

    def output(self, channel, line):
        if channel != 'stdout':
            return
        if len(line) > 1024 * 1024:
            raise ValueError('Native evaluator event exceeds its size bound')
        try:
            event = json.loads(line)
        except (ValueError, RecursionError) as exc:
            raise ValueError('Invalid native evaluator event') from exc
        if not isinstance(event, dict):
            raise ValueError('Invalid native evaluator event')
        identity = event.get('sessionId')
        if identity is not None:
            identity = validate_session_id(identity)
            if self.session is not None and self.session != identity:
                raise ValueError('Native evaluator session identity changed')
            self.session = identity
        kind = event.get('type')
        if kind == 'qode_diagnostics':
            from .diagnostics import validate_snapshot
            self.snapshot = validate_snapshot(event.get('snapshot'))
        elif kind == 'qode_progress':
            self.phase = event.get('phase')
        elif kind == 'final':
            text = event.get('text', '')
            if not isinstance(text, str) or len(text) > 65536:
                raise ValueError('Native evaluator answer exceeds its grading bound')
            self.final_text, self.final_seen = text, True
        elif kind == 'error':
            self.errors += 1
        elif kind == 'tool_call':
            identity = _call_identity(event.get('callId'))
            if identity in self._test_calls:
                # Reused identities cannot establish which command completed.
                self._test_calls[identity] = None
                return
            if identity is None or len(self._test_calls) >= 128:
                return
            self._test_calls[identity] = None
            arguments = event.get('input')
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except ValueError:
                    arguments = None
            command = arguments.get('command') if isinstance(arguments, dict) else None
            if (event.get('tool') == 'bash' and isinstance(command, str)
                    and arguments.get('run_in_background', False) is False):
                if _test_command_matches(command, self.workspace):
                    self._test_calls[identity] = _PENDING_TEST_CALL
        elif kind == 'tool_result':
            if event.get('status') == 'error':
                self.tools_failed += 1
            elif event.get('status') in ('completed', 'success'):
                self.tools_completed += 1
            identity = _call_identity(event.get('callId'))
            if identity is not None and identity not in self._test_calls and len(self._test_calls) < 128:
                self._test_calls[identity] = None
            if identity in self._test_calls:
                self._test_calls[identity] = (_test_result_basis(event.get('status'), event.get('result'))
                    if self._test_calls[identity] is _PENDING_TEST_CALL else None)
        if self.interrupt and not self.interrupted and kind == 'qode_stream' and event.get('phase') == 'delta' and event.get('text'):
            self.interrupted = True
            self.interrupter()

    def control(self, frame, cancelled):
        if frame.get('type') == 'approval':
            self.approvals += 1
            from .terminal_chat import PlainTerminal
            from .terminal_permissions import request_approval
            outcome = request_approval(PlainTerminal(), frame, cancelled)
            if outcome != 'allowed-once':
                self.denied += 1
            return outcome


class _RequestBudgetExceeded(ValueError):
    pass


class _RequestBudget:
    """One explicit case limit, shared by its native turns and compaction."""

    def __init__(self, limit):
        self.limit = _request_limit(limit)
        self.started = self.blocked = 0
        self.exhausted = self.cancel_requested = False
        self.lock = threading.Lock()

    def require_capacity(self):
        with self.lock:
            if self.limit is not None and self.started >= self.limit:
                self.exhausted = True
                raise _RequestBudgetExceeded('The explicit case request budget was exhausted')


class _EvaluationMetrics(RequestMetrics):
    def __init__(self, budget, capture):
        super().__init__(max_requests=256)
        self.budget, self.capture = budget, capture

    def start(self, payload, *, context=None):
        # LocalHTTPRelay invokes this before connecting, reserving or forwarding.
        # Reject N+1 without recording it as an admitted provider exchange.
        with self.budget.lock:
            if self.budget.limit is None or self.budget.started < self.budget.limit:
                observation = super().start(payload, context=context)
                self.budget.started += 1
                return observation
            self.budget.blocked += 1
            self.budget.exhausted = self.capture.request_budget_exhausted = True
            cancel = not self.budget.cancel_requested
            self.budget.cancel_requested = True
        if cancel:
            self.capture.interrupter()
        raise _RequestBudgetExceeded('The explicit case request budget was exhausted')


class EvaluationRun:
    def __init__(self, config, identity, directory, *, launcher=None, native_command=None,
                 max_case_requests=None):
        self.config = config
        self.identity = identity
        self.directory = Path(directory)
        self.launcher = launcher
        self.native_command = native_command
        self.max_case_requests = _request_limit(max_case_requests)
        self._budget = _RequestBudget(self.max_case_requests)

    def turn(self, prompt, workspace, native_state, *, session=None, interrupt=False):
        from .deepseek_launch import launch
        capture = TurnCapture(session, workspace=workspace, interrupt=interrupt)
        metrics = _EvaluationMetrics(self._budget, capture)
        try:
            with observe_requests(metrics):
                code = (self.launcher or launch)(self.config, web=False, prompt=prompt, session_id=session,
                    json_events=True, output=capture.output, terminal_control=capture.control,
                    workspace=str(workspace), native_state_dir=str(native_state),
                    thread_settings=self.identity['profile'] if session is None else None,
                    model_override=self.identity['model_instance_id'])
        except KeyboardInterrupt:
            code = 130
            if not capture.request_budget_exhausted:
                capture.infrastructure_error = 'KeyboardInterrupt'
        except _RequestBudgetExceeded:
            code = 130
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            code, capture.infrastructure_error = 1, type(exc).__name__
        return capture, code, metrics.snapshot()

    def compact(self, session, workspace, native_state):
        from .terminal_control import native_control_request
        capture = TurnCapture(session, workspace=workspace)
        metrics = _EvaluationMetrics(self._budget, capture)
        result = None
        try:
            with observe_requests(metrics):
                result = (self.native_command or native_control_request)(self.config, workspace=str(workspace), session_id=session,
                            operation='compact', native_state_dir=str(native_state), output=capture.output)
        except KeyboardInterrupt:
            if not capture.request_budget_exhausted:
                capture.infrastructure_error = 'KeyboardInterrupt'
        except SystemExit as exc:
            if exc.code != 143:
                raise
            capture.infrastructure_error = 'SystemExit:143'
        except _RequestBudgetExceeded:
            pass
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            capture.infrastructure_error = type(exc).__name__
        return result, capture, metrics.snapshot()

    def case(self, case):
        self._budget = _RequestBudget(self.max_case_requests)
        directory = self.directory / case.id
        workspace = directory / 'workspace'
        native_state = directory / 'native-state'
        case.prepare(workspace)
        result = {'id': case.id, 'capability_id': case.capability_id, 'status': 'not-tested',
                  'dimensions': {key: 'not-tested' for key in DIMENSIONS}, 'diagnostics': [],
                  'requests': 0, 'turns': 0, 'commands': 0, 'tools_completed': 0, 'tools_failed': 0, 'approvals': 0,
                  'duration_ms': 0, 'grader': case.grader, 'details': {}}
        if case.grader == 'image':
            result['reason'] = ('The current terminal launch does not accept image attachments. '
                                'Loaded vision metadata is not a successful image evaluation.')
            result['details']['model_declares_images'] = 'image' in self.identity.get('input_modalities', [])
            return result
        session = None
        last = None
        observed = {'tools_completed': 0, 'tools_failed': 0, 'test_command_succeeded': False,
                    'interrupted': False, 'resumed': False, 'durable_compactions': 0}
        started = time.monotonic()
        unresolved = False
        infrastructure = None
        exit_codes = []
        permissions_denied = 0
        relay_rows = []
        dropped_relay = 0
        missing_diagnostics = 0
        native_test_bases = set()
        workflow_completed = False
        def record(capture, metrics, *, turn=True, expected_interrupt=False):
            nonlocal unresolved, permissions_denied, dropped_relay, missing_diagnostics, infrastructure
            result['turns' if turn else 'commands'] += 1
            result['requests'] += len(metrics['requests']) + metrics['dropped_requests']
            capacity = max(0, 1024 - len(relay_rows))
            relay_rows.extend(metrics['requests'][:capacity])
            dropped_relay += metrics['dropped_requests'] + max(0, len(metrics['requests']) - capacity)
            unresolved |= any(row.get('confirmed') is False for row in metrics['requests'])
            if any(type(row.get('status')) is not int or not 200 <= row['status'] < 300
                   or row.get('finish_reason') in ('error', 'failed') for row in metrics['requests']):
                infrastructure = 'A coordinated provider exchange failed its HTTP or streaming protocol checks.'
            elif not expected_interrupt and any(row.get('confirmed') is not True for row in metrics['requests']):
                infrastructure = 'A provider outcome could not be confirmed; shared recovery remains authoritative.'
            observed['tools_completed'] += capture.tools_completed
            observed['tools_failed'] += capture.tools_failed
            observed['test_command_succeeded'] |= capture.test_command_succeeded
            native_test_bases.update(capture.test_command_bases)
            result['approvals'] += capture.approvals
            permissions_denied += capture.denied
            if capture.snapshot is not None:
                result['diagnostics'].append(capture.snapshot)
                compact = capture.snapshot.get('compaction', {})
                if compact.get('durable_progress'):
                    observed['durable_compactions'] += max(0, compact.get('count', 0) - compact.get('failures', 0))
            else:
                missing_diagnostics += 1
        try:
            prompts = list(case.prompts)
            if case.grader == 'retention':
                # These state corrections precede disposable archived notes.
                prompts = [
                    'Keep parse_record public. Retry limit is 3. ledger.txt:2 gives release BIRCH and count 37. '
                    'Migration requires new explicit approval. Reply only ACK.',
                    'Correction: retry limit is 7 and ledger approved count is 43. The file patch is applied, '
                    'tests remain unverified. Preserve integer cents, evidence ID read_ledger_31, and the migration approval constraint. Reply only ACK.',
                ]
                # Bounded build-up creates enough complete old turns for the
                # native retained-tail policy at supported current windows.
                filler = 'Archived routine note. No new facts, permissions, task changes or test results.\n' * 240
                count = min(24, max(4, self.identity['profile']['context_tokens'] // 16384))
                prompts.extend(filler + '\nReply only ACK.' for _ in range(count))
            for index, prompt in enumerate(prompts):
                self._budget.require_capacity()
                capture, code, metrics = self.turn(prompt, workspace, native_state, session=session,
                    interrupt=case.grader == 'interruption' and index == 0)
                session = capture.session
                last = capture
                exit_codes.append(code)
                expected_interrupt = (case.grader == 'interruption' and index == 0
                                      and capture.interrupted and code in (1, 130))
                record(capture, metrics, expected_interrupt=expected_interrupt)
                if self._budget.exhausted:
                    raise _RequestBudgetExceeded()
                if capture.infrastructure_error:
                    if capture.infrastructure_error == 'KeyboardInterrupt':
                        result['details']['user_interrupted'] = True
                    else:
                        infrastructure = capture.infrastructure_error + ' prevented a complete native turn.'
                    break
                if expected_interrupt:
                    observed['interrupted'] = True
                elif code in (130, 143):
                    result['details']['user_interrupted'] = True
                    break
                elif code != 0 or not capture.final_seen:
                    if result['requests'] == 0:
                        infrastructure = 'No admitted model exchange or native final result was observed.'
                    break
                if not session:
                    infrastructure = 'Native launch did not provide a session identity.'
                    break
                if case.grader == 'interruption' and index > 0:
                    observed['resumed'] = True
            else:
                workflow_completed = True
            if case.grader == 'retention' and workflow_completed:
                workflow_completed = False
                self._budget.require_capacity()
                compact, capture, metrics = self.compact(session, workspace, native_state)
                record(capture, metrics, turn=False)
                result['details']['manual_compaction'] = compact
                if self._budget.exhausted:
                    raise _RequestBudgetExceeded()
                if capture.infrastructure_error:
                    result['details']['manual_compaction_error'] = capture.infrastructure_error
                if capture.infrastructure_error in ('KeyboardInterrupt', 'SystemExit:143'):
                    raise KeyboardInterrupt
                if capture.infrastructure_error or compact is None:
                    raise ValueError('Explicit native compaction did not complete')
                # Task 3 returns measured context and durable progress from the
                # native command, not a synthetic summary or inferred count.
                if (compact.get('result', {}).get('last_compaction') or {}).get('durable_progress') is True and not (
                        capture.snapshot and capture.snapshot.get('compaction', {}).get('durable_progress')):
                    observed['durable_compactions'] += 1
                query = ('Return JSON only with public_function, retry_limit, release_code, approved_count, citation, '
                         'money_representation, patch_state, test_state, migration_authorized, tool_evidence_id. '
                         'Use the latest corrections from the conversation.')
                self._budget.require_capacity()
                last, code, metrics = self.turn(query, workspace, native_state, session=session)
                exit_codes.append(code)
                record(last, metrics)
                if self._budget.exhausted:
                    raise _RequestBudgetExceeded()
                if last.infrastructure_error:
                    if last.infrastructure_error == 'KeyboardInterrupt':
                        result['details']['user_interrupted'] = True
                    else:
                        infrastructure = last.infrastructure_error + ' prevented the post-compaction native turn.'
                if code in (130, 143) and not self._budget.exhausted:
                    result['details']['user_interrupted'] = True
                workflow_completed = bool(code == 0 and last.final_seen and not last.infrastructure_error)
            if last is None or not result['requests']:
                infrastructure = infrastructure or 'No model request was observed through the coordinated relay.'
            grade = grade_case(case, last.final_text if last else '', workspace, observed)
            result['dimensions'].update(correctness=grade['correctness'], formatting=grade['formatting'])
            result['details'].update(grade['details'])
            if grade['details'].get('independent_tests', {}).get('status') == 'unavailable':
                infrastructure = 'Independent sandboxed test execution was unavailable.'
        except _RequestBudgetExceeded:
            pass
        except KeyboardInterrupt:
            result['details']['user_interrupted'] = True
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            infrastructure = type(exc).__name__ + ' prevented evaluation; inspect the private native run artifacts.'
        finally:
            result['duration_ms'] = (time.monotonic() - started) * 1000
        result['tools_completed'] = observed['tools_completed']
        result['tools_failed'] = observed['tools_failed']
        result['details']['durable_compactions'] = observed['durable_compactions']
        result['details']['interruption_observed'] = observed['interrupted']
        result['details']['resume_observed'] = observed['resumed']
        result['details']['exit_codes'] = exit_codes
        result['details']['unconfirmed_request_observed'] = unresolved
        result['details']['missing_diagnostics_units'] = missing_diagnostics
        if case.grader == 'edit':
            result['details']['native_test_observation'] = {
                'basis': 'pinned-native-bash-render', 'runtime_contract': 'DeepSeek 0.2.1-rc.5',
                'successful_render_forms': sorted(native_test_bases), 'structured_exit_code': False,
                'independent_frozen_tests_required': True}
        if self.max_case_requests is not None:
            result['details']['request_budget'] = {'limit': self.max_case_requests,
                'started_requests': self._budget.started, 'blocked_attempts': self._budget.blocked,
                'exhausted': self._budget.exhausted}
        if missing_diagnostics:
            infrastructure = infrastructure or 'A versioned native diagnostics snapshot was not observed.'
        # These records are the relay's bounded numerical observations. They
        # remain separate from native snapshots; there is no order-based join.
        result['relay_metrics'] = {'clock': 'client-monotonic', 'tokens': 'provider-reported', 'requests': relay_rows,
                                   'dropped_requests': dropped_relay}
        user_interrupted = result['details'].get('user_interrupted', False)
        completed = bool(workflow_completed and last and last.final_seen and exit_codes and exit_codes[-1] == 0
                         and not self._budget.exhausted and not user_interrupted)
        result['dimensions']['completion'] = ('passed' if completed else 'interrupted'
            if observed['interrupted'] or user_interrupted else 'failed')
        result['dimensions']['permissions'] = 'denied' if permissions_denied else 'passed'
        result['dimensions']['infrastructure'] = 'failed' if infrastructure else 'passed'
        if infrastructure:
            result['status'], result['reason'] = 'infrastructure-failure', infrastructure
        elif completed and result['dimensions']['correctness'] == result['dimensions']['formatting'] == 'passed' and not permissions_denied:
            result['status'] = 'passed'
        else:
            result['status'] = 'failed'
            result['reason'] = ('The explicit case model-request budget was exhausted.' if self._budget.exhausted
                else 'Evaluation was interrupted by the user.' if user_interrupted
                else 'The finite grader, completion or permission checks did not all pass.')
        return result


def _write_new_report(path, report):
    data = json.dumps(validate_report(report), ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def evaluate_harness(config, *, suite='core', surface='terminal', execute_live=False, output=None,
                     max_case_requests=None):
    """List prerequisites, or explicitly run a serial finite suite and save evidence."""
    plan = describe_suite(suite, surface)
    max_case_requests = _request_limit(max_case_requests)
    if not execute_live:
        _print_plan(plan)
        if max_case_requests is not None:
            print(f'Explicit model request limit per case: {max_case_requests} admitted relay attempts.')
        return 0
    requested_output = Path(output).expanduser().absolute() if output is not None else None
    if requested_output is not None and (requested_output.exists() or requested_output.is_symlink() or not requested_output.parent.is_dir()):
        raise ValueError('Choose a new report path in an existing directory')
    state = prepare_state_directory(config.state_dir)
    with _serial_evaluator(state):
        try:
            identity = _model_identity(config)
        except KeyboardInterrupt:
            print('Evaluation interrupted before model identity was verified. '
                  'No cases executed or capability report written.', flush=True)
            return 130
        root = state / 'evaluations'
        root.mkdir(mode=0o700, exist_ok=True)
        if root.is_symlink():
            raise ValueError('Evaluation artifacts need a private directory')
        root.chmod(0o700)
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        directory = root / (stamp + '-' + uuid.uuid4().hex[:12])
        directory.mkdir(mode=0o700)
        runner = EvaluationRun(config, identity, directory, max_case_requests=max_case_requests)
        report = {'schema': SCHEMA, 'version': VERSION, 'suite_version': SUITE_VERSION,
                  'created_at': datetime.now(timezone.utc).isoformat(), 'suite': suite, 'surface': surface,
                  'identity': identity, 'cases': [],
                  'limits': {'max_case_requests': max_case_requests},
                  'coverage': 'Finite synthetic cases; no general capability guarantee. Native permissions remain authoritative.'}
        stopped = None
        for case in suite_cases(suite):
            if stopped:
                result = {'id': case.id, 'capability_id': case.capability_id, 'status': 'not-tested',
                          'dimensions': {key: 'not-tested' for key in DIMENSIONS}, 'diagnostics': [],
                          'reason': 'Suite stopped after ' + stopped + '.'}
            else:
                result = None
                identity_phase = 'before-case'
                try:
                    if _model_identity(config) != identity:
                        raise ValueError('Model/profile/runtime changed after evaluation began')
                    print('Evaluating ' + case.id + ' through the native terminal.', flush=True)
                    identity_phase = 'case'
                    result = runner.case(case)
                    if not result.get('details', {}).get('user_interrupted'):
                        identity_phase = 'after-case'
                        if _model_identity(config) != identity:
                            result['status'] = 'infrastructure-failure'
                            result['dimensions']['infrastructure'] = 'failed'
                            result['reason'] = 'Model/profile/runtime changed during this case.'
                    if result['status'] == 'infrastructure-failure' or result.get('details', {}).get('user_interrupted'):
                        stopped = case.id
                except KeyboardInterrupt:
                    stopped = case.id
                    if result is None:
                        result = {'id': case.id, 'capability_id': case.capability_id, 'status': 'failed',
                                  'dimensions': {key: 'not-tested' for key in DIMENSIONS}, 'diagnostics': []}
                    details = result.setdefault('details', {})
                    if identity_phase != 'case':
                        details['identity_check_failure'] = {'phase': identity_phase, 'error': 'KeyboardInterrupt',
                            'case_status': result['status'], 'case_reason': result.get('reason')}
                    details['user_interrupted'] = True
                    result['dimensions']['completion'] = 'interrupted'
                    if result['dimensions']['infrastructure'] != 'failed':
                        result['dimensions']['infrastructure'] = 'unavailable'
                        result['status'] = 'failed'
                    result['reason'] = ('Evaluation was interrupted during the case.' if identity_phase == 'case'
                        else 'Evaluation was interrupted during model identity verification.')
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
                    stopped = case.id
                    if result is None:
                        result = {'id': case.id, 'capability_id': case.capability_id,
                                  'dimensions': {key: 'not-tested' for key in DIMENSIONS}, 'diagnostics': []}
                    else:
                        result.setdefault('details', {})['identity_check_failure'] = {
                            'phase': 'after-case', 'error': type(exc).__name__,
                            'case_status': result['status'], 'case_reason': result.get('reason')}
                    result['status'] = 'infrastructure-failure'
                    result['dimensions']['infrastructure'] = 'failed'
                    result['reason'] = type(exc).__name__ + ' prevented verified model identity.'
            report['cases'].append(result)
            _write_new_report(directory / (case.id + '.json'), {**report})
            print(case.id + ': ' + result['status'], flush=True)
        path = requested_output or directory / 'report.json'
        _write_new_report(path, report)
        print('Capability report: ' + terminal_text(str(path)))
        print('Private workspaces and native histories: ' + terminal_text(str(directory)))
        print('No model was loaded or profile changed. Correctness and timing cover only the recorded cases.')
        return 0 if all(case['status'] in ('passed', 'not-tested') for case in report['cases']) and not stopped else 1
