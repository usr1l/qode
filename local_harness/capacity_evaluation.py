"""Explicit direct-backend capacity trials, separate from native agent evaluation.

No load, profile write, retry, agent loop or generation deadline belongs here.
Each completion has its own coordinated relay and numerical observer, so request
evidence is never paired by submission order. Only the operator enables inference.
"""

from collections import deque
from datetime import datetime, timezone
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import threading
import time
from urllib.parse import urlsplit
import uuid

from .capacity_fixtures import FIXTURE_VERSION, MAX_FILLER_UNITS, WORKLOADS, grade_fixture, make_fixture
from .capacity_records import SCHEMA, VERSION, backend_overlap, read_json, write_capacity_report
from .coordination import model_access
from .harness_evaluation import _serial_evaluator
from .model_observation import observe_requests
from .model_profiles import REASONING_EFFORTS
from .model_relay import ModelRelay, model_binding
from .model_transport import AdapterError, SERVICE_DIR, validate_sdk
from .models import ModelManager
from .request_metrics import RequestMetrics
from .shared_model import provider_reasoning
from .state import prepare_state_directory

GIB = 1024 ** 3
MAX_TEXT = 1024 * 1024
MAX_EVENT = 2 * 1024 * 1024
MAX_SAMPLES = 4096
RESOURCE_INTERVAL = 1.0
RELAY_CLEANUP_SECONDS = 20


def capacity_plan(*, context_tokens=131072, concurrency=2, workload='all',
                  output_tokens=1024, fill_fraction=.90, reasoning_effort='auto'):
    """Pure planning: no endpoint, filesystem, tokenizer or model access."""
    if type(context_tokens) is not int or not 1024 <= context_tokens <= 262144:
        raise ValueError('Capacity context must be an integer from 1024 through 262144')
    if type(concurrency) is not int or concurrency not in (1, 2, 4):
        raise ValueError('Capacity concurrency must be 1, 2 or 4')
    if type(output_tokens) is not int or not 1 <= output_tokens <= 16384 or output_tokens >= context_tokens:
        raise ValueError('Capacity output reservation must be 1..16384 and below context')
    if type(fill_fraction) not in (int, float) or not math.isfinite(fill_fraction) or not .5 <= fill_fraction <= .98:
        raise ValueError('Capacity fill fraction must be finite and from 0.5 through 0.98')
    if workload not in (*WORKLOADS, 'all'):
        raise ValueError('Unknown capacity workload')
    if not isinstance(reasoning_effort, str) or reasoning_effort not in REASONING_EFFORTS:
        raise ValueError('Capacity reasoning must be one of: ' + ', '.join(REASONING_EFFORTS))
    return {'schema': 'qode.capacity-plan', 'version': 1, 'context_tokens': context_tokens,
            'concurrency': concurrency, 'output_tokens': output_tokens, 'fill_fraction': float(fill_fraction),
            'reasoning': {'requested': reasoning_effort,
                          'effective': 'provider-default-unknown' if reasoning_effort == 'auto' else None,
                          'wire_value': None,
                          'validation': 'provider-default' if reasoning_effort == 'auto' else 'pending-loaded-capabilities'},
            'minimum_prompt_tokens': math.floor(fill_fraction * (context_tokens - output_tokens)),
            'target_range_met': 131072 <= context_tokens <= 262144,
            'workloads': list(WORKLOADS) if workload == 'all' else [workload],
            'surface': 'direct-backend', 'native_agent_quality': 'not-tested', 'permissions': 'not-tested',
            'prerequisites': ['One explicitly loaded local model, unchanged during the cell',
                'Physical configuration supports the requested context and parallel predictions',
                'At least 2 GiB available host RAM and 512 MiB available GPU memory',
                'Final provider token usage for actual tested length',
                'Explicit reasoning choices must be supported by the actual loaded model descriptor',
                'Scoped backend occupied-slot or explicit per-request evidence for genuine active overlap'],
            'limits': ['Configured context and queue counts do not verify active per-chat capacity',
                'SDK prompt-template counts remain estimated until prediction accounting is validated',
                'Direct completions do not test native tools, permissions, compaction or agent quality']}


