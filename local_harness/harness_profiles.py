"""Legacy profile validation and current Codex executable configuration."""

import re

BUILTINS = {"qode", "codex", "claude"}
def validate_profiles(selected, profiles):
    if not isinstance(profiles, dict) or len(profiles) > 32:
        raise ValueError("harnesses must contain at most 32 launch profiles")
    for name, profile in profiles.items():
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", name) or name in {"qode", "codex"}:
            raise ValueError("Invalid custom harness name")
        if not isinstance(profile, dict) or set(profile) - {"executable", "args", "env", "resume_args", "image_args", "protocol", "version_args"}:
            raise ValueError("Invalid harness profile")
        if profile.get("protocol", "openai") not in ("openai", "anthropic"):
            raise ValueError("Harness protocol must be openai or anthropic")
        executable = profile.get("executable")
        if not isinstance(executable, str) or not executable or any(c in executable for c in "\x00\r\n"):
            raise ValueError("A harness needs an executable")
        for key in ("args", "resume_args", "image_args", "version_args"):
            value = profile.get(key, [])
            if not isinstance(value, list) or len(value) > 128 or any(not isinstance(v, str) or "\x00" in v or len(v) > 4096 for v in value):
                raise ValueError("Harness arguments must be a JSON string array")
        environment = profile.get("env", {})
        if not isinstance(environment, dict) or len(environment) > 64:
            raise ValueError("Harness env must map variable names to strings")
        for key, value in environment.items():
            if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) or not isinstance(value, str) or "\x00" in value:
                raise ValueError("Invalid harness environment mapping")
    if not isinstance(selected, str) or selected not in BUILTINS | set(profiles):
        raise ValueError("Select qode, codex, claude, or a configured harness")


def configure_harness(config, name=None, *, ask=input):
    """Configure Codex without starting it."""
    from dataclasses import replace
    from .harnesses import executable_version
    from .terminal_ui import ask_text, section
    if name not in (None, "codex"):
        raise ValueError("Only Codex is supported")
    section("Configure Codex")
    executable = ask_text("Codex executable", config.executable, ask=ask).strip() or config.executable
    executable_version(executable, codex=True)
    return replace(config, executable=executable)
