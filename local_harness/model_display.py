"""Readable model labels and inventory presentation without changing identity."""

from dataclasses import dataclass
import json
import re

from .terminal_text import terminal_text


_PRECISION = re.compile(r'(?:[@ _(\-])((?:I?Q\d(?:_[A-Z0-9]+)*|BF16|FP16|FP32|F16|F32))\)?$', re.I)


def _line(value):
    return terminal_text(str(value)).replace('\n', ' ').replace('\t', ' ').strip()


@dataclass(frozen=True)
class ModelLabel:
    family: str
    precision: str

    @property
    def name(self):
        return self.family + (' (' + self.precision + ')' if self.precision else '')


def model_label(key, name='', quantization=''):
    """Prefer server metadata; retain precision and variant tags such as UD."""
    if not name and str(key).startswith('qode-load-'):
        return ModelLabel(_line(key), '')
    source = _line(name or key)
    if not name or name == key or source.lower().endswith('.gguf'):
        source = source.rsplit('/', 1)[-1]
    source = re.sub(r'\.gguf$', '', source, flags=re.I)
    suffix = _PRECISION.search(source)
    key_suffix = _PRECISION.search(re.sub(r'\.gguf$', '', _line(key), flags=re.I))
    quantization = _line(quantization).upper() or (key_suffix.group(1).upper() if key_suffix else '')
    if suffix:
        quantization = quantization or suffix.group(1).upper()
        source = source[:suffix.start()]
    source = re.sub(r'[-_]+', ' ', source).strip()
    variant = 'UD' if re.search(r'\sUD$', source, re.I) else ''
    if variant:
        source = source[:-3].rstrip()
    source = re.sub(r'\bqwen\s*(?=\d)', 'Qwen ', source, flags=re.I)
    source = re.sub(r'\b(\d+(?:\.\d+)?)b\b', r'\1B', source, flags=re.I)
    return ModelLabel(source or _line(key), ', '.join(value for value in (quantization, variant) if value))


def inventory_label(row):
    return model_label(row['key'], row.get('name', ''), row.get('quantization', ''))


def _positive(value):
    return type(value) in (int, float) and 0 < value < float('inf')


def ordered_models(rows):
    return sorted(rows, key=lambda row: (inventory_label(row).family.casefold(),
                  row['size_bytes'] if _positive(row.get('size_bytes')) else float('inf'), row['key']))


def _tokens(value):
    return f'{value:,} tokens' if type(value) is int and value > 0 else 'not reported'


def profile_summary(settings):
    def tokens(value):
        return f'{value // 1024}K' if value % 1024 == 0 else f'{value:,}'
    parts = [tokens(settings['context_tokens']) + ' context', tokens(settings['max_output_tokens']) + ' output']
    options = settings['model_load_options']
    slots = options.get('maxParallelPredictions')
    if type(slots) is int:
        parts.append(f'{slots} slots')
    ratio = (options.get('gpu') or {}).get('ratio')
    if type(ratio) in (int, float):
        parts.append(f'{ratio:.0%} GPU')
    return ' | '.join(parts)


def inventory_lines(inventory):
    """Yield (text, detail-only) sections for CLI and interactive terminal views."""
    rows = ordered_models(inventory['models'])
    if not rows:
        yield 'No downloaded language models found. Download a model in LM Studio first.', False
        return
    groups = {}
    for row in rows:
        groups.setdefault(inventory_label(row).family, []).append(row)
    for family, members in groups.items():
        limits = {_tokens(row.get('max_context_tokens')) for row in members}
        shared_limit = next(iter(limits)) if len(limits) == 1 else None
        yield '\n' + family + (' | Model limit: ' + shared_limit if shared_limit else ''), False
        for row in members:
            label = inventory_label(row)
            size = f"{row['size_bytes'] / 1024 ** 3:.2f} GiB file" if _positive(row.get('size_bytes')) else 'File size not reported'
            state = 'Loaded' if row['loaded'] else 'Downloaded'
            if row['selected']:
                state += ' (selected)'
            yield f'  {label.precision or "Unspecified precision"} | {size} | {state}', False
            if not shared_limit:
                yield '    Model limit: ' + _tokens(row.get('max_context_tokens')), False
            yield '    Key: ' + _line(row['key']), True
            profile = row.get('settings')
            if profile:
                yield (f"    Load defaults: {_tokens(profile['context_tokens'])} context | "
                       f"{_tokens(profile['max_output_tokens'])} output | Temperature: {profile['temperature']}"), True
                yield '    Load options: ' + _line(json.dumps(profile['model_load_options'], sort_keys=True)), True
    loaded = [(row, instance) for row in rows for instance in row['instances']]
    if loaded:
        yield '\nLoaded models (reported settings)', False
    for row, instance in loaded:
        selected = ' (selected)' if instance['identifier'] == inventory['selected'] else ''
        yield '  ' + inventory_label(row).name + selected, False
        settings = instance.get('config', {})
        parallel = settings.get('parallel')
        slots = str(parallel) if type(parallel) is int and parallel > 0 else 'not reported'
        yield f"    Context: {_tokens(instance.get('context_tokens'))} | Parallel slots: {slots}", False
        flags = []
        for key, label in [('flash_attention', 'Flash attention'), ('offload_kv_cache_to_gpu', 'GPU KV cache')]:
            if type(settings.get(key)) is bool:
                flags.append(label + ': ' + ('On' if settings[key] else 'Off'))
        if flags:
            yield '    ' + ' | '.join(flags), False
        yield '    Instance: ' + _line(instance['identifier']), True
        yield '    Weight key: ' + _line(instance['model_key']), True
        for key, value in sorted(settings.items()):
            yield '      ' + _line(key) + ': ' + _line(json.dumps(value, ensure_ascii=False)), True