def _identity(manager, config):
    rows = manager.adapter.call('snapshot')
    if not isinstance(rows, list) or any(not isinstance(row, dict) or not isinstance(row.get('info'), dict)
                                       or not isinstance(row.get('config'), dict) for row in rows):
        raise ValueError('Invalid loaded-instance snapshot')
    local = [row for row in rows if row.get('info', {}).get('deviceIdentifier') is None]
    if len(local) != 1:
        raise ValueError('Capacity evaluation requires exactly one already loaded local language model')
    info, settings = local[0]['info'], local[0]['config']
    key = info.get('modelKey') or info.get('path')
    if not all(isinstance(item, str) and item for item in (key, info.get('identifier'), info.get('instanceReference'))):
        raise ValueError('The loaded model has no complete explicit backend identity')
    root = Path(__file__).resolve().parents[1]
    return {'model_key': key, 'canonical_model_key': config.model_aliases.get(key, key),
            'model_instance_id': info['identifier'], 'instance_reference': info['instanceReference'],
            'model_path': info.get('path'), 'load_settings': settings,
            'sdk_version': '2.0.0', 'backend_version': None,
            'service_lock_sha256': hashlib.sha256((root / 'scripts/model_service/package-lock.json').read_bytes()).hexdigest(),
            'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'surface': 'direct-backend', 'temperature': config.temperature,
            'reasoning': 'provider-default; no reasoning override sent'}


def _same_instance(before, after):
    return all(before.get(key) == after.get(key) for key in
               ('model_key', 'model_instance_id', 'instance_reference', 'load_settings'))


def _resolve_reasoning(manager, identity, requested):
    """Resolve the actual loaded REST descriptor, never a model-name heuristic."""
    if requested == 'auto':
        return {'requested': 'auto', 'effective': 'provider-default-unknown',
                'wire_value': None, 'validation': 'provider-default'}
    if not isinstance(requested, str) or requested not in REASONING_EFFORTS:
        raise ValueError('Invalid capacity reasoning choice')
    inventory = manager.inventory(identity['model_instance_id'])
    matches = [instance for row in inventory['models'] for instance in row['instances']
               if instance['identifier'] == identity['model_instance_id']]
    if len(matches) != 1 or matches[0]['model_key'] != identity['model_key']:
        raise ValueError('Cannot match the actual loaded model to its advertised reasoning capabilities')
    # ModelManager.inventory applies the authoritative reasoning_options helper
    # to this loaded REST descriptor, including its actual instance settings.
    capabilities = matches[0]['reasoning']
    options = [option['value'] for option in capabilities['options']]
    if requested not in options:
        raise ValueError('The loaded model does not advertise capacity reasoning ' + requested
                         + '. Supported choices: ' + (', '.join(options) or 'provider default only'))
    # Reuse Qode's provider translation directly. Native UI level projection is
    # unnecessary for this raw completion; this key only indexes the wire map.
    wire = provider_reasoning({'options': [{'value': requested, 'native_effort': requested}]})['reasoningEfforts'][requested]
    return {'requested': requested, 'effective': requested, 'wire_value': wire,
            'validation': 'actual-loaded-rest-capabilities', 'advertised_choices': options,
            'descriptor_key': matches[0]['model_key'], 'advertised_default': capabilities.get('default')}


def _idle(manager, identity):
    rows = manager.adapter.call('processing')
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        return False
    # The pinned processing API omits instanceReference. The exact instance was
    # captured from snapshot under the same continuously held model lease.
    matches = [row for row in rows if row.get('identifier') == identity['model_instance_id']]
    return len(matches) == 1 and matches[0].get('status') == 'idle' and matches[0].get('queued') == 0


def _token_counter(config, identity, messages):
    """Inspect only the existing instance through the pinned SDK. Never generate."""
    node = validate_sdk(config)
    payload = json.dumps({**{key: identity[key] for key in ('model_instance_id', 'instance_reference')},
                          'messages': messages}, ensure_ascii=False).encode()
    if len(payload) > 8 * 1024 * 1024:
        raise ValueError('Capacity prompt exceeds its preparation bound')
    result = subprocess.run([node, str(SERVICE_DIR / 'capacity-tokenizer.mjs'),
        str(SERVICE_DIR / 'package.json'), config.endpoint], input=payload, capture_output=True, timeout=30)
    if result.returncode or len(result.stdout) > 65536:
        raise ValueError('The pinned read-only tokenizer could not inspect this loaded instance')
    value = json.loads(result.stdout)
    if any(value.get(key) != identity[key] for key in ('model_instance_id', 'instance_reference')):
        raise ValueError('Tokenizer response belongs to a different loaded instance')
    return value


