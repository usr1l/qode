"""User-owned model settings with atomic, conflict-checked per-model saves."""

from copy import deepcopy
from dataclasses import replace
import hashlib
import json

from .config import MAX_OUTPUT_TOKENS, configuration_path, saved_settings, update_settings, RuntimeConfig
from .model_profiles import (REASONING_BUDGET_EFFORTS, REASONING_EFFORTS, REASONING_FIELDS,
                             settings_for_model, validate_settings)
from .models import validate_model_key


PROFILE_FIELDS = [
    {'path': ['context_tokens'], 'label': 'Context tokens', 'type': 'int', 'min': 1024, 'max': 262144},
    {'path': ['max_output_tokens'], 'label': 'Maximum output tokens', 'type': 'int', 'min': 1, 'max': 16384},
    {'path': ['temperature'], 'label': 'Temperature', 'type': 'float', 'min': 0, 'max': 2},
    {'path': ['model_load_options', 'gpu', 'ratio'], 'label': 'GPU offload (%)', 'type': 'float', 'min': 0, 'max': 1,
     'display_scale': 100, 'display_unit': '%', 'placeholder': 'Inherited default',
     'description': 'Share of offloadable model layers placed on the GPU, not VRAM usage. '
                    '0% offloads no model layers; 100% offloads all eligible layers. '
                    'Shared by all chats; reload the model to apply. GPU KV cache is a separate setting.'},
    {'path': ['model_load_options', 'maxParallelPredictions'], 'label': 'Prediction slots', 'type': 'int', 'min': 1, 'max': 32},
    {'path': ['model_load_options', 'evalBatchSize'], 'label': 'Evaluation batch size', 'type': 'int', 'min': 1, 'max': 65536},
    {'path': ['model_load_options', 'physicalBatchSize'], 'label': 'Physical batch size', 'type': 'int', 'min': 1, 'max': 65536},
    {'path': ['model_load_options', 'contextCheckpoints'], 'label': 'Context checkpoints', 'type': 'int', 'min': 0, 'max': 1024},
    *[{'path': ['model_load_options', key], 'label': label, 'type': 'bool'} for key, label in (
        ('useUnifiedKvCache', 'Unified KV cache'), ('flashAttention', 'Flash attention'),
        ('offloadKVCacheToGpu', 'GPU KV cache offload'))],
    *[{'path': ['model_load_options', key], 'label': label, 'type': 'enum',
       'choices': ['f32', 'f16', 'q8_0', 'q4_0', 'q4_1', 'iq4_nl', 'q5_0', 'q5_1']}
      for key, label in (('llamaKCacheQuantizationType', 'K cache precision'),
                         ('llamaVCacheQuantizationType', 'V cache precision'))],
]

# Common choices, not hardware-fit recommendations. Both editors consume these.
_PRESETS = {
    'context_tokens': [4096, 8192, 16384, 32768, 65536, 98304, 131072, 262144],
    'max_output_tokens': [512, 1024, 2048, 4096, 8192, 16384],
    'temperature': [0, .1, .3, .5, .7, 1],
    'ratio': [0, .08, .25, .5, .75, 1],
    'maxParallelPredictions': [1, 2, 4, 8, 16],
    'evalBatchSize': [128, 256, 512, 1024, 2048],
    'physicalBatchSize': [64, 128, 256, 512, 1024],
    'contextCheckpoints': [0, 4, 8, 16, 32],
}
for _field in PROFILE_FIELDS:
    _key = _field['path'][-1]
    if _key in _PRESETS:
        _field['presets'] = [{'value': value, 'label': (
            f'{value // 1024}K ({value:,} tokens)' if _key.endswith('_tokens') and value % 1024 == 0 else
            f'{value * 100:g}%' if _key == 'ratio' else str(value))} for value in _PRESETS[_key]]


def field_value(settings, path, default=None):
    value = settings
    for key in path:
        if not isinstance(value, dict) or key not in value:
            return default
        value = value[key]
    return value


