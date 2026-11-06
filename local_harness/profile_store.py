"""User-owned model settings with atomic, conflict-checked per-model saves."""

from dataclasses import replace
import hashlib
import json

from .config import configuration_path, saved_settings, update_settings, RuntimeConfig
from .model_profiles import settings_for_model, validate_settings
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
    'physicalBatchSize': [64, 128, 256, 512],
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


def source_path(config):
    return configuration_path(getattr(config, '_source_path', None))


def profile_view(config, key):
    validate_model_key(key)
    key = config.model_aliases.get(key, key)
    settings = settings_for_model(config, key, session=False)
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
    return {'key': key, 'settings': settings, 'revision': revision, 'configured': key in config.model_profiles,
            'fields': PROFILE_FIELDS}


def read_profile(config, key):
    return profile_view(saved_settings(source_path(config)), key)


def save_profile(config, key, settings, revision):
    validate_model_key(key)
    if not isinstance(revision, str) or len(revision) != 64:
        raise ValueError('Read the model settings before saving them.')
    def edit(current):
        view = profile_view(current, key)
        if view['revision'] != revision:
            raise ValueError('Model settings changed in another window. Reopen settings before saving.')
        validated = validate_settings(current, settings)
        validate_editable_fields(validated)
        return replace(current, model_profiles={**current.model_profiles, view['key']: validated})
    saved, _ = update_settings(edit, source_path(config))
    return profile_view(saved, key)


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
    if not isinstance(request, dict) or set(request) - {'action', 'key', 'settings', 'revision'}:
        raise ValueError('Invalid model settings request')
    config = RuntimeConfig.from_env(path)
    if request.get('action') == 'read' and set(request) == {'action', 'key'}:
        return read_profile(config, request['key'])
    if request.get('action') == 'save' and set(request) == {'action', 'key', 'settings', 'revision'}:
        return save_profile(config, request['key'], request['settings'], request['revision'])
    raise ValueError('Unknown model settings operation')
