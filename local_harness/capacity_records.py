"""Versioned private capacity evidence. Records never authorize operations."""

from copy import deepcopy
import json
import math
import os
from pathlib import Path
import re

SCHEMA = 'qode.capacity-report'
VERSION = 1
MAX_BYTES = 4 * 1024 * 1024
STATUSES = {'verified', 'failed', 'unverified', 'blocked', 'interrupted', 'infrastructure-failure', 'not-tested'}
CHECKS = {'correctness', 'formatting', 'completion', 'isolation', 'accounting', 'overlap', 'resources'}
WORKLOADS = {'short', 'sustained', 'asymmetric', 'near-full'}
UNSAFE_FLAGS = ('unknown_outcome', 'cleanup_pending', 'user_interrupted')


def _bounded(value, depth=0):
    if depth > 16:
        raise ValueError('Capacity record nesting exceeds its bound')
    if value is None or type(value) is bool:
        return
    if type(value) in (int, float):
        if not math.isfinite(value) or abs(value) > 2 ** 53 - 1:
            raise ValueError('Invalid capacity number')
        return
    if isinstance(value, str):
        if len(value) > 32768 or '\0' in value:
            raise ValueError('Invalid capacity text')
        return
    if isinstance(value, list) and len(value) <= 8192:
        for item in value:
            _bounded(item, depth + 1)
        return
    if isinstance(value, dict) and len(value) <= 128:
        for key, item in value.items():
            if not isinstance(key, str) or len(key) > 128:
                raise ValueError('Invalid capacity field')
            _bounded(item, depth + 1)
        return
    raise ValueError('Invalid or oversized capacity record')


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate capacity record field')
        result[key] = value
    return result


def read_json(path):
    with Path(path).expanduser().open('rb') as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('Capacity record exceeds its size limit')
    value = json.loads(data, object_pairs_hook=_unique,
        parse_constant=lambda _value: (_ for _ in ()).throw(ValueError('Nonfinite capacity number')))
    _bounded(value)
    return value


def _verified_dimensions(value):
    """Optional v1 dimensions cannot contradict a verified capacity result.

    Missing legacy dimensions and unrelated unknown observations remain valid;
    native permissions/agent quality are outside the direct-backend claim.
    """
    if 'dimensions' not in value:
        return
    dimensions = value['dimensions']
    if not isinstance(dimensions, dict) or any(
            key in dimensions and dimensions[key] != 'passed'
            for key in ('correctness', 'formatting', 'completion', 'infrastructure')):
        raise ValueError('Verified capacity contradicts its dimensions')