def set_field(settings, path, value):
    target = settings
    for key in path[:-1]:
        target = target.setdefault(key, {})
    target[path[-1]] = value


def validate_editable_fields(settings):
    missing = object()
    for field in PROFILE_FIELDS:
        value = field_value(settings, field['path'], missing)
        if value is missing:
            continue  # Omitted load options remain backend defaults.
        kind = field['type']
        if kind == 'enum':
            if value not in field['choices'] and value is not False:
                raise ValueError('Invalid ' + field['label'])
            continue
        valid = (type(value) is bool if kind == 'bool' else
                 type(value) is int if kind == 'int' else type(value) in (int, float))
        if not valid or kind != 'bool' and not field['min'] <= value <= field['max']:
            raise ValueError('Invalid ' + field['label'])


def _reasoning_labels(reasoning):
    options = (reasoning or {}).get('options', [])
    return {item['value']: item['label'] for item in options
            if item['value'] in REASONING_EFFORTS and item['value'] != 'auto'}


def reasoning_fields(settings, reasoning, description):
    """Build the reasoning controls from the provider capabilities for this editor."""
    supported = _reasoning_labels(reasoning)
    if not supported and not any(key in settings for key in REASONING_FIELDS):
        return []
    default = supported.get((reasoning or {}).get('default'))
    default_label = f'Model default ({default})' if default else 'Model default'
    labels = {'auto': default_label, **supported}
    selected = settings.get('reasoning_effort', 'auto')
    disabled = []
    if selected not in labels:
        labels[selected] = selected.capitalize() + ' (unavailable on this model)'
        disabled.append(selected)
    description += (' Model default uses the provider setting; Qode does not choose effort from the task. '
                    'Tool access, permissions and concurrent requests are configured separately.')
    if not supported:
        description += ' This model has no available reasoning controls.'
    elif set(supported) <= {'on', 'off'}:
        description += ' This model exposes On/Off thinking, without graded effort levels.'
    else:
        description += (' Effort levels are supplied by this model; the same level name need not mean '
                        'the same amount of reasoning on another model.')
    fields = [{'path': ['reasoning_effort'], 'label': 'Reasoning effort', 'type': 'enum',
               'default': 'auto', 'choices': list(labels), 'choice_labels': labels,
               'disabled_choices': disabled, 'description': description}]
    budget_modes = [supported[mode] for mode in REASONING_BUDGET_EFFORTS if mode in supported]
    budget_supported = bool((reasoning or {}).get('budget') and budget_modes)
    if budget_supported or 'reasoning_budget_tokens' in settings:
        presets = [{'value': tokens, 'label': f'{tokens:,} tokens'}
                   for tokens in (64, 128, 256)] if budget_supported else []
        fields.append({'path': ['reasoning_budget_tokens'], 'label': 'Reasoning token budget',
                       'type': 'int', 'min': 1, 'max': MAX_OUTPUT_TOKENS - 1, 'optional': True,
                       'unavailable': not budget_supported, 'placeholder': 'Model default',
                       'presets': presets,
                       'description': ('Set a token cap for thinking with ' + ' or '.join(budget_modes) + ' reasoning. '
                                       'Thinking, the answer and tool calls share the maximum output tokens. '
                                       'Clear the cap to use the runtime thinking budget.' if budget_supported else
                                       'This model cannot use the saved reasoning budget. Clear it to resume.')})
    return fields


def reasoning_field_for_draft(field, settings):
    """Project an editor's current output allowance without changing saved values."""
    if field['path'] != ['reasoning_budget_tokens']:
        return field
    field = deepcopy(field)
    output = settings['max_output_tokens']
    field['max'] = min(field['max'], output - 1)
    field['presets'] = [item for item in field.get('presets', []) if item['value'] <= field['max']]
    if field.get('unavailable'):
        return field
    budget = settings.get('reasoning_budget_tokens')
    field['description'] += f' Total output limit: {output:,} tokens.'
    if field['max'] < field['min']:
        field['unavailable'] = True
        field['description'] += ' Increase maximum output before adding a thinking cap.'
    elif budget is not None:
        if budget < output:
            field['description'] += f' Budget left after the full thinking cap: {output - budget:,} tokens for the answer and tool calls.'
        else:
            field['description'] += ' Lower the thinking cap or increase maximum output before saving.'
    return field


