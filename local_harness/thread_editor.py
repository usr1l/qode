"""Conversation preferences using the shared terminal value controls."""
from .profile_editor import edit_fields
from .thread_settings import save_thread, thread_fields, validate_thread_settings, view_thread


def edit_thread(config, session_id, pending, view):
    model = (getattr(view, 'shared_state', None) or {}).get('model')
    saved = thread_fields(view_thread(config, session_id, pending), model)
    view.say('These settings apply to this chat. The loaded model and its physical capacity are shared.')
    draft = edit_fields(view, 'Chat settings', saved['settings'], saved['fields'], 'Save chat settings')
    if draft is False:
        return None
    draft = validate_thread_settings(draft)
    if session_id:
        draft = save_thread(config, session_id, draft, saved['revision'], model=model)['settings']
    view.say('Chat settings saved.' if session_id else 'Settings apply to your next conversation.')
    return draft