def _prepare_fixture(seed, workload, index, plan, counter):
    """Shape input without model calls. Final provider usage owns coverage."""
    fixture = make_fixture(seed, workload, index)
    if not fixture.near_full:
        return fixture, {'basis': 'fixed-synthetic-input', 'validated_for_prediction': False, 'filler_units': fixture.filler_units}
    target = math.floor(min(.99, plan['fill_fraction'] + .01) * (plan['context_tokens'] - plan['output_tokens']))
    basis, fallback = {}, None

    def count(candidate):
        nonlocal basis, fallback
        if counter is not None and fallback is None:
            try:
                value = counter(candidate.messages)
                if (not isinstance(value, dict) or type(value.get('tokens')) is not int or value['tokens'] < 1
                        or value['tokens'] > 2 ** 31):
                    raise ValueError('Invalid capacity token counter result')
                basis = {key: value[key] for key in ('basis', 'rendered_prompt_sha256') if key in value}
                basis['validated_for_prediction'] = False
                return value['tokens']
            except (OSError, ValueError, subprocess.SubprocessError, AdapterError) as exc:
                fallback = str(exc)[:300]
        basis = {'basis': 'character-estimate', 'validated_for_prediction': False, 'counter_error': fallback}
        return math.ceil(sum(len(row['content']) for row in candidate.messages) / 4)

    low, high, best, counted = 0, MAX_FILLER_UNITS, fixture, count(fixture)
    # Bounded binary search. No failed prediction is retried with a shorter prompt.
    for _attempt in range(16):
        middle = (low + high) // 2
        candidate = make_fixture(seed, workload, index, filler_units=middle)
        tokens = count(candidate)
        if tokens <= target:
            best, counted, low = candidate, tokens, middle + 1
        else:
            high = middle - 1
        if low > high:
            break
    counted = count(best)
    return best, {**basis, 'prepared_tokens': counted, 'target_prompt_tokens': target,
                  'filler_units': best.filler_units,
                  'final_provider_usage_required': True}


class _Resources:
    """Bounded samples with minima retained even after old samples are dropped."""
    def __init__(self, probe, clock=time.monotonic):
        self.probe, self.clock, self.origin = probe, clock, clock()
        self.samples = deque(maxlen=MAX_SAMPLES)
        self.dropped = self.errors = self.consecutive_errors = 0
        self.ram_min = self.vram_min = None
        self.breach = False

    def sample(self):
        try:
            value = self.probe()
            ram = value.get('available_ram')
            gpus = value.get('gpus')
            available = [gpu.get('available') for gpu in gpus] if isinstance(gpus, list) else []
            if (type(ram) is not int or ram < 0 or not available
                    or any(type(item) is not int or item < 0 for item in available)):
                raise ValueError('Host/GPU memory coverage unavailable')
            vram = min(available)
            self.ram_min = min(self.ram_min, ram) if self.ram_min is not None else ram
            self.vram_min = min(self.vram_min, vram) if self.vram_min is not None else vram
            self.consecutive_errors = 0
            self.breach |= ram < 2 * GIB or vram < GIB // 2
            row = {'elapsed_ms': (self.clock() - self.origin) * 1000,
                   'available_ram_bytes': ram, 'minimum_available_gpu_bytes': vram}
        except (OSError, ValueError, RuntimeError, KeyError, TypeError):
            self.errors += 1
            self.consecutive_errors += 1
            row = {'elapsed_ms': (self.clock() - self.origin) * 1000, 'unavailable': True}
        self.dropped += len(self.samples) == self.samples.maxlen
        self.samples.append(row)
        return not self.breach and self.consecutive_errors == 0

    def snapshot(self):
        return {'status': 'failed' if self.breach else 'unverified' if self.errors else 'passed',
                'basis': 'sampled-host-probe', 'sample_interval_seconds': RESOURCE_INTERVAL,
                'minimum_available_ram_bytes': self.ram_min, 'minimum_available_gpu_bytes': self.vram_min,
                'ram_floor_bytes': 2 * GIB, 'gpu_floor_bytes': GIB // 2,
                'probe_errors': self.errors, 'dropped_samples': self.dropped, 'samples': list(self.samples)}


