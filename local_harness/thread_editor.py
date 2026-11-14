"""Conversation preferences using the shared terminal value controls."""
from .profile_editor import choose_enum, edit_fields, set_draft_field
from .profile_store import validate_reasoning_change
from .thread_settings import save_thread, validate_thread_settings, view_thread


def edit_thread(config, session_id, pending, view, *, reasoning=None, effort_only=False):
    saved = view_thread(config, session_id, pending, reasoning=reasoning)
    if effort_only:
        field = next((field for field in saved['fields'] if field['path'] == ['reasoning_effort']), None)
        if field is None:
            view.say('No reasoning controls are available for the loaded model.')
            return None
        draft = saved['settings'].copy()
        view.say(field['description'])
        value = choose_enum(view, field, draft.get('reasoning_effort', field['default']))
        if value is None:
            return None
        set_draft_field(draft, field['path'], value)
    else:
        view.say('These settings apply to this chat. The loaded model and its physical capacity are shared.')
        draft = edit_fields(view, 'Chat settings', saved['settings'], saved['fields'], 'Save chat settings')
        if draft is False:
            return None
    draft = validate_thread_settings(draft)
    if session_id:
        draft = save_thread(config, session_id, draft, saved['revision'], reasoning=reasoning)['settings']
    else:
        validate_reasoning_change(draft, saved['settings'], reasoning)
    view.say('Chat settings saved.' if session_id else 'Settings apply to your next conversation.')
    return draft
