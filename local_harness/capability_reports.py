"""Versioned, bounded evaluation evidence shared with skill preflight.

Reports describe finite cases under a recorded model/profile/runtime identity.
They never grant permissions or assert universal model capability.
"""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re


SCHEMA = 'qode.capability-report'
VERSION = 1
MAX_REPORT_BYTES = 2 * 1024 * 1024
STATUSES = {'passed', 'failed', 'not-tested', 'infrastructure-failure'}
DIMENSIONS = ('correctness', 'formatting', 'permissions', 'completion', 'infrastructure')
DIMENSION_STATUSES = {'passed', 'failed', 'not-tested', 'denied', 'interrupted', 'unavailable'}
_ID = re.compile(r'[a-z0-9][a-z0-9-]{0,63}\Z')
_IDENTITY = ('model_key', 'runtime_version', 'profile', 'load_settings')


def validate_capability_id(value):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError('Invalid capability ID')
    return value


def _timestamp(value):
    if not isinstance(value, str) or len(value) > 64:
        raise ValueError('Invalid capability report timestamp')
    try:
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError as exc:
        raise ValueError('Invalid capability report timestamp') from exc
    if stamp.tzinfo is None:
        raise ValueError('Capability report timestamps need a timezone')
    return stamp.astimezone(timezone.utc)


def _bounded(value, *, depth=0):
    if depth > 12:
        raise ValueError('Capability report exceeds nesting limit')
    if value is None or type(value) is bool:
        return
    if type(value) in (int, float):
        if abs(value) > 2 ** 53 - 1 or not math.isfinite(value):
            raise ValueError('Capability report contains a nonfinite number')
        return
    if isinstance(value, str):
        if len(value) > 8192 or '\0' in value:
            raise ValueError('Capability report contains oversized text')
        return
    if isinstance(value, list) and len(value) <= 2048:
        for item in value:
            _bounded(item, depth=depth + 1)
        return
    if isinstance(value, dict) and len(value) <= 128:
        for key, item in value.items():
            if not isinstance(key, str) or len(key) > 128:
                raise ValueError('Invalid capability report field')
            _bounded(item, depth=depth + 1)
        return
    raise ValueError('Invalid or oversized capability report value')


def validate_report(value):
    """Return an isolated validated report; reject unknown schema versions."""
    _bounded(value)
    if not isinstance(value, dict) or value.get('schema') != SCHEMA or type(value.get('version')) is not int or value['version'] != VERSION:
        raise ValueError('Unsupported capability report schema/version')
    _timestamp(value.get('created_at'))
    if value.get('suite') not in ('core', 'extended') or value.get('surface') != 'terminal':
        raise ValueError('Unsupported capability report suite/surface')
    identity = value.get('identity')
    if not isinstance(identity, dict):
        raise ValueError('Capability report needs its model/runtime identity')
    for key in ('model_key', 'model_instance_id', 'runtime_version'):
        if not isinstance(identity.get(key), str) or not identity[key] or len(identity[key]) > 4096:
            raise ValueError('Capability report needs ' + key)
    if not isinstance(identity.get('profile'), dict) or not isinstance(identity.get('load_settings'), dict):
        raise ValueError('Capability report needs profile and loaded settings')
    result = deepcopy(value)
    cases = result.get('cases')
    if not isinstance(cases, list) or not 1 <= len(cases) <= 256:
        raise ValueError('Capability report needs bounded case results')
    seen = set()
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError('Invalid capability case result')
        for key in ('id', 'capability_id'):
            validate_capability_id(case.get(key))
        if case['id'] in seen:
            raise ValueError('Duplicate capability case identity')
        seen.add(case['id'])
        if not isinstance(case.get('status'), str) or case['status'] not in STATUSES:
            raise ValueError('Invalid capability case status')
        dimensions = case.get('dimensions')
        if not isinstance(dimensions, dict) or set(dimensions) != set(DIMENSIONS) or any(
                not isinstance(status, str) or status not in DIMENSION_STATUSES for status in dimensions.values()):
            raise ValueError('Invalid capability case dimensions')
        if case['status'] == 'passed' and any(status != 'passed' for status in dimensions.values()):
            raise ValueError('Passing capability case contradicts its dimensions')
        diagnostics = case.get('diagnostics', [])
        if not isinstance(diagnostics, list) or len(diagnostics) > 128:
            raise ValueError('Invalid capability diagnostics list')
        if diagnostics:
            from .diagnostics import validate_snapshot
            case['diagnostics'] = [validate_snapshot(snapshot) for snapshot in diagnostics]
    encoded = json.dumps(result, ensure_ascii=False, allow_nan=False).encode('utf-8')
    if len(encoded) > MAX_REPORT_BYTES:
        raise ValueError('Capability report exceeds size limit')
    return result


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate capability report field')
        result[key] = value
    return result