def validate_capacity_report(value):
    _bounded(value)
    if not isinstance(value, dict) or value.get('schema') != SCHEMA or type(value.get('version')) is not int or value['version'] != VERSION:
        raise ValueError('Unsupported capacity report schema/version')
    if not isinstance(value.get('identity'), dict) or not isinstance(value.get('plan'), dict):
        raise ValueError('Capacity report needs its model identity and plan')
    for name in ('model_key', 'model_instance_id', 'instance_reference'):
        if not isinstance(value['identity'].get(name), str) or not value['identity'][name]:
            raise ValueError('Capacity report needs ' + name)
    if not isinstance(value.get('status'), str) or value['status'] not in STATUSES:
        raise ValueError('Invalid capacity status')
    if value['status'] == 'verified' and any(name in value and value[name] is not False for name in UNSAFE_FLAGS):
        raise ValueError('Verified capacity cannot have an uncertain, pending or interrupted outcome')
    if value['status'] == 'verified':
        _verified_dimensions(value)
    plan = value['plan']
    if (type(plan.get('context_tokens')) is not int or not 1024 <= plan['context_tokens'] <= 262144
            or type(plan.get('concurrency')) is not int or plan['concurrency'] not in (1, 2, 4)
            or type(plan.get('output_tokens')) is not int or not 1 <= plan['output_tokens'] <= 16384
            or plan['output_tokens'] >= plan['context_tokens']
            or type(plan.get('fill_fraction')) not in (int, float) or not .5 <= plan['fill_fraction'] <= .98
            or not isinstance(plan.get('workloads'), list) or not 1 <= len(plan['workloads']) <= 4
            or any(not isinstance(name, str) for name in plan['workloads'])
            or any(name not in WORKLOADS for name in plan['workloads']) or len(set(plan['workloads'])) != len(plan['workloads'])):
        raise ValueError('Invalid capacity plan context/concurrency')
    if not isinstance(value.get('cases'), list) or not 1 <= len(value['cases']) <= 4:
        raise ValueError('Capacity report needs bounded workload results')
    seen = set()
    for case in value['cases']:
        if (not isinstance(case, dict) or not isinstance(case.get('status'), str) or case['status'] not in STATUSES
                or not isinstance(case.get('workload'), str) or case['workload'] not in WORKLOADS or case['workload'] in seen):
            raise ValueError('Invalid or duplicate capacity workload')
        seen.add(case.get('workload'))
        if not isinstance(case.get('requests'), list) or len(case['requests']) > plan['concurrency']:
            raise ValueError('Invalid capacity request results')
        identifiers = [request.get('request_id') for request in case['requests'] if isinstance(request, dict)]
        if (len(identifiers) != len(case['requests'])
                or any(not isinstance(identifier, str) or not identifier for identifier in identifiers)
                or len(set(identifiers)) != len(identifiers)):
            raise ValueError('Capacity request identities must be explicit and unique')
        if case['status'] == 'verified':
            _verified_dimensions(case)
            if any(name in case and case[name] is not False for name in UNSAFE_FLAGS):
                raise ValueError('Verified capacity cannot have an uncertain, pending or interrupted workload')
            checks = case.get('checks', {})
            if (not isinstance(checks, dict) or set(checks) != CHECKS or any(item != 'passed' for item in checks.values())
                    or len(case['requests']) != plan['concurrency']):
                raise ValueError('Verified capacity contradicts its checks')
            indices = [request.get('fixture_index') for request in case['requests']]
            if (any(type(index) is not int for index in indices)
                    or set(indices) != set(range(plan['concurrency']))):
                raise ValueError('Verified capacity requires every fixture index exactly once')
            if (not isinstance(case.get('overlap'), dict) or not isinstance(case.get('resources'), dict)
                    or case['overlap'].get('status') != 'verified' or case['resources'].get('status') != 'passed'):
                raise ValueError('Verified capacity needs verified backend overlap and memory coverage')
            overlap, resources = case['overlap'], case['resources']
            if (type(overlap.get('peak_active_predictions')) is not int
                    or overlap['peak_active_predictions'] != plan['concurrency']
                    or type(overlap.get('overlap_ms')) not in (int, float) or overlap['overlap_ms'] <= 0):
                raise ValueError('Verified capacity contradicts its backend overlap measurements')
            for minimum, floor, expected in (
                    ('minimum_available_ram_bytes', 'ram_floor_bytes', 2 * 1024 ** 3),
                    ('minimum_available_gpu_bytes', 'gpu_floor_bytes', 512 * 1024 ** 2)):
                if (type(resources.get(floor)) is not int or resources[floor] != expected
                        or type(resources.get(minimum)) is not int or resources[minimum] < expected):
                    raise ValueError('Verified capacity contradicts its memory floor measurements')
            if type(resources.get('probe_errors')) is not int or resources['probe_errors'] != 0:
                raise ValueError('Verified capacity needs complete resource monitoring')
            for request in case['requests']:
                _verified_dimensions(request)
                grade, accounting = request.get('grade', {}), request.get('accounting', {})
                if (not isinstance(grade, dict) or not isinstance(accounting, dict)
                        or request.get('exchange_confirmed') is not True or request.get('completion') != 'passed'
                        or request.get('infrastructure') != 'passed'
                        or any(grade.get(key) != 'passed' for key in ('correctness', 'formatting', 'isolation'))
                        or accounting.get('status') != 'passed'):
                    raise ValueError('Verified capacity contradicts its request evidence')
                prompt, output = accounting.get('prompt_tokens'), accounting.get('output_tokens')
                if (type(prompt) is not int or prompt < 1 or type(output) is not int or not 0 <= output <= plan['output_tokens']
                        or prompt + plan['output_tokens'] > plan['context_tokens']):
                    raise ValueError('Verified capacity contradicts provider token usage')
                near_full = case['workload'] == 'near-full' or case['workload'] == 'asymmetric' and request.get('fixture_index') == 0
                if (near_full and prompt < math.floor(plan['fill_fraction'] * (plan['context_tokens'] - plan['output_tokens']))
                        or case['workload'] == 'sustained' and output < 256):
                    raise ValueError('Verified capacity contradicts its required input/output workload length')
    if [case['workload'] for case in value['cases']] != plan['workloads'][:len(value['cases'])]:
        raise ValueError('Capacity workloads disagree with their plan')
    if value['status'] == 'verified' and (any(case['status'] != 'verified' for case in value['cases'])
                                        or len(value['cases']) != len(plan['workloads'])):
        raise ValueError('Verified capacity contradicts its workload results')
    if len(json.dumps(value, ensure_ascii=False, allow_nan=False).encode()) > MAX_BYTES:
        raise ValueError('Capacity report exceeds its size limit')
    return deepcopy(value)


