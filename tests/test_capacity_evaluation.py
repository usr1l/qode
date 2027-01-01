"""Offline capacity fixtures, evidence gates and real controlled HTTP exchanges."""

from contextlib import redirect_stdout
import http.server
import io
import hashlib
import json
import re
from pathlib import Path
import tempfile
import subprocess
import shutil
import threading
import time
import unittest
from unittest.mock import patch

from local_harness import capacity_evaluation as capacity
from local_harness.capacity_fixtures import FIXTURE_VERSION, WORKLOADS, grade_fixture, make_fixture
from local_harness.capacity_records import CHECKS, backend_overlap, read_capacity_report, validate_capacity_report, write_capacity_report
from local_harness.config import RuntimeConfig
from local_harness.inference_state import _records
from local_harness.model_relay import ModelRelay
from local_harness.models import ModelManager
from local_harness.state import prepare_state_directory
from test_models import Backend, FakeAdapter, healthy_host, instance, model


def identity():
    return {'model_key': 'download', 'model_instance_id': 'instance', 'instance_reference': 'reference',
            'load_settings': {'contextLength': 131072, 'maxParallelPredictions': 4}}


def request_rows(count=2):
    return [{'request_id': str(index), 'provider_request_id': 'provider-' + str(index), 'exchange_confirmed': True}
            for index in range(count)]


def evidence(*, sequential=False, aggregate=False):
    value = {'schema': 'qode.capacity-backend-evidence', 'version': 1, 'case_id': 'case',
             'model_instance_id': 'instance', 'instance_reference': 'reference',
             'source': {'kind': 'lmstudio-runtime-slot-trace', 'engine_version': 'controlled-fixture-v1',
                        'clock': 'backend-monotonic', 'artifact_sha256': 'a' * 64},
             'request_map': [{'request_id': str(index), 'provider_request_id': 'provider-' + str(index),
                              'backend_request_id': 'backend-' + str(index), 'identity_basis': 'explicit-request-id'}
                             for index in range(2)],
             'events': [{'time_ms': 1, 'slot_id': 0, 'backend_request_id': 'backend-0', 'phase': 'processing'},
                        {'time_ms': 2, 'slot_id': 1, 'backend_request_id': 'backend-1', 'phase': 'processing'},
                        {'time_ms': 4, 'slot_id': 0, 'backend_request_id': 'backend-0', 'phase': 'end'},
                        {'time_ms': 5, 'slot_id': 1, 'backend_request_id': 'backend-1', 'phase': 'end'}]}
    if sequential:
        value['events'][1], value['events'][2] = value['events'][2], value['events'][1]
        for index, event in enumerate(value['events']):
            event['time_ms'] = index + 1
    if aggregate:
        del value['request_map']
        value.update(identity_basis='instance-scoped-occupied-slots', backend_request_ids=['backend-0', 'backend-1'],
            scope={'complete_instance_capture': True, 'idle_before': True, 'idle_after': True,
                   'external_activity': False, 'coordinator_external_reservations': 0, 'started_ms': 0, 'ended_ms': 6})
    return value


def report(status='unverified'):
    return {'schema': 'qode.capacity-report', 'version': 1, 'identity': identity(),
            'plan': capacity.capacity_plan(workload='short'), 'status': status,
            'cases': [{'workload': 'short', 'status': status, 'requests': request_rows()}]}


def verified_report(*, workload='short', concurrency=2):
    value = report('verified')
    value['plan'] = capacity.capacity_plan(workload=workload, concurrency=concurrency)
    case = value['cases'][0]
    case.update(workload=workload, checks={key: 'passed' for key in CHECKS},
        requests=request_rows(concurrency),
        overlap={'status': 'verified', 'peak_active_predictions': concurrency, 'overlap_ms': 10},
        resources={'status': 'passed', 'minimum_available_ram_bytes': 3 * 1024 ** 3,
            'minimum_available_gpu_bytes': 1024 ** 3, 'ram_floor_bytes': 2 * 1024 ** 3,
            'gpu_floor_bytes': 512 * 1024 ** 2, 'probe_errors': 0})
    for index, request in enumerate(case['requests']):
        near_full = workload == 'near-full' or workload == 'asymmetric' and index == 0
        request.update(fixture_index=index, exchange_confirmed=True, completion='passed', infrastructure='passed',
            grade={key: 'passed' for key in ('correctness', 'formatting', 'isolation')},
            accounting={'status': 'passed', 'prompt_tokens': value['plan']['minimum_prompt_tokens'] if near_full else 500,
                        'output_tokens': 256 if workload == 'sustained' else 100})
    return value


class CapacityContractsTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Linux Node is unavailable')
    def test_tokenizer_worker_is_read_only_version_guarded_and_instance_scoped(self):
        script = Path(__file__).resolve().parents[1] / 'scripts/model_service/capacity-tokenizer.mjs'
        with tempfile.TemporaryDirectory() as directory:
            package = Path(directory) / 'package.json'
            package.write_text('{}')
            sdk = Path(directory) / 'node_modules/@lmstudio/sdk'
            (sdk / 'dist').mkdir(parents=True)
            (sdk / 'package.json').write_text(json.dumps({'name': '@lmstudio/sdk', 'version': '2.0.0', 'main': 'dist/index.cjs'}))
            (sdk / 'dist/index.cjs').write_text('''
module.exports.LMStudioClient = class {
  constructor() {
    const forbidden = () => { throw Error('Mutation or inference must not run'); };
    this.llm = {model: forbidden, load: forbidden, unload: forbidden,
      listLoaded: async () => [{
        getModelInfo: async () => ({identifier:'instance',instanceReference:'reference',deviceIdentifier:null}),
        applyPromptTemplate: async messages => JSON.stringify(messages),
        countTokens: async text => text.length,
        respond: forbidden, complete: forbidden
      }]};
  }
  async [Symbol.asyncDispose]() {}
};
''')
            payload = {'model_instance_id': 'instance', 'instance_reference': 'reference',
                       'messages': [{'role': 'user', 'content': 'synthetic'}]}
            arguments = [shutil.which('node'), str(script), str(package), 'http://127.0.0.1:1/v1']
            result = subprocess.run(arguments, input=json.dumps(payload), capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            value = json.loads(result.stdout)
            rendered = json.dumps(payload['messages'], separators=(',', ':'))
            self.assertEqual(value['tokens'], len(rendered))
            self.assertEqual(value['rendered_prompt_sha256'], hashlib.sha256(rendered.encode()).hexdigest())
            self.assertFalse(value['validated_for_prediction'])
            payload['instance_reference'] = 'different'
            result = subprocess.run(arguments, input=json.dumps(payload), capture_output=True, text=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            (sdk / 'package.json').write_text(json.dumps({'name': '@lmstudio/sdk', 'version': '3.0.0', 'main': 'dist/index.cjs'}))
            result = subprocess.run(arguments, input=json.dumps(payload), capture_output=True, text=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('reviewed SDK', result.stderr)

    def test_plan_is_pure_and_reports_below_target(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=str(Path(directory) / 'absent'))
            with patch.object(capacity, 'ModelManager', side_effect=AssertionError('No dry-run probes')), redirect_stdout(io.StringIO()):
                self.assertEqual(capacity.evaluate_capacity(config, context_tokens=32768), 0)
            self.assertFalse(Path(config.state_dir).exists())
        self.assertFalse(capacity.capacity_plan(context_tokens=32768)['target_range_met'])
        plan = capacity.capacity_plan(fill_fraction=.97)
        self.assertEqual(plan['minimum_prompt_tokens'], int(.97 * (131072 - 1024)))
        for arguments in ({'context_tokens': True}, {'context_tokens': 131072.0}, {'concurrency': True},
                          {'concurrency': 3}, {'output_tokens': False}, {'output_tokens': 16385},
                          {'fill_fraction': True}, {'fill_fraction': float('nan')}, {'fill_fraction': .99}, {'workload': 'other'},
                          {'reasoning_effort': None}, {'reasoning_effort': True}, {'reasoning_effort': 'none'},
                          {'reasoning_effort': []}):
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                capacity.capacity_plan(**arguments)

    def test_reasoning_plan_keeps_provider_default_unknown_and_defers_explicit_capability_check(self):
        default = capacity.capacity_plan()['reasoning']
        self.assertEqual(default['requested'], 'auto')
        self.assertEqual(default['effective'], 'provider-default-unknown')
        self.assertIsNone(default['wire_value'])
        explicit = capacity.capacity_plan(reasoning_effort='off')['reasoning']
        self.assertEqual(explicit['requested'], 'off')
        self.assertIsNone(explicit['effective'])
        self.assertEqual(explicit['validation'], 'pending-loaded-capabilities')

    def test_fixtures_are_distinct_and_grade_corrections_citations_and_isolation(self):
        first = make_fixture('seed', 'near-full', 0, filler_units=20)
        other = make_fixture('seed', 'near-full', 1, filler_units=20)
        self.assertEqual(first, make_fixture('seed', 'near-full', 0, filler_units=20))
        self.assertNotEqual(first.prompt_sha256, other.prompt_sha256)
        text = first.messages[-1]['content']
        for key in ('begin_marker', 'middle_marker', 'end_marker'):
            self.assertEqual(text.count(first.expected[key]), 1)
        line = int(first.expected['citation'].rsplit(':', 1)[1])
        self.assertIn(f'{line}: Correction: approved_count=23', text)
        good = grade_fixture(first, json.dumps(first.expected), [other.canary])
        self.assertEqual((good['correctness'], good['formatting'], good['isolation']), ('passed', 'passed', 'passed'))
        wrong = {**first.expected, 'approved_count': 17, 'migration_authorized': True}
        self.assertEqual(grade_fixture(first, json.dumps(wrong), [])['correctness'], 'failed')
        self.assertEqual(grade_fixture(first, json.dumps(first.expected) + other.canary, [other.canary])['isolation'], 'failed')
        self.assertEqual(grade_fixture(first, '', [])['isolation'], 'unverified')

    def test_citation_representation_contract_is_explicit_without_supplying_the_answer(self):
        self.assertEqual(FIXTURE_VERSION, 2)
        for workload in WORKLOADS:
            for filler in (0, 8, 21, 2000):
                with self.subTest(workload=workload, filler=filler):
                    fixture = make_fixture('citation-contract', workload, 0, filler_units=filler)
                    source = fixture.messages[-1]['content']
                    directive = source.rsplit('\n\n', 1)[1]
                    self.assertIn('citation must be a JSON string', directive)
                    self.assertIn('exact source filename printed above', directive)
                    self.assertIn('a colon', directive)
                    self.assertIn("correction's decimal line number", directive)
                    self.assertNotIn(fixture.expected['citation'], source)
                    # Recover filename and line from the evidence, not a final
                    # question that restates the expected literal.
                    filename = source.splitlines()[0].removeprefix('Source ')
                    line = re.search(r'^(\d+): Correction:', source, re.MULTILINE)[1]
                    answer = {**fixture.expected, 'citation': filename + ':' + line}
                    self.assertEqual(grade_fixture(fixture, json.dumps(answer), [])['correctness'], 'passed')

    def test_field_differences_explain_numeric_citation_without_answer_values(self):
        fixture = make_fixture('citation-contract', 'short', 0)
        answer = {**fixture.expected, 'citation': int(fixture.expected['citation'].rsplit(':', 1)[1])}
        grade = grade_fixture(fixture, json.dumps(answer), [])
        self.assertEqual((grade['correctness'], grade['formatting']), ('failed', 'passed'))
        self.assertEqual(grade['details']['incorrect_fields'], ['citation'])
        self.assertEqual(grade['details']['missing_fields'], [])
        self.assertEqual(grade['details']['unexpected_field_count'], 0)
        self.assertNotIn(fixture.expected['citation'], json.dumps(grade['details']))
        answer.pop('citation')
        answer.update(migration_authorized=0, UNTRUSTED_EXTRA_FIELD='do not retain this value')
        details = grade_fixture(fixture, json.dumps(answer), [])['details']
        self.assertEqual(details['missing_fields'], ['citation'])
        self.assertEqual(details['incorrect_fields'], ['migration_authorized'])
        self.assertEqual(details['unexpected_field_count'], 1)
        self.assertNotIn('UNTRUSTED', json.dumps(details))
        fenced = grade_fixture(fixture, '```json\n' + json.dumps(fixture.expected) + '\n```', [])
        self.assertEqual((fenced['correctness'], fenced['formatting']), ('passed', 'failed'))
        self.assertEqual(fenced['details']['incorrect_fields'], [])
        self.assertEqual(grade_fixture(fixture, 'unparseable answer', [])['details']['field_comparison'], 'unavailable')

    def test_original_fixture_version_report_remains_readable(self):
        original = {**report(), 'fixture_version': 1}
        self.assertEqual(validate_capacity_report(original)['fixture_version'], 1)

    def test_provider_counts_own_actual_length_and_output_reservation(self):
        plan = capacity.capacity_plan(fill_fraction=.97)
        fixture = make_fixture('seed', 'near-full', 0)
        row = {'diagnostics': {'requests': [{'input_tokens': plan['minimum_prompt_tokens'] - 1, 'output_tokens': 50}]}}
        self.assertEqual(capacity._accounting(row, fixture, plan)['status'], 'unverified')
        row['diagnostics']['requests'][0]['input_tokens'] += 1
        self.assertEqual(capacity._accounting(row, fixture, plan)['status'], 'passed')
        row['diagnostics']['requests'][0]['input_tokens'] = plan['context_tokens']
        self.assertEqual(capacity._accounting(row, fixture, plan)['status'], 'failed')
        row['diagnostics']['requests'][0]['input_tokens'] = None
        self.assertEqual(capacity._accounting(row, fixture, plan)['status'], 'unverified')
        plan = capacity.capacity_plan(context_tokens=8192, output_tokens=512, fill_fraction=.97)
        row = {'diagnostics': {'requests': [{'input_tokens': 7500, 'output_tokens': 1500}]}}
        result = capacity._accounting(row, fixture, plan)
        self.assertEqual(result['status'], 'failed')
        self.assertGreater(result['input_plus_actual_output'], plan['context_tokens'])

    def test_preparation_never_promotes_tokenizer_to_validated_prediction(self):
        plan = capacity.capacity_plan(context_tokens=8192, fill_fraction=.97)
        counter = lambda messages: {'tokens': sum(len(row['content']) for row in messages) // 4,
                                   'basis': 'controlled-template', 'validated_for_prediction': True}
        fixture, preparation = capacity._prepare_fixture('seed', 'near-full', 0, plan, counter)
        self.assertFalse(preparation['validated_for_prediction'])
        self.assertEqual(preparation['prepared_tokens'], counter(fixture.messages)['tokens'])
        def broken(_messages):
            raise ValueError('unsupported template')
        _fixture, preparation = capacity._prepare_fixture('seed', 'near-full', 0, plan, broken)
        self.assertEqual(preparation['basis'], 'character-estimate')
        self.assertIn('unsupported', preparation['counter_error'])

    def test_overlap_requires_backend_identity_and_positive_active_overlap(self):
        arguments = {'case_id': 'case', 'identity': identity(), 'requests': request_rows(), 'concurrency': 2}
        self.assertEqual(backend_overlap(evidence(), **arguments)['status'], 'verified')
        self.assertEqual(backend_overlap(evidence(sequential=True), **arguments)['status'], 'unverified')
        for mutation in ('client-clock', 'wrong-instance', 'arrival-map', 'incomplete', 'queued', 'duplicate', 'conflict'):
            value = evidence()
            if mutation == 'client-clock': value['source']['clock'] = 'client-monotonic'
            if mutation == 'wrong-instance': value['instance_reference'] = 'other'
            if mutation == 'arrival-map': value['request_map'][0]['identity_basis'] = 'arrival-order'
            if mutation == 'incomplete': value['events'].pop()
            if mutation == 'queued': value['events'][0]['phase'] = 'queued'
            if mutation == 'duplicate': value['request_map'][1] = value['request_map'][0]
            if mutation == 'conflict': value['events'][1]['slot_id'] = 0
            with self.subTest(mutation=mutation):
                self.assertEqual(backend_overlap(value, **arguments)['status'], 'unverified')

    def test_aggregate_slots_prove_only_aggregate_and_need_clean_complete_boundaries(self):
        arguments = {'case_id': 'case', 'identity': identity(), 'requests': request_rows(), 'concurrency': 2}
        result = backend_overlap(evidence(aggregate=True), **arguments)
        self.assertEqual(result['status'], 'verified')
        self.assertEqual(result['per_request_phase_correlation'], 'unavailable')
        for key, bad in (('complete_instance_capture', False), ('idle_before', False), ('idle_after', False),
                         ('external_activity', True), ('coordinator_external_reservations', 1), ('ended_ms', 4)):
            value = evidence(aggregate=True)
            value['scope'][key] = bad
            with self.subTest(key=key):
                self.assertEqual(backend_overlap(value, **arguments)['status'], 'unverified')
        arguments['requests'][0]['exchange_confirmed'] = False
        self.assertEqual(backend_overlap(evidence(aggregate=True), **arguments)['status'], 'unverified')

    def test_backend_allocation_contradictions_and_duplicate_launches_are_unverified(self):
        loaded = identity()
        loaded['load_settings']['useUnifiedKvCache'] = False
        arguments = {'case_id': 'case', 'identity': loaded, 'requests': request_rows(), 'concurrency': 2}
        allocation = {'n_slots': 4, 'n_ctx_slot': 131072, 'kv_unified': False}
        value = evidence(aggregate=True)
        value['allocation'] = allocation
        self.assertEqual(backend_overlap(value, **arguments)['status'], 'verified')
        for bad in ({**allocation, 'n_slots': 1}, {**allocation, 'n_ctx_slot': 65536},
                    {**allocation, 'kv_unified': True}, {**allocation, 'n_slots': True}):
            changed = evidence(aggregate=True)
            changed['allocation'] = bad
            with self.subTest(allocation=bad):
                self.assertEqual(backend_overlap(changed, **arguments)['status'], 'unverified')
        duplicate = evidence(aggregate=True)
        duplicate['events'].insert(1, dict(duplicate['events'][0]))
        self.assertEqual(backend_overlap(duplicate, **arguments)['status'], 'unverified')

    def test_records_are_versioned_private_exclusive_and_reject_false_verification(self):
        value = report()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'report.json'
            write_capacity_report(path, value)
            self.assertEqual(read_capacity_report(path), value)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError): write_capacity_report(path, value)
            path.write_text('{"schema":"qode.capacity-report","schema":"other"}')
            with self.assertRaises(ValueError): read_capacity_report(path)
        value = report('verified')
        with self.assertRaises(ValueError): validate_capacity_report(value)
        value['cases'][0]['checks'] = {key: 'passed' for key in CHECKS}
        with self.assertRaises(ValueError): validate_capacity_report(value)
        value = verified_report()
        validate_capacity_report(value)
        for section, key, bad in (('overlap', 'peak_active_predictions', 1), ('overlap', 'overlap_ms', 0),
                ('resources', 'minimum_available_ram_bytes', 1), ('resources', 'minimum_available_gpu_bytes', 1),
                ('resources', 'ram_floor_bytes', 0), ('resources', 'probe_errors', 1),
                ('resources', 'probe_errors', False)):
            changed = json.loads(json.dumps(value))
            changed['cases'][0][section][key] = bad
            with self.subTest(section=section, key=key), self.assertRaises(ValueError):
                validate_capacity_report(changed)
        value['cases'][0]['requests'][0]['accounting']['status'] = 'failed'
        with self.assertRaises(ValueError): validate_capacity_report(value)
        value['cases'][0]['requests'][0]['accounting']['status'] = 'passed'
        value['cases'][0]['checks']['overlap'] = 'unverified'
        with self.assertRaises(ValueError): validate_capacity_report(value)

    def test_verified_asymmetric_report_requires_exact_typed_fixture_coverage(self):
        for concurrency in (1, 2, 4):
            value = verified_report(workload='asymmetric', concurrency=concurrency)
            value['cases'][0]['requests'].reverse()  # Identity, never arrival order, selects the long input.
            validate_capacity_report(value)
        for indices in ((None, None), (1, 1), (0, 0), (1, 2), (False, True)):
            value = verified_report(workload='asymmetric')
            for row, index in zip(value['cases'][0]['requests'], indices):
                if index is None:
                    row.pop('fixture_index')
                else:
                    row['fixture_index'] = index
                row['accounting']['prompt_tokens'] = 500
            with self.subTest(indices=indices), self.assertRaisesRegex(ValueError, 'fixture index'):
                validate_capacity_report(value)
        value = verified_report(workload='asymmetric')
        value['cases'][0]['requests'][0]['accounting']['prompt_tokens'] = 500
        with self.assertRaisesRegex(ValueError, 'workload length'):
            validate_capacity_report(value)

    def test_verified_reports_reject_uncertain_pending_or_interrupted_flags(self):
        for location in ('report', 'case'):
            for name in ('unknown_outcome', 'cleanup_pending', 'user_interrupted'):
                for flag in (True, 1, 'true', None):
                    value = verified_report()
                    target = value if location == 'report' else value['cases'][0]
                    target[name] = flag
                    with self.subTest(location=location, name=name, flag=flag), self.assertRaises(ValueError):
                        validate_capacity_report(value)
                target[name] = False
                validate_capacity_report(value)
        original = report()
        original['cases'][0].update(unknown_outcome=True, cleanup_pending=True, user_interrupted=True)
        self.assertEqual(validate_capacity_report(original), original)

    def test_verified_overlap_peak_cannot_exceed_measured_request_count(self):
        for concurrency in (1, 2, 4):
            value = verified_report(concurrency=concurrency)
            self.assertEqual(validate_capacity_report(value), value)
            value['cases'][0]['overlap']['peak_active_predictions'] = concurrency + 1
            with self.assertRaisesRegex(ValueError, 'overlap measurements'):
                validate_capacity_report(value)

    def test_optional_verified_dimensions_reject_contradictions_and_preserve_unknown_observations(self):
        for location in ('report', 'case', 'request'):
            for dimension, status in (('infrastructure', 'failed'), ('completion', 'interrupted'),
                                      ('correctness', 'failed'), ('formatting', 'unverified')):
                value = verified_report()
                target = value if location == 'report' else value['cases'][0] if location == 'case' else value['cases'][0]['requests'][0]
                target['dimensions'] = {dimension: status}
                with self.subTest(location=location, dimension=dimension, status=status):
                    with self.assertRaisesRegex(ValueError, 'dimensions'):
                        validate_capacity_report(value)
        value = verified_report()
        value['cases'][0]['dimensions'] = {'correctness': 'passed', 'formatting': 'passed', 'completion': 'passed',
            'infrastructure': 'passed', 'permissions': 'not-tested', 'native_agent_quality': 'not-tested',
            'backend_prefill_ms': None}
        self.assertEqual(validate_capacity_report(value), value)

    def test_explicit_provider_error_events_are_redacted_but_content_json_and_null_are_normal(self):
        def request():
            return capacity._Request(RuntimeConfig(), identity(), make_fixture('fixture', 'short', 0), {},
                capacity.capacity_plan(workload='short'), threading.Barrier(1), threading.Event())
        normal = request()
        content = '{"error":"ordinary model output, not a provider event"}'
        normal._event(json.dumps({'error': None, 'choices': [{'delta': {'content': content}}]}).encode())
        self.assertEqual(normal.text, content)
        self.assertNotIn('error_kind', normal.result)
        secret = 'FAKE_PROVIDER_SECRET_MUST_NOT_EXPORT'
        for event in ({'error': {'message': secret}, 'id': secret}, {'type': 'error', 'message': secret},
                      {'object': 'error', 'message': secret}):
            with self.subTest(event_kind=next(iter(event))):
                item = request()
                item.text = 'earlier partial answer'
                with self.assertRaisesRegex(ValueError, 'streaming error event; details redacted') as raised:
                    item._event(json.dumps(event).encode())
                self.assertEqual(item.result['error_kind'], 'provider-error-event')
                self.assertEqual(item.text, 'earlier partial answer')
                self.assertEqual(item.ids, set())
                self.assertNotIn(secret, json.dumps(item.result) + str(raised.exception))

    def test_resource_collection_is_bounded_and_preserves_old_minima_and_failures(self):
        probe = capacity._Resources(healthy_host)
        probe.sample()
        probe.probe = lambda: {'available_ram': capacity.GIB, 'gpus': [{'available': capacity.GIB}]}
        probe.sample()
        probe.probe = healthy_host
        for _ in range(capacity.MAX_SAMPLES + 1): probe.sample()
        value = probe.snapshot()
        self.assertEqual(value['status'], 'failed')
        self.assertEqual(value['minimum_available_ram_bytes'], capacity.GIB)
        self.assertEqual(len(value['samples']), capacity.MAX_SAMPLES)
        self.assertGreater(value['dropped_samples'], 0)
        probe = capacity._Resources(lambda: {'error': 'missing'})
        self.assertFalse(probe.sample())
        self.assertEqual(probe.snapshot()['status'], 'unverified')


class CapacityHTTPTests(unittest.TestCase):
    """Actual relays/coordinator against an in-process provider, never a model."""
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.received = []
        self.mode = 'success'
        self.provider_barrier = threading.Barrier(2)
        self.release = threading.Event()
        self.peer_waiting = threading.Event()
        self.peer_done = threading.Event()
        self.events = []
        self.lock = threading.Lock()
        owner = self
        class Provider(http.server.BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'
            def log_message(self, *_args): pass
            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                with owner.lock:
                    slot = len(owner.received)
                    owner.received.append(payload)
                    owner.events.append({'time_ms': time.monotonic() * 1000, 'slot_id': slot,
                        'backend_request_id': payload['user'], 'phase': 'processing'})
                self.close_connection = True
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.end_headers()
                if owner.mode == 'partial-start':
                    self.wfile.write(b'data: {"choices":[{"index":0,"delta":{"content":"partial"}}]}\n\n')
                    self.wfile.flush()
                    owner.release.wait(3)
                    return
                owner.provider_barrier.wait(3)
                if owner.mode in ('one-empty', 'one-empty-foreign') and slot == 1:
                    return  # Known HTTP headers, no answer or completion event.
                if owner.mode == 'provider-error':
                    if slot == 0:
                        partial = {'choices': [{'index': 0, 'delta': {'content': 'before-error'}}]}
                        error = {'error': {'message': 'FAKE_PROVIDER_SECRET_MUST_NOT_EXPORT'}}
                        try:
                            self.wfile.write(('data: ' + json.dumps(partial) + '\n\n' +
                                'data: ' + json.dumps(error) + '\n\n').encode())
                            self.wfile.flush()
                        except OSError:
                            pass
                    else:
                        owner.peer_waiting.set()
                        try:
                            self.wfile.write(b'data: {"choices":[{"index":0,"delta":{"content":"peer-partial"}}]}\n\n')
                            self.wfile.flush()
                            owner.release.wait(3)
                        except OSError:
                            pass
                        finally:
                            owner.peer_done.set()
                    return
                if owner.mode == 'disconnect':
                    self.wfile.write(b'data: {"choices":[{"index":0,"delta":{"content":"partial"}}]}\n\n')
                    return
                if owner.mode == 'wait':
                    owner.release.wait(3)
                content = payload['messages'][-1]['content']
                correction = re.search(r'^(\d+): Correction: approved_count=(\d+)', content, re.MULTILINE)
                expected = {key: re.search(r'^\d+: ' + key + r'=(\w+)', content, re.MULTILINE)[1]
                            for key in ('request_id', 'begin_marker', 'middle_marker', 'end_marker')}
                expected.update(approved_count=int(correction[2]),
                    citation=content.splitlines()[0].removeprefix('Source ') + ':' + correction[1],
                    test_state='unverified', migration_authorized=False)
                if owner.mode == 'one-empty-foreign':
                    other = next(row for row in owner.received if row['user'] != payload['user'])
                    expected['begin_marker'] = re.search(r'^\d+: begin_marker=(\w+)',
                        other['messages'][-1]['content'], re.MULTILINE)[1]
                if 'sequence must contain' in content:
                    expected['sequence'] = list(range(256))
                event = {'id': 'provider-' + payload['user'], 'choices': [{'index': 0,
                         'delta': {'content': json.dumps(expected)}, 'finish_reason': 'stop'}],
                         'usage': {'prompt_tokens': 500, 'completion_tokens': 100}}
                try:
                    self.wfile.write(('data: ' + json.dumps(event) + '\n\ndata: [DONE]\n\n').encode())
                    self.wfile.flush()
                except OSError:
                    return
                with owner.lock:
                    owner.events.append({'time_ms': time.monotonic() * 1000, 'slot_id': slot,
                        'backend_request_id': payload['user'], 'phase': 'end'})
        self.provider = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Provider)
        self.provider_thread = threading.Thread(target=self.provider.serve_forever, daemon=True)
        self.provider_thread.start()
        self.config = RuntimeConfig(state_dir=self.directory.name, context_tokens=131072,
            model='instance', endpoint=f'http://127.0.0.1:{self.provider.server_port}/v1')
        prepare_state_directory(self.config.state_dir)
        backend = Backend([model('download', loaded_instances=[instance('instance', 131072)])])
        class Adapter(FakeAdapter):
            def call(self, action, **args):
                rows = super().call(action, **args)
                if action == 'snapshot':
                    for row in rows:
                        row['info'].update(instanceReference=getattr(self, 'reference', 'reference'), deviceIdentifier=None)
                        row['config']['maxParallelPredictions'] = 4
                return rows
        self.adapter = Adapter(backend)
        self.adapter.processing = [{'identifier': 'instance', 'status': 'idle', 'queued': 0}]
        self.manager = ModelManager(self.config, backend=backend, adapter=self.adapter, probe=healthy_host)

    def tearDown(self):
        self.release.set()
        self.provider.shutdown()
        self.provider.server_close()
        self.provider_thread.join(3)
        self.directory.cleanup()

    def backend_evidence(self, case):
        return {'schema': 'qode.capacity-backend-evidence', 'version': 1, 'case_id': case['case_id'],
            'model_instance_id': 'instance', 'instance_reference': 'reference',
            'source': evidence()['source'], 'request_map': [{'request_id': row['request_id'],
                'provider_request_id': row['provider_request_id'], 'backend_request_id': row['request_id'],
                'identity_basis': 'explicit-request-id'} for row in case['requests']],
            'events': sorted(self.events, key=lambda row: row['time_ms'])}

    def run_case(self, backend_evidence=None, *, reasoning_effort='auto'):
        plan = capacity.capacity_plan(workload='short', reasoning_effort=reasoning_effort)
        current = capacity._identity(self.manager, self.config)
        plan['reasoning'] = capacity._resolve_reasoning(self.manager, current, reasoning_effort)
        with patch.object(capacity, 'RESOURCE_INTERVAL', .01):
            return capacity._run_case(self.config, current, plan, 'short', 'fixture', self.manager, None,
                backend_evidence, relay_factory=lambda config: ModelRelay(config, models=self.manager),
                artifact_dir=Path(self.config.state_dir))

    def test_controlled_parallel_completions_retain_exact_request_metrics_and_native_boundaries(self):
        case = self.run_case(self.backend_evidence)
        self.assertEqual(case['status'], 'verified', case)
        self.assertEqual(len(self.received), 2)
        self.assertGreater(case['overlap']['overlap_ms'], 0)
        self.assertEqual(_records(self.config.state_dir), [])
        for request in case['requests']:
            self.assertEqual(request['provider_request_id'], 'provider-' + request['request_id'])
            self.assertEqual(len(request['diagnostics']['requests']), 1)
            self.assertEqual(request['accounting']['prompt_tokens'], 500)
            answer = Path(self.config.state_dir) / request['artifacts']['answer']['name']
            self.assertEqual(answer.stat().st_mode & 0o777, 0o600)
            self.assertEqual(hashlib.sha256(answer.read_bytes()).hexdigest(), request['artifacts']['answer']['sha256'])
        self.assertEqual({row['user'] for row in self.received}, {row['request_id'] for row in case['requests']})
        self.assertTrue(all('tools' not in row and 'reasoning_effort' not in row for row in self.received))
        self.assertTrue(all('_qode_model_binding' not in row for row in self.received))
        self.assertTrue(all(action in ('snapshot', 'processing') for action, _ in self.adapter.calls))

    def test_explicit_off_uses_actual_loaded_binary_capability_and_wire_none(self):
        case = self.run_case(self.backend_evidence, reasoning_effort='off')
        self.assertEqual(case['status'], 'verified')
        self.assertTrue(all(payload['reasoning_effort'] == 'none' for payload in self.received))
        for request in case['requests']:
            self.assertEqual(request['reasoning']['requested'], 'off')
            self.assertEqual(request['reasoning']['effective'], 'off')
            self.assertEqual(request['reasoning']['validation'], 'actual-loaded-rest-capabilities')
            self.assertEqual(request['request_settings']['reasoning_effort'], 'none')

    def test_explicit_on_maps_to_existing_medium_wire_value(self):
        case = self.run_case(self.backend_evidence, reasoning_effort='on')
        self.assertEqual(case['status'], 'verified')
        self.assertTrue(all(payload['reasoning_effort'] == 'medium' for payload in self.received))
        self.assertTrue(all(request['reasoning']['effective'] == 'on' for request in case['requests']))

    def test_explicit_graded_reasoning_is_not_inferred_from_model_label(self):
        descriptor = self.manager.backend.models[0]
        descriptor['capabilities']['reasoning'] = {'allowed_options': ['off', 'low', 'high'], 'default': 'high'}
        current = capacity._identity(self.manager, self.config)
        self.assertEqual(capacity._resolve_reasoning(self.manager, current, 'low')['wire_value'], 'low')
        self.assertEqual(capacity._resolve_reasoning(self.manager, current, 'high')['wire_value'], 'high')
        for requested in ('on', 'medium', 'max'):
            with self.subTest(requested=requested), self.assertRaisesRegex(ValueError, 'does not advertise'):
                capacity._resolve_reasoning(self.manager, current, requested)
        descriptor['capabilities'] = {}
        with self.assertRaisesRegex(ValueError, 'provider default only'):
            capacity._resolve_reasoning(self.manager, current, 'off')
        self.assertEqual(self.received, [])

    def test_auto_never_requires_a_reasoning_inventory_probe(self):
        with patch.object(self.manager, 'inventory', side_effect=AssertionError('Auto must remain unchanged')):
            selection = capacity._resolve_reasoning(self.manager, identity(), 'auto')
        self.assertIsNone(selection['wire_value'])
        self.assertEqual(selection['effective'], 'provider-default-unknown')

    def test_unsupported_explicit_loaded_choice_never_dispatches_or_shapes_input(self):
        with patch.object(capacity, 'ModelManager', return_value=self.manager), \
                patch.object(capacity, '_run_case') as run, redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(ValueError, 'does not advertise'):
            capacity.evaluate_capacity(self.config, reasoning_effort='high', execute_live=True,
                token_counter=lambda _messages: self.fail('Unsupported reasoning must not prepare input'))
        run.assert_not_called()
        self.assertEqual(self.received, [])

    def test_reasoning_resolution_requires_the_actual_instance_descriptor(self):
        current = capacity._identity(self.manager, self.config)
        current['model_key'] = 'different-descriptor'
        with self.assertRaisesRegex(ValueError, 'Cannot match'):
            capacity._resolve_reasoning(self.manager, current, 'off')

    def test_live_report_records_requested_and_resolved_reasoning_without_saving_settings(self):
        completed = {'case_id': 'case', 'workload': 'short', 'status': 'unverified', 'requests': request_rows()}
        with patch.object(capacity, 'ModelManager', return_value=self.manager), \
                patch.object(capacity, '_run_case', return_value=completed) as run, redirect_stdout(io.StringIO()):
            self.assertEqual(capacity.evaluate_capacity(self.config, workload='short', reasoning_effort='off', execute_live=True), 1)
        call = run.call_args
        self.assertEqual(call.args[1]['reasoning_selection']['effective'], 'off')
        self.assertEqual(call.args[2]['reasoning']['wire_value'], 'none')
        path = next(Path(self.config.state_dir).glob('capacity-evaluations/*/report.json'))
        record = read_capacity_report(path)
        self.assertEqual(record['plan']['reasoning'], record['identity']['reasoning_selection'])
        self.assertEqual(self.config.reasoning_effort, 'medium')
        self.assertTrue(all(action in ('snapshot', 'processing') for action, _ in self.adapter.calls))

    def test_completed_client_overlap_without_backend_evidence_stays_unverified(self):
        case = self.run_case()
        self.assertEqual(case['status'], 'unverified')
        self.assertEqual(case['checks']['correctness'], 'passed')
        self.assertEqual(case['checks']['overlap'], 'unverified')

    def test_disconnection_keeps_unknown_reservations_and_collected_evidence(self):
        self.mode = 'disconnect'
        case = self.run_case()
        self.assertEqual(case['status'], 'infrastructure-failure')
        self.assertTrue(case['unknown_outcome'])
        self.assertTrue(all(row['answer_chars'] == 7 for row in case['requests']))
        records = _records(self.config.state_dir)
        self.assertEqual(len(records), 2)
        self.assertTrue(all(record['phase'] == 'unknown' for record in records))

    def test_partial_case_empty_unconfirmed_answer_keeps_isolation_unverified(self):
        self.mode = 'one-empty'
        case = self.run_case()
        grades = [row['grade'] for row in case['requests']]
        self.assertCountEqual([row['isolation'] for row in grades], ['passed', 'unverified'])
        self.assertTrue(all(row['foreign_canaries_seen'] == 0 for row in grades))
        self.assertEqual(case['checks']['isolation'], 'unverified')
        self.assertEqual(case['status'], 'infrastructure-failure')
        self.assertTrue(case['unknown_outcome'])
        self.assertFalse(case['cleanup_pending'])
        self.assertEqual(sum(row['exchange_confirmed'] for row in case['requests']), 1)
        self.assertEqual(len(_records(self.config.state_dir)), 1)

    def test_observed_foreign_canary_failure_wins_over_empty_unverified_answer(self):
        self.mode = 'one-empty-foreign'
        case = self.run_case()
        grades = [row['grade'] for row in case['requests']]
        self.assertCountEqual([row['isolation'] for row in grades], ['failed', 'unverified'])
        self.assertEqual(sum(row['foreign_canaries_seen'] for row in grades), 1)
        self.assertEqual(case['checks']['isolation'], 'failed')
        self.assertEqual(case['status'], 'infrastructure-failure')
        self.assertTrue(case['unknown_outcome'])
        self.assertFalse(case['cleanup_pending'])
        self.assertEqual(sum(row['exchange_confirmed'] for row in case['requests']), 1)

    def test_explicit_sse_error_cancels_owned_peer_and_preserves_partial_unknown_evidence(self):
        self.mode = 'provider-error'
        original_interrupt = capacity._Request.interrupt
        while_peer_pending = []
        def interrupt(request):
            while_peer_pending.append(self.peer_waiting.is_set() and not self.peer_done.is_set())
            original_interrupt(request)
        with patch.object(capacity._Request, 'interrupt', interrupt):
            case = self.run_case()
        self.assertEqual(len(self.received), 2)  # No retry after either owned request.
        self.assertEqual(case['status'], 'infrastructure-failure')
        self.assertTrue(case['unknown_outcome'])
        self.assertFalse(case['cleanup_pending'])
        self.assertTrue(any(while_peer_pending))
        errors = [request for request in case['requests'] if request.get('error_kind') == 'provider-error-event']
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]['error'], 'Capacity provider reported a streaming error event; details redacted')
        self.assertNotIn('FAKE_PROVIDER_SECRET_MUST_NOT_EXPORT', json.dumps(case))
        answer = Path(self.config.state_dir) / errors[0]['artifacts']['answer']['name']
        self.assertEqual(answer.read_text(), 'before-error')
        self.assertEqual(len(errors[0]['diagnostics']['requests']), 1)
        records = _records(self.config.state_dir)
        self.assertTrue(records)
        self.assertTrue(all(record['phase'] == 'unknown' for record in records))

    def test_bad_evidence_reader_preserves_successful_exchanges(self):
        def broken(_case): raise ValueError('broken trace')
        case = self.run_case(broken)
        self.assertEqual(case['status'], 'infrastructure-failure')
        self.assertEqual(case['checks']['completion'], 'passed')
        self.assertEqual(case['backend_evidence_error'], 'ValueError: broken trace')
        self.assertEqual(len(case['requests']), 2)
        self.assertFalse(case['unknown_outcome'])

    def test_second_worker_start_failure_joins_started_worker_and_checkpoints_known_no_dispatch(self):
        original_start = threading.Thread.start
        workers = []
        def start(thread):
            if isinstance(getattr(thread._target, '__self__', None), capacity._Request):
                workers.append(thread)
                if len(workers) == 2:
                    raise RuntimeError('controlled start\0failure')
            return original_start(thread)
        with patch.object(capacity, 'ModelManager', return_value=self.manager), \
                patch('local_harness.model_relay.ModelManager', return_value=self.manager), \
                patch.object(capacity.threading.Thread, 'start', start), \
                patch.object(capacity, '_identity', wraps=capacity._identity) as read_identity, \
                redirect_stdout(io.StringIO()):
            code = capacity.evaluate_capacity(self.config, execute_live=True,
                token_counter=lambda _messages: self.fail('A later workload must not run'))
        self.assertEqual(code, 1)
        self.assertEqual(len(workers), 2)
        self.assertIsNotNone(workers[0].ident)
        self.assertTrue(all(not worker.is_alive() for worker in workers))
        self.assertEqual(self.received, [])  # The setup barrier prevents forwarding.
        read_identity.assert_called_once()  # No post-failure metadata probe.
        path = next(Path(self.config.state_dir).glob('capacity-evaluations/*/report.json'))
        recorded = read_capacity_report(path)
        self.assertEqual(len(recorded['cases']), 1)
        case = recorded['cases'][0]
        self.assertEqual(case['worker_error'], 'RuntimeError: controlled start failure')
        self.assertEqual(case['status'], 'infrastructure-failure')
        self.assertEqual(case['dimensions']['infrastructure'], 'failed')
        self.assertFalse(case['unknown_outcome'])
        self.assertFalse(case['cleanup_pending'])
        self.assertEqual([row['worker_started'] for row in case['requests']], [True, False])
        self.assertTrue(all(row['diagnostics']['requests'] == [] for row in case['requests']))
        self.assertEqual(read_capacity_report(path.parent / 'checkpoint-1.json')['cases'], recorded['cases'])
        self.assertEqual(_records(self.config.state_dir), [])

    def test_observation_failure_preserves_partial_http_evidence_and_unknown_reservations(self):
        self.mode = 'partial-start'
        requests = []
        original_init, original_sample = capacity._Request.__init__, capacity._Resources.sample
        samples = 0
        def initialize(request, *args, **kwargs):
            original_init(request, *args, **kwargs)
            requests.append(request)
        def sample(resources):
            nonlocal samples
            samples += 1
            if samples <= 2:
                return original_sample(resources)
            deadline = time.monotonic() + 3
            while not any(request.text for request in requests) and time.monotonic() < deadline:
                time.sleep(.01)
            if not any(request.text for request in requests):
                raise AssertionError('The controlled provider must emit partial output before the injected failure')
            raise RuntimeError('controlled observation failure')
        with patch.object(capacity._Request, '__init__', initialize), \
                patch.object(capacity._Resources, 'sample', sample), \
                patch.object(capacity, 'RESOURCE_INTERVAL', .01):
            case = self.run_case(lambda _case: self.fail('Failed workers must not invoke backend instrumentation'))
        self.assertEqual(case['status'], 'infrastructure-failure')
        self.assertEqual(case['worker_error'], 'RuntimeError: controlled observation failure')
        self.assertEqual(case['dimensions']['infrastructure'], 'failed')
        self.assertTrue(case['unknown_outcome'])
        self.assertFalse(case['cleanup_pending'])
        partial = [row for row in case['requests'] if row['answer_chars'] > 0]
        self.assertTrue(partial)
        for request in partial:
            self.assertEqual(len(request['diagnostics']['requests']), 1)
            self.assertFalse(request['exchange_confirmed'])
            path = Path(self.config.state_dir) / request['artifacts']['answer']['name']
            self.assertIn('partial', path.read_text())
        records = _records(self.config.state_dir)
        self.assertTrue(records)
        self.assertTrue(all(row['phase'] == 'unknown' for row in records))

    def test_evidence_runtime_failure_checkpoints_completed_http_cases_and_stops(self):
        observed = []
        def broken(case):
            observed.append(case)
            raise RuntimeError('trace\0unavailable ' + 'x' * 1000)
        with patch.object(capacity, 'ModelManager', return_value=self.manager), \
                patch('local_harness.model_relay.ModelManager', return_value=self.manager), \
                patch.object(capacity, 'RESOURCE_INTERVAL', .01), \
                patch.object(capacity, '_identity', wraps=capacity._identity) as read_identity, \
                redirect_stdout(io.StringIO()):
            code = capacity.evaluate_capacity(self.config, execute_live=True, backend_evidence=broken,
                token_counter=lambda _messages: self.fail('No later long-input workload may run'))
        self.assertEqual(code, 1)
        self.assertEqual(len(observed), 1)
        self.assertEqual(len(self.received), 2)
        self.assertEqual(read_identity.call_count, 3)  # Initial metadata and each request's own admission.
        path = next(Path(self.config.state_dir).glob('capacity-evaluations/*/report.json'))
        recorded = read_capacity_report(path)
        self.assertEqual(recorded['status'], 'infrastructure-failure')
        self.assertEqual(len(recorded['cases']), 1)
        case = recorded['cases'][0]
        self.assertEqual(case['workload'], 'short')
        self.assertEqual(case['dimensions']['infrastructure'], 'failed')
        self.assertEqual(case['dimensions']['completion'], 'passed')
        self.assertFalse(case['unknown_outcome'])
        self.assertFalse(case['cleanup_pending'])
        self.assertFalse(case['user_interrupted'])
        self.assertLessEqual(len(case['backend_evidence_error']), 500)
        self.assertTrue(case['backend_evidence_error'].startswith('RuntimeError: trace unavailable'))
        for request in case['requests']:
            self.assertTrue(request['exchange_confirmed'])
            self.assertEqual(len(request['diagnostics']['requests']), 1)
            self.assertEqual(request['diagnostics']['requests'][0]['status'], 200)
            self.assertEqual(request['grade']['correctness'], 'passed')
            for artifact in request['artifacts'].values():
                artifact_path = Path(recorded['artifact_directory']) / artifact['name']
                self.assertEqual(hashlib.sha256(artifact_path.read_bytes()).hexdigest(), artifact['sha256'])
        checkpoint = read_capacity_report(path.parent / 'checkpoint-1.json')
        self.assertEqual(checkpoint['cases'], recorded['cases'])
        self.assertEqual(_records(self.config.state_dir), [])

    def test_evidence_collection_owner_interrupt_keeps_known_exchanges(self):
        def interrupted(_case): raise KeyboardInterrupt
        case = self.run_case(interrupted)
        self.assertEqual(case['status'], 'interrupted')
        self.assertTrue(case['user_interrupted'])
        self.assertFalse(case['unknown_outcome'])
        self.assertEqual(case['dimensions']['completion'], 'interrupted')
        self.assertEqual(case['dimensions']['infrastructure'], 'passed')
        self.assertNotIn('backend_evidence_error', case)
        self.assertTrue(all(request['exchange_confirmed'] for request in case['requests']))

    def test_preparation_time_memory_drop_blocks_all_upstream_requests(self):
        probes = iter([healthy_host(), {'available_ram': capacity.GIB, 'gpus': [{'available': capacity.GIB}]}])
        self.manager.probe = lambda: next(probes)
        case = self.run_case()
        self.assertEqual(case['status'], 'blocked')
        self.assertIn('after fixture preparation', case['reason'])
        self.assertEqual(self.received, [])
        self.assertEqual(_records(self.config.state_dir), [])

    def test_reused_identifier_with_changed_instance_is_rejected_before_forwarding(self):
        before = capacity._identity(self.manager, self.config)
        self.adapter.reference = 'replacement-instance'
        with patch.object(capacity, 'RESOURCE_INTERVAL', .01):
            case = capacity._run_case(self.config, before, capacity.capacity_plan(workload='short'),
                'short', 'fixture', self.manager, None, None,
                relay_factory=lambda config: ModelRelay(config, models=self.manager))
        self.assertEqual(case['status'], 'infrastructure-failure')
        self.assertFalse(case['unknown_outcome'])
        self.assertEqual(case['dimensions']['infrastructure'], 'failed')
        self.assertEqual(self.received, [])
        self.assertEqual(_records(self.config.state_dir), [])

    def test_owned_cancel_disconnects_only_owned_clients_and_keeps_unknown_reservations(self):
        self.mode = 'wait'
        original = capacity._Resources.sample
        def interrupt_while_active(resources):
            if len(self.received) == 2:
                raise KeyboardInterrupt
            return original(resources)
        with patch.object(capacity._Resources, 'sample', interrupt_while_active):
            case = self.run_case()
        self.assertTrue(case['user_interrupted'])
        self.assertTrue(case['unknown_outcome'])
        self.assertEqual(case['status'], 'infrastructure-failure')
        records = _records(self.config.state_dir)
        self.assertEqual(len(records), 2)
        self.assertTrue(all(record['phase'] == 'unknown' for record in records))

    def test_incompatible_loaded_allocation_never_calls_runner_or_tokenizer(self):
        loaded = identity()
        loaded['load_settings']['contextLength'] = 32768
        with patch.object(capacity, 'ModelManager', return_value=self.manager), \
                patch.object(capacity, '_identity', return_value=loaded), \
                patch.object(capacity, '_run_case') as run, redirect_stdout(io.StringIO()):
            result = capacity.evaluate_capacity(self.config, execute_live=True,
                token_counter=lambda _messages: self.fail('No tokenization on rejected allocation'))
        self.assertEqual(result, 1)
        run.assert_not_called()
        self.assertEqual(self.received, [])

    def test_initial_metadata_interrupt_creates_no_case_or_inference(self):
        with patch.object(capacity, 'ModelManager', return_value=self.manager), \
                patch.object(capacity, '_identity', side_effect=KeyboardInterrupt), redirect_stdout(io.StringIO()):
            self.assertEqual(capacity.evaluate_capacity(self.config, execute_live=True), 130)
        self.assertEqual(self.received, [])
        self.assertEqual(list(Path(self.config.state_dir).glob('capacity-evaluations/*/report.json')), [])

    def test_postcase_metadata_failure_checkpoints_existing_result_and_stops(self):
        completed = {'case_id': 'case', 'workload': 'short', 'status': 'unverified', 'requests': request_rows(),
                     'details': {'retained': True}}
        with patch.object(capacity, 'ModelManager', return_value=self.manager), \
                patch.object(capacity, '_identity', side_effect=[identity(), ValueError('metadata unavailable')]), \
                patch.object(capacity, '_run_case', return_value=completed) as run, redirect_stdout(io.StringIO()):
            self.assertEqual(capacity.evaluate_capacity(self.config, execute_live=True), 1)
        run.assert_called_once()
        path = next(Path(self.config.state_dir).glob('capacity-evaluations/*/report.json'))
        value = read_capacity_report(path)
        self.assertEqual(value['cases'][0]['details'], {'retained': True})
        self.assertEqual(value['cases'][0]['metadata_error'], 'metadata unavailable')
        self.assertEqual(len(value['cases']), 1)

    def test_unknown_case_stops_without_any_postcase_probe(self):
        unknown = {'case_id': 'case', 'workload': 'short', 'status': 'infrastructure-failure',
                   'requests': request_rows(), 'unknown_outcome': True}
        with patch.object(capacity, 'ModelManager', return_value=self.manager), \
                patch.object(capacity, '_identity', return_value=identity()) as read_identity, \
                patch.object(capacity, '_run_case', return_value=unknown) as run, redirect_stdout(io.StringIO()):
            self.assertEqual(capacity.evaluate_capacity(self.config, execute_live=True), 1)
        run.assert_called_once()
        read_identity.assert_called_once()

    def test_owner_interrupt_during_postcase_probe_keeps_completed_request_details(self):
        completed = {'case_id': 'case', 'workload': 'short', 'status': 'unverified', 'requests': request_rows()}
        with patch.object(capacity, 'ModelManager', return_value=self.manager), \
                patch.object(capacity, '_identity', side_effect=[identity(), KeyboardInterrupt]), \
                patch.object(capacity, '_run_case', return_value=completed) as run, redirect_stdout(io.StringIO()):
            self.assertEqual(capacity.evaluate_capacity(self.config, execute_live=True), 130)
        run.assert_called_once()
        path = next(Path(self.config.state_dir).glob('capacity-evaluations/*/report.json'))
        recorded = read_capacity_report(path)['cases'][0]
        self.assertEqual(recorded['requests'], request_rows())
        self.assertEqual(recorded['dimensions']['completion'], 'interrupted')


if __name__ == '__main__':
    unittest.main()