def read_report(path):
    """Read only the explicitly selected report, without executing any content."""
    with Path(path).expanduser().open('rb') as stream:
        data = stream.read(MAX_REPORT_BYTES + 1)
    if len(data) > MAX_REPORT_BYTES:
        raise ValueError('Capability report exceeds size limit')
    try:
        value = json.loads(data, object_pairs_hook=_unique_object,
                           parse_constant=lambda value: (_ for _ in ()).throw(ValueError('Nonfinite JSON number')))
    except (UnicodeError, RecursionError) as exc:
        raise ValueError('Invalid capability report JSON') from exc
    return validate_report(value)


def capability_evidence(report, capability_id, *, identity=None, max_age_days=30, now=None):
    """Assess a report against optional current identity and bounded freshness.

    Instance IDs identify a trial, but an otherwise identical reload does not
    invalidate evidence. No matching case means not-tested, never failed.
    """
    report = validate_report(report)
    validate_capability_id(capability_id)
    if type(max_age_days) not in (int, float) or not math.isfinite(max_age_days) or max_age_days < 0:
        raise ValueError('Invalid capability evidence freshness interval')
    result = {'capability_id': capability_id, 'status': 'not-tested', 'reason': 'No matching case was tested.',
              'tested_at': None}
    cases = [case for case in report['cases'] if case['capability_id'] == capability_id]
    if not cases:
        return result
    result['tested_at'] = report['created_at']
    stamp = _timestamp(report['created_at'])
    current = now or datetime.now(timezone.utc)
    if isinstance(current, str):
        current = _timestamp(current)
    if not isinstance(current, datetime) or current.tzinfo is None:
        raise ValueError('Evidence time needs a timezone')
    if stamp > current + timedelta(minutes=5) or current - stamp > timedelta(days=max_age_days):
        return {**result, 'status': 'stale', 'reason': 'Evidence timestamp is outside the freshness interval.'}
    if identity is not None:
        if not isinstance(identity, dict) or not all(key in identity for key in _IDENTITY):
            return {**result, 'status': 'stale', 'reason': 'Current model/runtime/profile identity is incomplete.'}
        if any(report['identity'].get(key) != identity[key] for key in _IDENTITY):
            return {**result, 'status': 'stale', 'reason': 'Model, runtime, profile or loaded settings changed.'}
        if any(key in identity and report['identity'].get(key) != identity[key]
               for key in ('runtime_patch_sha256', 'runtime_lock_sha256')):
            return {**result, 'status': 'stale', 'reason': 'Runtime patch definitions or dependency lock changed.'}
    statuses = {case['status'] for case in cases}
    status = ('failed' if 'failed' in statuses else 'infrastructure-failure' if 'infrastructure-failure' in statuses
              else 'not-tested' if 'not-tested' in statuses else 'passed')
    reason = {'passed': 'The recorded finite case checks passed.', 'failed': 'A recorded capability case failed.',
              'infrastructure-failure': 'The run could not establish capability because infrastructure failed.',
              'not-tested': 'The capability case was not executed or supported.'}[status]
    return {**result, 'status': status, 'reason': reason}
