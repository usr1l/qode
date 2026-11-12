"""Validate retained legacy settings; DeepSeek owns execution permissions."""
MODES = {"full-access", "default", "read-only"}


def validate_mode(mode):
    if not isinstance(mode, str) or mode not in MODES:
        raise ValueError("Permission mode must be full-access, default, or read-only.")
    return mode
