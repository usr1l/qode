"""Versioned numerical diagnostics shared by presentation and evaluation.

Snapshots contain no model content or tool arguments. Client-observed time never
establishes backend prefill/decode time. Activity times can overlap and must not
be added to derive a turn duration. Export is an explicit, private file write.
"""

from copy import deepcopy
import json
import math
import os
from pathlib import Path

from .terminal_ui import duration_ms_text

SCHEMA = 'qode.diagnostics'
VERSION = 1
MAX_NUMBER = 2 ** 53 - 1
TOKEN_FIELDS = ('input_tokens', 'output_tokens', 'cached_input_tokens',
                'cache_write_tokens', 'reasoning_tokens', 'total_tokens')


def _number(value, *, nullable=False, integer=False):
    if nullable and value is None:
        return None
    if (type(value) not in ((int,) if integer else (int, float))
            or not 0 <= value <= MAX_NUMBER or not math.isfinite(value)):
        raise ValueError('Invalid numerical diagnostics value')
    return value


def validate_snapshot(value):
    """Validate v1 and copy only its declared fields; reject untrusted strings."""
    if (not isinstance(value, dict) or value.get('schema') != SCHEMA
            or type(value.get('version')) is not int or value['version'] != VERSION
            or value.get('clock') != 'client-monotonic'):
        raise ValueError('Unsupported diagnostics snapshot')
    result = {'schema': SCHEMA, 'version': VERSION, 'clock': 'client-monotonic'}
    for key in ('duration_ms', 'model_busy_ms'):
        result[key] = _number(value.get(key))
    result['model_requests'] = _number(value.get('model_requests'), integer=True)
    result['first_visible_output_ms'] = _number(value.get('first_visible_output_ms'), nullable=True)
    tokens = value.get('tokens', {})
    if any(not isinstance(value.get(key), dict) for key in ('tokens', 'tools', 'approvals', 'compaction', 'coverage', 'dropped')):
        raise ValueError('Invalid diagnostics object')
    result['tokens'] = {key: _number(tokens.get(key), nullable=True, integer=True) for key in TOKEN_FIELDS}
    result['tokens']['reported_requests'] = _number(tokens.get('reported_requests'), integer=True)
    for key, fields in (('tools', ('completed', 'failed', 'active')),
                        ('approvals', ('count', 'active')),
                        ('compaction', ('count', 'failures', 'active'))):
        source = value.get(key, {})
        result[key] = {field: _number(source.get(field), integer=True) for field in fields}
        result[key]['busy_ms'] = _number(source.get('busy_ms'))
    compaction = value.get('compaction', {})
    for key in ('before_tokens', 'after_tokens'):
        result['compaction'][key] = _number(compaction.get(key), nullable=True, integer=True)
    basis = compaction.get('measurement_basis')
    if basis not in ('native-estimate', 'validated-tokenizer', 'unknown'):
        raise ValueError('Invalid diagnostics measurement basis')
    result['compaction']['measurement_basis'] = basis
    if type(compaction.get('durable_progress')) is not bool:
        raise ValueError('Invalid diagnostics compaction state')
    result['compaction']['durable_progress'] = compaction['durable_progress']
    coverage = value.get('coverage', {})
    enums = {'relay': ('available', 'unavailable', 'partial'),
             'tokens': ('provider-reported',),
             'correlation': ('explicit-request-identity', 'unavailable'),
             'timing': ('client-observed',), 'backend_phases': ('unavailable',)}
    result['coverage'] = {}
    for key, options in enums.items():
        if coverage.get(key) not in options:
            raise ValueError('Invalid diagnostics coverage')
        result['coverage'][key] = coverage[key]
    result['dropped'] = {key: _number(value.get('dropped', {}).get(key), integer=True)
                         for key in ('requests', 'tools', 'contexts')}
    return result


def format_diagnostics(value):
    """Compact terminal Details text; unknown provider values remain unknown."""
    data = validate_snapshot(value)
    count = lambda number: 'unknown' if number is None else f'{number:,}'
    first = data['first_visible_output_ms']
    tokens, tools, approvals, compact = (data[key] for key in ('tokens', 'tools', 'approvals', 'compaction'))
    lines = [f"Duration {duration_ms_text(data['duration_ms'])} | Model requests {data['model_requests']}"
             f" | First visible output {'unavailable' if first is None else duration_ms_text(first)}",
             'Reported tokens: input ' + count(tokens['input_tokens']) + ', output ' + count(tokens['output_tokens'])
             + ', cache read ' + count(tokens['cached_input_tokens']) + ', cache write ' + count(tokens['cache_write_tokens'])
             + ', reasoning ' + count(tokens['reasoning_tokens'])
             + f" ({tokens['reported_requests']}/{data['model_requests']} requests reported)",
             f"Tools {tools['completed']} completed, {tools['failed']} failed, {tools['active']} active"
             f" | Approvals {approvals['count']} | Compactions {compact['count']}, failures {compact['failures']}",
             f"Busy time: model {duration_ms_text(data['model_busy_ms'])}, tools {duration_ms_text(tools['busy_ms'])},"
             f" approvals {duration_ms_text(approvals['busy_ms'])}, compaction {duration_ms_text(compact['busy_ms'])} (overlap retained)",
             'Model intervals can include server waiting and processing; their separate times are unavailable. '
             'Backend prefill/decode and screen painting are not measured.']
    if compact['count']:
        lines.append('Context ' + count(compact['before_tokens']) + ' to ' + count(compact['after_tokens'])
                     + ' tokens (' + compact['measurement_basis'] + ')')
    if data['coverage']['relay'] != 'available' or any(data['dropped'].values()):
        lines.append('Coverage: relay ' + data['coverage']['relay'] + '; dropped counters ' + str(sum(data['dropped'].values())))
    return '\n'.join(lines)


def export_snapshot(value, path):
    """Create one private export without replacing any existing user file."""
    data = validate_snapshot(value)
    target = Path(path).expanduser()
    encoded = (json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + '\n').encode()
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'wb') as stream:
        stream.write(encoded)
    return deepcopy(data)