class _Request:
    """One independent exchange with its own relay observer and explicit identity."""
    def __init__(self, config, identity, fixture, preparation, plan, barrier, cancel, *, relay_factory=ModelRelay):
        self.config, self.identity, self.fixture, self.preparation, self.plan = config, identity, fixture, preparation, plan
        self.barrier, self.cancel, self.relay_factory = barrier, cancel, relay_factory
        self.request_id = uuid.uuid4().hex
        self.metrics = RequestMetrics(max_requests=1, collect_sizes=False)
        self.text = ''
        self.ids = set()
        self.connection = self.client_socket = None
        self.lock = threading.Lock()
        self.result = {'request_id': self.request_id, 'provider_request_id': None,
                       'fixture_index': fixture.index, 'prompt_sha256': fixture.prompt_sha256, 'preparation': preparation,
                       'reasoning': dict(plan['reasoning']),
                       'request_settings': {'max_tokens': plan['output_tokens'], 'temperature': config.temperature}}
        if plan['reasoning']['wire_value'] is not None:
            self.result['request_settings']['reasoning_effort'] = plan['reasoning']['wire_value']

    def interrupt(self):
        # Disconnect is not proof of backend cancellation. The coordinated relay
        # retains unknown reservations; this layer never reconciles them.
        with self.lock:
            client_socket = self.client_socket
        if client_socket:
            try:
                client_socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def _event(self, data):
        if data.strip() == b'[DONE]':
            return
        event = json.loads(data)
        if not isinstance(event, dict):
            raise ValueError('Invalid capacity completion event')
        if event.get('error') is not None or event.get('type') == 'error' or event.get('object') == 'error':
            # Provider errors can contain credentials or internal request data.
            # Record only the event kind, then use normal owned cancellation.
            self.result['error_kind'] = 'provider-error-event'
            raise ValueError('Capacity provider reported a streaming error event; details redacted')
        if not isinstance(event.get('choices', []), list):
            raise ValueError('Invalid capacity completion event')
        identifier = event.get('id')
        if isinstance(identifier, str) and 0 < len(identifier) <= 512:
            self.ids.add(identifier)
            if len(self.ids) > 2:
                raise ValueError('Provider changed request identity during one exchange')
        for choice in event.get('choices', []):
            if not isinstance(choice, dict) or not isinstance(choice.get('delta', {}), dict):
                raise ValueError('Invalid capacity completion choice')
            text = choice.get('delta', {}).get('content')
            if isinstance(text, str):
                if len(self.text) + len(text) > MAX_TEXT:
                    raise ValueError('Capacity answer exceeds the bounded grading buffer')
                self.text += text

    def run(self):
        relay = response = None
        started = time.monotonic()
        try:
            with observe_requests(self.metrics):
                relay = self.relay_factory(self.config)
            original_prepare = relay.prepare_request
            def prepare(payload):
                # Native routing also checks current identity. This dedicated
                # benchmark additionally pins the exact backend instance and
                # full load settings captured before the cell.
                if not _same_instance(self.identity, _identity(relay.models, self.config)):
                    raise ValueError('The measured backend instance or load settings changed before forwarding')
                if self.plan['reasoning']['requested'] != 'auto':
                    actual = _resolve_reasoning(relay.models, self.identity, self.plan['reasoning']['requested'])
                    if actual != self.plan['reasoning']:
                        raise ValueError('Loaded reasoning capabilities changed before forwarding')
                return original_prepare(payload) if original_prepare else payload
            relay.prepare_request = prepare
            target = urlsplit(relay.endpoint)
            connection = http.client.HTTPConnection(target.hostname, target.port, timeout=10)
            self.connection = connection
            connection.connect()
            with self.lock:
                self.client_socket = connection.sock
            # A fixed setup wait is not a generation deadline.
            self.barrier.wait(timeout=60)
            if self.cancel.is_set():
                raise InterruptedError('Capacity request canceled before submission')
            binding = model_binding(canonical_key=self.identity['canonical_model_key'], model_key=self.identity['model_key'],
                                    identifier=self.identity['model_instance_id'], instance_reference=self.identity['instance_reference'],
                                    context=self.identity['load_settings']['contextLength'])
            payload = {'model': self.identity['model_instance_id'], 'messages': self.fixture.messages,
                       '_qode_model_binding': binding,
                       'stream': True, 'stream_options': {'include_usage': True},
                       'max_tokens': self.plan['output_tokens'], 'temperature': self.config.temperature,
                       'user': self.request_id}
            if self.plan['reasoning']['wire_value'] is not None:
                payload['reasoning_effort'] = self.plan['reasoning']['wire_value']
            connection.request('POST', '/v1/chat/completions', json.dumps(payload).encode(),
                               {'Content-Type': 'application/json', 'Accept': 'text/event-stream'})
            connection.sock.settimeout(None)  # No generation deadline.
            response = connection.getresponse()
            self.result['http_status'] = response.status
            if response.status != 200 or 'text/event-stream' not in response.getheader('Content-Type', ''):
                raise ValueError('Capacity provider did not return a successful SSE completion')
            data, size = [], 0
            while True:
                line = response.readline(MAX_EVENT + 1)
                if not line:
                    break
                size += len(line)
                if size > MAX_EVENT:
                    raise ValueError('Capacity SSE event exceeds its bound')
                if line in (b'\n', b'\r\n'):
                    if data:
                        self._event(b'\n'.join(data))
                    data, size = [], 0
                elif line.startswith(b'data:'):
                    data.append(line[5:].strip())
            if data:
                self._event(b'\n'.join(data))
        except (OSError, ValueError, http.client.HTTPException, RuntimeError) as exc:
            self.result['error'] = str(exc)[:500]
            self.cancel.set()
            self.barrier.abort()
        finally:
            if response:
                response.close()
            if self.connection:
                self.connection.close()
            if relay:
                try:
                    relay.close()
                except (OSError, ValueError, RuntimeError) as exc:
                    self.result['cleanup_error'] = str(exc)[:300]
            snapshot = self.metrics.snapshot()
            rows = snapshot['requests']
            self.result.update(diagnostics=snapshot, elapsed_ms=(time.monotonic() - started) * 1000,
                provider_request_id=next(iter(self.ids)) if len(self.ids) == 1 else None,
                answer_sha256=hashlib.sha256(self.text.encode()).hexdigest(), answer_chars=len(self.text),
                elapsed_basis='client worker setup through owned relay cleanup',
                first_visible_output_basis='client relay observation after request admission')
            self.result['exchange_confirmed'] = len(rows) == 1 and rows[0]['confirmed'] is True
            self.result['infrastructure'] = ('failed' if self.result.get('error') or self.result.get('cleanup_error') else
                'passed' if self.result['exchange_confirmed'] else 'unverified')
            self.result['completion'] = ('passed' if self.result['exchange_confirmed'] and not self.result.get('error')
                and rows[0]['finish_reason'] in ('stop', 'end_turn') else 'failed')