def write_capacity_report(path, value):
    encoded = (json.dumps(validate_capacity_report(value), ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n').encode()
    if len(encoded) > MAX_BYTES:
        raise ValueError('Capacity report exceeds its size limit')
    descriptor = os.open(Path(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'wb') as stream:
        stream.write(encoded)
        stream.flush()
        os.fsync(stream.fileno())


def read_capacity_report(path):
    return validate_capacity_report(read_json(path))


def backend_overlap(evidence, *, case_id, identity, requests, concurrency):
    """Replay explicit backend slot states, never client/queue arrival order.

    The operator's adapter must derive normalized events from the versioned raw
    runtime/server trace, retaining its hash. This function never reads a path
    named inside the evidence, executes it, or treats it as permission.
    """
    result = {'status': 'unverified', 'basis': 'backend-evidence-unavailable',
              'peak_active_predictions': None, 'overlap_ms': None}
    if evidence is None:
        return result
    try:
        _bounded(evidence)
        if (not isinstance(evidence, dict) or evidence.get('schema') != 'qode.capacity-backend-evidence'
                or type(evidence.get('version')) is not int or evidence['version'] != 1):
            raise ValueError('Unsupported backend evidence schema')
        source = evidence.get('source', {})
        if (source.get('kind') != 'lmstudio-runtime-slot-trace'
                or not isinstance(source.get('engine_version'), str) or not source['engine_version']
                or source.get('clock') not in ('backend-monotonic', 'backend-timestamp')
                or not re.fullmatch('[a-f0-9]{64}', source.get('artifact_sha256', ''))):
            raise ValueError('Queue counts and client stream clocks do not verify backend slots')
        if (evidence.get('case_id') != case_id or evidence.get('model_instance_id') != identity['model_instance_id']
                or evidence.get('instance_reference') != identity.get('instance_reference')):
            raise ValueError('Backend evidence belongs to a different cell or loaded instance')
        allocation = evidence.get('allocation', {})
        if allocation:
            if (not isinstance(allocation, dict) or type(allocation.get('n_slots')) is not int
                    or allocation['n_slots'] < concurrency or type(allocation.get('n_ctx_slot')) is not int
                    or allocation['n_ctx_slot'] < 1 or type(allocation.get('kv_unified')) is not bool):
                raise ValueError('Backend allocation contradicts the requested prediction slots')
            settings = identity.get('load_settings', {})
            unified = settings.get('useUnifiedKvCache')
            if type(unified) is bool and allocation['kv_unified'] != unified:
                raise ValueError('Backend KV allocation differs from the loaded settings')
            if (allocation['kv_unified'] is False and type(settings.get('contextLength')) is int
                    and allocation['n_ctx_slot'] != settings['contextLength']):
                raise ValueError('Backend separate-cache context differs from the loaded settings')
        aggregate = evidence.get('identity_basis') == 'instance-scoped-occupied-slots'
        scope = evidence.get('scope', {})
        if aggregate:
            identifiers = evidence.get('backend_request_ids')
            if (not isinstance(identifiers, list) or len(identifiers) != concurrency
                    or any(not isinstance(item, str) or not item for item in identifiers)
                    or len(set(identifiers)) != concurrency or len(requests) != concurrency
                    or any(request.get('exchange_confirmed') is not True for request in requests)
                    or scope.get('complete_instance_capture') is not True or scope.get('idle_before') is not True
                    or scope.get('idle_after') is not True or scope.get('external_activity') is not False
                    or type(scope.get('coordinator_external_reservations')) is not int
                    or scope['coordinator_external_reservations'] != 0
                    or type(scope.get('started_ms')) not in (int, float)
                    or type(scope.get('ended_ms')) not in (int, float)
                    or scope['started_ms'] >= scope['ended_ms']):
                raise ValueError('Aggregate slots need complete exact-instance capture, idle boundaries and no external activity')
            backend_ids = set(identifiers)
        else:
            mapping = evidence.get('request_map')
            if not isinstance(mapping, list) or len(mapping) != len(requests):
                raise ValueError('Backend evidence needs every explicit request mapping')
            by_request = {request['request_id']: request for request in requests}
            backend_ids = set()
            for row in mapping:
                request = by_request.get(row.get('request_id'))
                if (request is None or row.get('provider_request_id') is None
                        or row['provider_request_id'] != request.get('provider_request_id')
                        or not isinstance(row.get('backend_request_id'), str) or not row['backend_request_id']
                        or row['backend_request_id'] in backend_ids or row.get('identity_basis') != 'explicit-request-id'):
                    raise ValueError('Backend requests cannot be joined by submission/arrival order')
                backend_ids.add(row['backend_request_id'])
            if len({row['request_id'] for row in mapping}) != len(requests):
                raise ValueError('Duplicate backend request mapping')
        events = evidence.get('events')
        if not isinstance(events, list) or not 2 <= len(events) <= 8192:
            raise ValueError('Backend evidence needs bounded processing/end events')
        active, ended = {}, set()
        peak, overlap, previous = 0, 0.0, None
        for event in events:
            stamp, slot, request_id, phase = (event.get('time_ms'), event.get('slot_id'),
                event.get('backend_request_id'), event.get('phase'))
            if (type(stamp) not in (int, float) or not math.isfinite(stamp) or stamp < 0
                    or previous is not None and stamp < previous or type(slot) is not int or slot < 0
                    or request_id not in backend_ids or phase not in ('processing', 'end')):
                raise ValueError('Invalid, unscoped or unordered backend event')
            if aggregate and not scope['started_ms'] <= stamp <= scope['ended_ms']:
                raise ValueError('Backend slot event falls outside its idle-bounded capture')
            if previous is not None and len(active) >= concurrency:
                overlap += stamp - previous
            previous = stamp
            if phase == 'processing':
                if request_id in ended or slot in active:
                    raise ValueError('Backend slot ownership is incomplete or conflicting')
                if request_id in active.values() and active.get(slot) != request_id:
                    raise ValueError('One request cannot occupy two prediction slots')
                active[slot] = request_id
                peak = max(peak, len(active))
            else:
                if active.get(slot) != request_id:
                    raise ValueError('Backend end has no matching active prediction slot')
                del active[slot]
                ended.add(request_id)
        if active or ended != backend_ids:
            raise ValueError('Backend trace does not finish every measured prediction')
        result.update(basis='instance-scoped-backend-slots' if aggregate else 'explicit-backend-slot-identities', source=deepcopy(source),
                      peak_active_predictions=peak, overlap_ms=overlap,
                      per_request_phase_correlation='unavailable' if aggregate else 'explicit-identities',
                      allocation=deepcopy(evidence.get('allocation', {})))
        if peak >= concurrency and overlap > 0:
            result['status'] = 'verified'
        else:
            result['reason'] = 'The backend trace did not show the requested active overlap.'
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        result['reason'] = str(exc)[:500]
    return result
