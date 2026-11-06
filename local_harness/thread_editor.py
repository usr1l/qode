"""Conversation preferences using the shared terminal value controls."""
from .profile_editor import edit_fields
from .thread_settings import save_thread, validate_thread_settings, view_thread


def edit_thread(config, session_id, pending, view):
    saved = view_thread(config, session_id, pending)
    view.say('These settings apply to this chat. The loaded model and its physical capacity are shared.')
    draft = edit_fields(view, 'Chat settings', saved['settings'], saved['fields'], 'Save chat settings')
    if draft is False:
        return None
    draft = validate_thread_settings(draft)
    if session_id:
        draft = save_thread(config, session_id, draft, saved['revision'])['settings']
    view.say('Chat settings saved.' if session_id else 'Settings apply to your next conversation.')
    return draft