def _accounting(request, fixture, plan):
    rows = request['diagnostics']['requests']
    usage = rows[0] if len(rows) == 1 else {}
    prompt, output = usage.get('input_tokens'), usage.get('output_tokens')
    result = {'basis': 'provider-reported' if prompt is not None else 'unknown',
              'prompt_tokens': prompt, 'output_tokens': output, 'output_reservation': plan['output_tokens'],
              'declared_context_tokens': plan['context_tokens'], 'near_full_required': fixture.near_full,
              'minimum_prompt_tokens': plan['minimum_prompt_tokens'] if fixture.near_full else None,
              'status': 'unverified'}
    if type(prompt) is not int or type(output) is not int or prompt < 1 or output < 0:
        return result
    result['prompt_fraction_of_available_input'] = prompt / (plan['context_tokens'] - plan['output_tokens'])
    result['input_plus_output_reservation'] = prompt + plan['output_tokens']
    result['input_plus_actual_output'] = prompt + output
    if output > plan['output_tokens']:
        result.update(status='failed', reason='Final provider output exceeds the requested output reservation')
    elif prompt + plan['output_tokens'] > plan['context_tokens']:
        result.update(status='failed', reason='Final provider prompt plus output reservation exceeds declared per-chat context')
    elif fixture.near_full and prompt < plan['minimum_prompt_tokens']:
        result.update(reason='The completed request did not test the requested full-window input length')
    elif fixture.workload == 'sustained' and output < 256:
        result.update(reason='Actual output did not establish sustained generation coverage')
    else:
        result['status'] = 'passed'
    return result


