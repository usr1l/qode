"""Shared native session identity validation without loading launch services."""


def validate_session_id(session_id):
    if not isinstance(session_id, str) or not session_id or len(session_id) > 256 or any(
            c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in session_id):
        raise ValueError("Invalid DeepSeek session ID")
    return session_id
