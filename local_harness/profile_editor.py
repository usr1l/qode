"""Terminal editing of the same persistent model profiles used by native web."""

from copy import deepcopy

from .coordination import model_access
from .model_profiles import REASONING_BUDGET_EFFORTS
from .models import ModelManager, ModelError
from .profile_store import read_profile, save_profile, field_value, set_field, reasoning_field_for_draft
from .shared_model import reasoning_capabilities


def edit_model_profile(config, current, view):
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
    reasoning = reasoning_capabilities(row.get('reasoning'))
    saved = read_profile(config, row['key'], reasoning=reasoning)
    draft = edit_fields(view, 'Model defaults: ' + row['name'], saved['settings'], saved['fields'],
                        'Save defaults for this model')
    if draft is False:
        return False
    result = save_profile(config, row['key'], draft, saved['revision'], reasoning=reasoning)
    view.say('Model defaults saved. Load settings apply on reload; generation defaults apply to new chats.')
    return result


def choose_enum(view, field, current):
    labels = field.get('choice_labels', {})
    disabled = field.get('disabled_choices', [])
    return view.choose(field['label'], [(item, labels.get(item, item)) for item in field['choices']
                                        if item not in disabled], current)


def set_draft_field(draft, path, value):
    set_field(draft, path, value)
    if path == ['reasoning_effort'] and value not in REASONING_BUDGET_EFFORTS:
        draft.pop('reasoning_budget_tokens', None)


def edit_fields(view, title, settings, fields, save_label):
    """Shared preset/custom editor for model defaults and conversation preferences."""
    draft = deepcopy(settings)
    selected = 0
    advanced = False

    def displayed(field, value):
        if value is None:
            value = field.get('default')
            if value is None:
                return field.get('placeholder', 'LM Studio default')
        if field.get('choice_labels'):
            return field['choice_labels'][value]
        if 'display_scale' in field:
            return f"{value * field['display_scale']:g}{field.get('display_unit', '')}"
        return str(value)

    def apply_value(field, value):
        set_draft_field(draft, field['path'], value)
        if field['path'] == ['reasoning_budget_tokens']:
            original = next(item for item in fields if item['path'] == field['path'])
            view.say(reasoning_field_for_draft(original, draft)['description'])

    while True:
        current_fields = [reasoning_field_for_draft(field, draft) for field in fields]
        choices = [(index, field['label'] + ': ' + displayed(field, field_value(draft, field['path'])))
                   for index, field in enumerate(current_fields)
                   if (advanced or not field.get('advanced'))
                   and (field['path'] != ['reasoning_budget_tokens']
                   or draft.get('reasoning_effort') in REASONING_BUDGET_EFFORTS
                   or 'reasoning_budget_tokens' in draft)]
        if any(field.get('advanced') for field in fields):
            choices.append(('advanced', 'Hide advanced tools' if advanced else 'Advanced tools...'))
        choices.extend([('save', save_label), ('cancel', 'Cancel')])
        chosen = view.choose(title, choices, selected)
        if chosen in (None, 'cancel'):
            return False
        if chosen == 'save':
            return draft
        if chosen == 'advanced':
            advanced = not advanced
            continue
        if type(chosen) is not int or not 0 <= chosen < len(fields):
            raise ValueError('Choose a displayed setting.')
        field = current_fields[chosen]
        if field.get('advanced') and not advanced:
            raise ValueError('Open Advanced tools to change this setting.')
        selected = chosen
        if field.get('description'):
            view.say(field['description'])
        if field['type'] == 'enum':
            value = choose_enum(view, field, field_value(draft, field['path'], field.get('default')))
            if value is None:
                continue
        elif field['type'] == 'bool':
            value = view.choose(field['label'], [(False, 'Off'), (True, 'On')],
                                field_value(draft, field['path']))
            if value is None:
                continue
        else:
            current_value = field_value(draft, field['path'])
            options = []
            if not field.get('unavailable'):
                options = [(item['value'], item['label']) for item in field['presets']]
                if current_value is not None and current_value not in [value for value, _ in options]:
                    options.insert(0, (current_value, displayed(field, current_value) + ' (current)'))
                options.append(('custom', 'Custom value...'))
            if field.get('optional'):
                options.insert(0, ('clear', field.get('placeholder', 'Model default')))
            selected_value = 'clear' if current_value is None and field.get('optional') else current_value
            value = view.choose(field['label'], options, selected_value)
            if value is None:
                continue
            if value == 'clear':
                draft.pop(field['path'][0], None)
                continue
            if value != 'custom':
                apply_value(field, value)
                continue
            kind = 'a whole number' if field['type'] == 'int' else 'a number'
            scale = field.get('display_scale', 1)
            unit = field.get('display_unit', '')
            hint = f"Enter {kind} from {field['min'] * scale:g} to {field['max'] * scale:g}{unit}."

            def parse(text):
                try:
                    value = int(text) if field['type'] == 'int' else float(text)
                    if field['min'] * scale <= value <= field['max'] * scale:
                        return value / scale if scale != 1 else value
                except ValueError:
                    pass
                raise ValueError(hint)

            value = view.edit_value(field['label'], current_value * scale if current_value is not None else None, hint, parse)
            if value is None:
                continue
        apply_value(field, value)