def _case_status(checks, *, interrupted=False, unknown=False):
    if unknown:
        return 'infrastructure-failure'
    if interrupted:
        return 'interrupted'
    if 'failed' in checks.values():
        return 'failed'
    return 'verified' if all(value == 'passed' for value in checks.values()) else 'unverified'


def _artifact(directory, name, content):
    """Explicit trial evidence, never an ordinary chat/history store."""
    data = content.encode()
    path = directory / name
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'wb') as stream:
        stream.write(data)
    return {'name': name, 'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}


def _evidence_for(source, case, identity):
    if callable(source):
        return source({'case_id': case['case_id'], 'identity': identity, 'requests': case['requests']})
    value = read_json(source) if isinstance(source, (str, Path)) else source
    if isinstance(value, dict) and 'cases' in value:
        return next((item for item in value['cases'] if item.get('case_id') == case['case_id']), None)
    return value


def _error_reason(exc):
    try:
        detail = str(exc)[:500]
    except Exception:
        detail = 'Exception detail unavailable'
    reason = (type(exc).__name__[:80] + ': ' + detail)[:500]
    return ''.join(character if character.isprintable() else ' ' for character in reason)


def _run_case(config, identity, plan, workload, seed, manager, counter, evidence, *, relay_factory=ModelRelay, artifact_dir=None):
    case_id = uuid.uuid4().hex
    case = {'case_id': case_id, 'workload': workload, 'status': 'not-tested', 'requests': []}
    resources = _Resources(manager.probe)
    if not resources.sample():
        case.update(status='blocked', reason='Required host/GPU memory floors cannot be confirmed', resources=resources.snapshot())
        return case
    fixtures = [_prepare_fixture(seed, workload, index, plan, counter) for index in range(plan['concurrency'])]
    # Token/template inspection can take time. The initial sample cannot admit
    # generation after memory changed during input preparation.
    if not resources.sample():
        case.update(status='blocked', reason='Required memory floors cannot be confirmed after fixture preparation',
                    resources=resources.snapshot(), preparations=[preparation for _fixture, preparation in fixtures])
        return case
    cancel, barrier = threading.Event(), threading.Barrier(plan['concurrency'])
    requests = [_Request(config, identity, fixture, preparation, plan, barrier, cancel, relay_factory=relay_factory)
                for fixture, preparation in fixtures]
    threads = [threading.Thread(target=request.run, daemon=True) for request in requests]
    started, interrupted, cancellation_at = time.monotonic(), False, None
    def stop_and_join():
        nonlocal interrupted
        cancel.set()
        barrier.abort()
        for request in requests:
            request.interrupt()
        deadline = time.monotonic() + RELAY_CLEANUP_SECONDS
        for thread in threads:
            # start() may fail, or be interrupted just after the worker began.
            # Its native thread identity is authoritative in either case.
            if thread.ident is None:
                continue
            try:
                thread.join(max(0, deadline - time.monotonic()))
            except KeyboardInterrupt:
                interrupted = True
                break
    try:
        for thread in threads:
            thread.start()
        while any(thread.is_alive() for thread in threads):
            if cancel.is_set() or resources.breach or resources.consecutive_errors >= 3:
                cancel.set()
                barrier.abort()
                cancellation_at = cancellation_at or time.monotonic()
                for request in requests:
                    request.interrupt()
                if time.monotonic() - cancellation_at > RELAY_CLEANUP_SECONDS:
                    break
            for thread in threads:
                thread.join(RESOURCE_INTERVAL / len(threads))
            resources.sample()
    except KeyboardInterrupt:
        interrupted = True
        stop_and_join()
    except Exception as exc:
        case['worker_error'] = _error_reason(exc)
        case['reason'] = 'Capacity worker setup or observation failed; collected request observations remain available.'
        stop_and_join()
    elapsed = time.monotonic() - started
    # An admitted observer precedes any upstream connection/reservation. A
    # stopped worker with no admitted exchange has no unknown provider outcome.
    unknown = any(thread.is_alive() or any(row.get('confirmed') is not True
                  for row in request.metrics.snapshot()['requests']) for thread, request in zip(threads, requests))
    for thread, request, (fixture, _preparation) in zip(threads, requests, fixtures):
        foreign = [marker for other, _ in fixtures if other.index != fixture.index
                   for key, marker in other.expected.items() if key in ('request_id', 'begin_marker', 'middle_marker', 'end_marker')]
        result = dict(request.result)
        result['worker_started'] = thread.ident is not None
        # Cleanup can remain uncertain. Retain numerical observations already
        # collected instead of depending on the worker's finalizer running first.
        result.setdefault('diagnostics', request.metrics.snapshot())
        result.setdefault('answer_chars', len(request.text))
        result.setdefault('answer_sha256', hashlib.sha256(request.text.encode()).hexdigest())
        result.setdefault('exchange_confirmed', False)
        result['grade'] = grade_fixture(fixture, request.text, foreign)
        result['accounting'] = _accounting(result, fixture, plan)
        if artifact_dir is not None:
            try:
                result['artifacts'] = {
                    'prompt': _artifact(artifact_dir, request.request_id + '-prompt.json', json.dumps(fixture.messages, ensure_ascii=False)),
                    'answer': _artifact(artifact_dir, request.request_id + '-answer.txt', request.text)}
            except OSError as exc:
                case['artifact_error'] = str(exc)[:500]
        case['requests'].append(result)
    try:
        observed = None if case.get('worker_error') else _evidence_for(evidence, case, identity)
    except KeyboardInterrupt:
        observed, interrupted = None, True
    except Exception as exc:
        # The provider exchanges already settled. Instrumentation failure must
        # retain their observations and cannot turn a known result into an
        # unknown provider outcome or discard the completed case.
        observed = None
        case['backend_evidence_error'] = _error_reason(exc)
        case['reason'] = 'Backend evidence collection failed; collected request observations remain available.'
    overlap = backend_overlap(observed, case_id=case_id,
        identity=identity, requests=case['requests'], concurrency=plan['concurrency'])
    resource_result = resources.snapshot()
    checks = {dimension: 'passed' if all(row.get('grade', {}).get(dimension) == 'passed' for row in case['requests']) else 'failed'
              for dimension in ('correctness', 'formatting')}
    isolation = [row.get('grade', {}).get('isolation') for row in case['requests']]
    checks['isolation'] = ('failed' if 'failed' in isolation else
        'passed' if isolation and all(value == 'passed' for value in isolation) else 'unverified')
    checks.update(completion='passed' if all(row.get('completion') == 'passed' for row in case['requests']) else 'failed',
        accounting='passed' if all(row['accounting']['status'] == 'passed' for row in case['requests']) else
            'failed' if any(row['accounting']['status'] == 'failed' for row in case['requests']) else 'unverified',
        overlap='passed' if overlap['status'] == 'verified' else 'unverified', resources=resource_result['status'])
    outputs = [row['accounting'].get('output_tokens') for row in case['requests']]
    case.update(checks=checks, overlap=overlap, resources=resource_result, elapsed_ms=elapsed * 1000,
        total_output_tokens_per_second=sum(outputs) / elapsed if elapsed and all(type(n) is int for n in outputs) else None,
        throughput_basis='summed provider output tokens / client cell wall duration',
        user_interrupted=interrupted, unknown_outcome=unknown, cleanup_pending=any(thread.is_alive() for thread in threads),
        dimensions={**{key: checks[key] for key in ('correctness', 'formatting')}, 'permissions': 'not-tested',
            'completion': 'interrupted' if interrupted or resources.breach else checks['completion'],
            'infrastructure': 'failed' if case.get('backend_evidence_error') or case.get('worker_error') else 'unverified' if unknown else
                'failed' if any(row.get('infrastructure') == 'failed' for row in case['requests']) else 'passed'},
        status=_case_status(checks, interrupted=interrupted or resources.breach, unknown=unknown))
    if case.get('artifact_error') or case['dimensions']['infrastructure'] == 'failed':
        case['status'] = 'infrastructure-failure'
    return case


def _overall(cases):
    for status in ('infrastructure-failure', 'interrupted', 'blocked', 'failed', 'unverified', 'not-tested'):
        if any(case['status'] == status for case in cases):
            return status
    return 'verified'


def evaluate_capacity(config, *, context_tokens=131072, concurrency=2, workload='all', output_tokens=1024,
                      fill_fraction=.90, execute_live=False, output=None, backend_evidence=None,
                      token_counter=None, reasoning_effort='auto'):
    """Return 0 only for verified cells; dry-run never accesses the model/state.

    ``backend_evidence`` is normalized data, a private JSON path, or an operator
    callback accepting case_id/identity/request records after the exchanges.
    ``token_counter(messages)`` can supply a reviewed read-only counter. Its
    counts shape fixtures but never substitute for final provider usage.
    ``reasoning_effort='auto'`` omits an override and retains the unknown provider
    default. Explicit choices require the actual loaded REST capability.
    """
    plan = capacity_plan(context_tokens=context_tokens, concurrency=concurrency, workload=workload,
                         output_tokens=output_tokens, fill_fraction=fill_fraction, reasoning_effort=reasoning_effort)
    if not execute_live:
        print(json.dumps(plan, indent=2))
        return 0
    destination = Path(output).expanduser() if output else None
    if destination is not None and (destination.exists() or destination.is_symlink() or not destination.parent.is_dir()):
        raise ValueError('Capacity output must be a new file in an existing private directory')
    state = prepare_state_directory(config.state_dir)
    manager, report = None, None
    try:
        with _serial_evaluator(state), model_access(state):
            manager = ModelManager(config)
            identity = _identity(manager, config)
            plan['reasoning'] = _resolve_reasoning(manager, identity, reasoning_effort)
            identity['reasoning_selection'] = dict(plan['reasoning'])
            if reasoning_effort != 'auto':
                identity['reasoning'] = 'explicit ' + reasoning_effort + '; wire ' + plan['reasoning']['wire_value']
            trial = uuid.uuid4().hex
            directory = state / 'capacity-evaluations' / trial
            directory.mkdir(parents=True, mode=0o700)
            destination = destination or directory / 'report.json'
            report = {'schema': SCHEMA, 'version': VERSION, 'trial_id': trial,
                      'created_at': datetime.now(timezone.utc).isoformat(), 'identity': identity, 'plan': plan,
                      'fixture_version': FIXTURE_VERSION, 'fixture_seed': trial, 'status': 'not-tested', 'cases': [],
                      'artifact_directory': str(directory),
                      'native_agent_quality': 'not-tested', 'permissions': 'not-tested'}
            counter = token_counter or (lambda messages: _token_counter(config, identity, messages))
            settings = identity['load_settings']
            compatible = (type(settings.get('contextLength')) is int and settings['contextLength'] >= context_tokens
                          and type(settings.get('maxParallelPredictions')) is int and settings['maxParallelPredictions'] >= concurrency)
            for index, name in enumerate(plan['workloads']):
                if not compatible or not _idle(manager, identity):
                    case = {'case_id': uuid.uuid4().hex, 'workload': name, 'status': 'blocked', 'requests': [],
                            'reason': 'The already loaded allocation does not match requirements or is not verifiably idle'}
                else:
                    case = _run_case(config, identity, plan, name, trial, manager, counter, backend_evidence,
                                     artifact_dir=directory)
                report['cases'].append(case)
                # Retain completed observations before any fallible metadata probe.
                if (not case.get('unknown_outcome') and not case.get('user_interrupted')
                        and not case.get('backend_evidence_error') and not case.get('worker_error')):
                    try:
                        if not _same_instance(identity, _identity(manager, config)):
                            raise ValueError('Loaded model identity/settings changed during the capacity cell')
                    except KeyboardInterrupt:
                        case.update(status='interrupted', user_interrupted=True)
                        case.setdefault('dimensions', {})['completion'] = 'interrupted'
                    except (OSError, ValueError, AdapterError) as exc:
                        case.update(status='infrastructure-failure', unknown_outcome=True, metadata_error=str(exc)[:500])
                report['status'] = _overall(report['cases'])
                if report['status'] == 'verified' and len(report['cases']) != len(plan['workloads']):
                    report['status'] = 'unverified'
                write_capacity_report(directory / f'checkpoint-{index + 1}.json', report)
                if case['status'] in ('blocked', 'infrastructure-failure', 'interrupted'):
                    break
            if report['status'] == 'verified' and len(report['cases']) != len(plan['workloads']):
                report['status'] = 'unverified'
            write_capacity_report(destination, report)
            print('Capacity report: ' + str(destination))
            return 0 if report['status'] == 'verified' else 130 if any(case.get('user_interrupted') for case in report['cases']) else 1
    except KeyboardInterrupt:
        # Before execution there is no completed cell to invent. Existing case
        # checkpoints, if any, already retain everything collected.
        print('Capacity evaluation interrupted; no further requests were submitted.')
        return 130
    finally:
        if manager is not None:
            manager.adapter.close()
