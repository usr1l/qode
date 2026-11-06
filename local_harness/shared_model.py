"""One loaded language model shared by all local conversations."""

from .model_display import inventory_label, ordered_models
from .model_profiles import settings_for_model
from .config import MAX_OUTPUT_TOKENS


def shared_model_state(config, inventory):
    models = ordered_models(inventory['models'])
    choices = [{'key': row['key'], 'name': inventory_label(row).name, 'loaded': bool(row['instances'])}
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
        'maxTokens': min(MAX_OUTPUT_TOKENS, context - 1), 'input': instance['input_modalities'],
        'settings': settings}}


def provider_models(state):
    model = state.get('model')
    return [{key: model[key] for key in ('id', 'name', 'contextWindow', 'maxTokens', 'input')}] if model else []
