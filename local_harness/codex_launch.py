"""Launch upstream Codex with a local provider and its native tool policy."""

import os
from pathlib import Path
import shutil
import uuid

from .runtime import ConfigurationError, DISABLED_FEATURES, _toml_value, codex_context
from .relay import STREAM_IDLE_TIMEOUT_MS
from .state import prepare_state_directory


def retire_generated_config(home):
    """Back up only the recognizable old Qode-generated browser configuration."""
    import fcntl

    with (home / ".qode-config.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        marker = home / ".qode-native-config"
        if marker.exists():
            return
        path = home / "config.toml"
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 65536:
            marker.touch(mode=0o600)
            return
        try:
            with path.open(encoding="utf-8") as stream:
                text = stream.read(65537)
            lines = set(text.splitlines()) if len(text) <= 65536 else set()
        except UnicodeError:
            marker.touch(mode=0o600)
            return  # Native Codex reports invalid user configuration itself.
        signature = {
            "model_provider": "local_harness", "project_doc_max_bytes": 0, "mcp_servers": {},
            "features": {**{name: False for name in DISABLED_FEATURES}, "skip_host_skill_discovery": True},
        }
        if all(key + " = " + _toml_value(value) in lines for key, value in signature.items()):
            backup = home / ("config.toml.before-native-terminal-" + uuid.uuid4().hex)
            path.rename(backup)
        marker.touch(mode=0o600)


def prepare_terminal(config, endpoint):
    """Keep native history; override model routing without overriding permissions."""
    executable = shutil.which(str(Path(config.executable).expanduser()))
    if not executable:
        raise ConfigurationError("Codex executable was not found; configure CODEX_EXECUTABLE")
    state = prepare_state_directory(config.state_dir)
    home = state / "codex"
    home.mkdir(mode=0o700, exist_ok=True)
    retire_generated_config(home)
    settings = {
        "model": config.model, "model_provider": "local_harness",
        "model_context_window": config.context_tokens,
        "model_auto_compact_token_limit": codex_context(config)[1],
        "model_reasoning_effort": config.reasoning_effort,
        "analytics": {"enabled": False}, "feedback": {"enabled": False},
        "otel": {"exporter": "none", "trace_exporter": "none", "metrics_exporter": "none"},
        "model_providers.local_harness": {
            "name": "Local model", "base_url": endpoint, "wire_api": "responses",
            "requires_openai_auth": False, "supports_websockets": False,
            "request_max_retries": 0, "stream_max_retries": 0,
            "stream_idle_timeout_ms": STREAM_IDLE_TIMEOUT_MS,
        },
    }
    arguments = [executable, "--no-daemon"]
    for key, value in settings.items():
        arguments.extend(["-c", key + "=" + _toml_value(value)])
    environment = {**os.environ, "CODEX_HOME": str(home),
                   "PATH": str(Path(executable).parent) + os.pathsep + os.environ.get("PATH", os.defpath)}
    return arguments, environment, Path.cwd()
