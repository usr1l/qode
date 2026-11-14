"""One loaded language model shared by all local conversations."""

from .model_display import inventory_label, ordered_models
from .model_profiles import settings_for_model
from .config import MAX_OUTPUT_TOKENS


def loaded_capacity(instance):
    """Report load configuration without promising full context to every slot."""
    config = instance.get('config') or {}
    parallel = config.get('parallel')
    if type(parallel) is not int or not 1 <= parallel <= 128:
        parallel = None
    return {'schema': 'qode.loaded-capacity', 'version': 1,
            'configured_context_tokens': instance.get('context_tokens'),
            'configured_parallel_predictions': parallel,
            'active_predictions': None, 'queued_requests': None,
            'cache_sharing': 'not-reported',
            'verified_context_per_active_chat_tokens': None,
            'basis': 'loaded-configuration; concurrent full-context capacity unverified'}


def reasoning_capabilities(reasoning):
    """Describe choices and reserve a native pi-ai level for explicit Off."""
    reasoning = reasoning or {}
    options = reasoning.get('options', [])
    used = {'medium' if option['value'] == 'on' else option['value']
            for option in options if option['value'] != 'off'}
    projected = []
    for option in options:
        value = option['value']
        if value == 'off':
            # Native off and an unset effort share pi-ai's omitted option.
            # An explicit mapped effort is required to send LM Studio "none".
            native = next((level for level in ('minimal', 'low', 'medium', 'high', 'xhigh', 'max')
                           if level not in used), None)
            if native is None:
                continue
        else:
            native = 'medium' if value == 'on' else value
        projected.append({**option, 'native_effort': native})
    return {'options': projected, 'default': reasoning.get('default'), 'budget': reasoning.get('budget') is True}


def provider_reasoning(reasoning):
    wire = {'off': 'none', 'on': 'medium'}
    options = (reasoning or {}).get('options', [])
    return {'reasoningEfforts': {'off': None, **{
        option['native_effort']: wire.get(option['value'], option['value']) for option in options}}} if options else {}


def shared_model_state(config, inventory):
    models = ordered_models(inventory['models'])
    choices = [{'key': row['key'], 'name': inventory_label(row).name, 'loaded': bool(row['instances']),
                'reasoning': reasoning_capabilities(row.get('reasoning'))}
               for row in models]
    loaded = [(row, instance) for row in models for instance in row['instances']]
    if len(loaded) != 1:
        return {'status': 'unloaded' if not loaded else 'conflict', 'model': None, 'models': choices,
                'message': ('No model loaded. Use /models in the terminal.' if not loaded else
                            'Multiple models are loaded. Unload the extra models in LM Studio.')}
    row, instance = loaded[0]
    settings = settings_for_model(config, instance['model_key'])
    context = instance['context_tokens']
    if type(context) is not int or context < 2:
        return {'status': 'unavailable', 'model': None, 'models': choices,
                'message': 'Cannot verify the loaded model context capacity. Refresh LM Studio state.'}
    return {'status': 'loaded', 'message': 'Shared by all chats', 'models': choices, 'model': {
        'id': instance['identifier'], 'key': row['key'], 'name': inventory_label(row).name,
        'contextWindow': context,
        'capacity': loaded_capacity(instance),
        'maxTokens': min(MAX_OUTPUT_TOKENS, context - 1), 'input': instance['input_modalities'],
        'reasoning': reasoning_capabilities(instance.get('reasoning', row.get('reasoning'))),
        'settings': settings}}


def provider_models(state):
    model = state.get('model')
    return [{**{key: model[key] for key in ('id', 'name', 'contextWindow', 'maxTokens', 'input')},
             **provider_reasoning(model.get('reasoning'))}] if model else []
