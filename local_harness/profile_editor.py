"""Terminal editing of the same persistent model profiles used by native web."""

from copy import deepcopy

from .coordination import model_access
from .models import ModelManager, ModelError
from .profile_store import read_profile, save_profile, field_value, set_field


def edit_model_profile(config, current, view, ask):
    manager = ModelManager(config)
    try:
        with model_access(config.state_dir):
            inventory = manager.inventory(current)
        row = next((row for row in inventory['models'] if row['key'] == current or
                    any(i['identifier'] == current for i in row['instances'])), None)
        if row is None:
            raise ModelError('Open /models and select an installed model before editing settings.')
    finally:
        manager.adapter.close()
    saved = read_profile(config, row['key'])
    draft = deepcopy(saved['settings'])
    fields = saved['fields']
    while True:
        choices = [(index, field['label'] + ': ' + str(field_value(draft, field['path'])
                    if field_value(draft, field['path']) is not None else 'LM Studio default'))
                   for index, field in enumerate(fields)]
        choices.extend([('save', 'Save defaults for this model'), ('cancel', 'Cancel')])
        chosen = view.choose('Model defaults: ' + row['name'], choices, 0)
        if chosen in (None, 'cancel'):
            return False
        if chosen == 'save':
            result = save_profile(config, row['key'], draft, saved['revision'])
            view.say('Model defaults saved. Use /models to reload changed load settings. Other models are unchanged.')
            return result
        if type(chosen) is not int or not 0 <= chosen < len(fields):
            raise ValueError('Choose a displayed setting.')
        field = fields[chosen]
        if field['type'] == 'enum':
            value = view.choose(field['label'], [(item, item) for item in field['choices']],
                                field_value(draft, field['path']))
            if value is None:
                continue
        elif field['type'] == 'bool':
            value = view.choose(field['label'], [(False, 'Off'), (True, 'On')],
                                field_value(draft, field['path']))
            if value is None:
                continue
        else:
            view.say(field['label'] + f" ({field['min']} to {field['max']}). Enter keeps the current value.")
            text = ask('New value: ').strip()
            if not text:
                continue
            try:
                value = int(text) if field['type'] == 'int' else float(text)
                if not field['min'] <= value <= field['max']:
                    raise ValueError()
            except ValueError:
                view.say('Enter a number within the displayed range.')
                continue
        set_field(draft, field['path'], value)