def validate_reasoning_change(settings, previous, reasoning):
    """Validate new choices while preserving old preferences on model switches."""
    if reasoning is None:
        return
    effort = settings.get('reasoning_effort', 'auto')
    supported = _reasoning_labels(reasoning)
    if effort != 'auto' and effort != previous.get('reasoning_effort') and effort not in supported:
        raise ValueError('Choose a reasoning effort supported by this model, or Model default.')
    budget = settings.get('reasoning_budget_tokens')
    if (budget is not None and (budget != previous.get('reasoning_budget_tokens')
                                or effort != previous.get('reasoning_effort'))
            and not (reasoning.get('budget') and effort in supported)):
        raise ValueError('This model does not support a reasoning token budget.')


def source_path(config):
    return configuration_path(getattr(config, '_source_path', None))


def profile_view(config, key, *, reasoning=None):
    validate_model_key(key)
    key = config.model_aliases.get(key, key)
    settings = settings_for_model(config, key, session=False, include_reasoning=True)
    # The SDK accepts these aliases. Normalize only the editor's copied view;
    # reading settings must not rewrite the saved profile or loading defaults.
    ratio_path = ['model_load_options', 'gpu', 'ratio']
    ratio = field_value(settings, ratio_path)
    if isinstance(ratio, str) and ratio in ('off', 'max'):
        set_field(settings, ratio_path, 0 if ratio == 'off' else 1)
    validate_editable_fields({'model_load_options': {
        'gpu': settings['model_load_options'].get('gpu', {})}})
    revision = hashlib.sha256(json.dumps({'key': key, 'settings': settings,
        'profile': config.model_profiles.get(key)}, sort_keys=True, allow_nan=False).encode()).hexdigest()
    fields = PROFILE_FIELDS + reasoning_fields(settings, reasoning, 'Default for new chats using this model.')
    return {'key': key, 'settings': settings, 'revision': revision, 'configured': key in config.model_profiles,
            'fields': fields}


def read_profile(config, key, *, reasoning=None):
    return profile_view(saved_settings(source_path(config)), key, reasoning=reasoning)


def save_profile(config, key, settings, revision, *, reasoning=None):
    validate_model_key(key)
    if not isinstance(revision, str) or len(revision) != 64:
        raise ValueError('Read the model settings before saving them.')
    def edit(current):
        view = profile_view(current, key)
        if view['revision'] != revision:
            raise ValueError('Model settings changed in another window. Reopen settings before saving.')
        validated = validate_settings(current, settings)
        validate_editable_fields(validated)
        validate_reasoning_change(validated, view['settings'], reasoning)
        return replace(current, model_profiles={**current.model_profiles, view['key']: validated})
    saved, _ = update_settings(edit, source_path(config))
    return profile_view(saved, key, reasoning=reasoning)


def refresh_profiles(config):
    """Explicit controls refresh defaults without changing this client's route."""
    path = source_path(config)
    if not path.exists():
        return config
    saved = saved_settings(path)
    refreshed = replace(config, model_profiles=saved.model_profiles)
    object.__setattr__(refreshed, '_source_path', str(path))
    return refreshed


def bridge_request(path, request):
    if not isinstance(request, dict) or set(request) - {'action', 'key', 'settings', 'revision', 'reasoning'}:
        raise ValueError('Invalid model settings request')
    config = RuntimeConfig.from_env(path)
    fields = set(request) - {'reasoning'}
    reasoning = request.get('reasoning')
    if request.get('action') == 'read' and fields == {'action', 'key'}:
        return read_profile(config, request['key'], reasoning=reasoning)
    if request.get('action') == 'save' and fields == {'action', 'key', 'settings', 'revision'}:
        return save_profile(config, request['key'], request['settings'], request['revision'], reasoning=reasoning)
    raise ValueError('Unknown model settings operation')
