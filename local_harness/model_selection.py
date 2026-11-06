"""Verified active model selection, separate from the saved startup default."""

from dataclasses import replace
import json
import os
from pathlib import Path
import time

from .state import atomic_write
from .model_profiles import settings_for_model, validate_settings


def _selection_path(config):
    return Path(config.state_dir) / "active-model.json"


def read_active_selection(config):
    path = _selection_path(config)
    if not path.exists():
        return None
    try:
        if path.stat().st_size > 65536:
            raise ValueError("Active model state is too large")
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict) or value.get("version") != 1:
            raise ValueError("Invalid active model state")
        for name in ("endpoint", "identifier", "model_key"):
            item = value.get(name)
            if not isinstance(item, str) or not item or "\x00" in item or "\n" in item:
                raise ValueError("Invalid active model state")
        effort = value.get("reasoning_effort")
        if effort is not None and effort not in ("none", "minimal", "low", "medium", "high", "xhigh"):
            raise ValueError("Invalid active model reasoning effort")
        if "settings" in value:
            validate_settings(config, value["settings"])
    except (OSError, ValueError) as exc:
        raise ValueError("Cannot read active model selection; inspect active-model.json before continuing.") from exc
    return value if value["endpoint"].rstrip("/") == config.endpoint.rstrip("/") else None


def selected_config(config):
    """Resolve a new client's selection without rewriting its saved defaults."""
    if "LOCAL_LLM_MODEL" in os.environ:
        return config
    value = read_active_selection(config)
    if not value:
        return config
    changes = {"model": value["identifier"]}
    if value.get("reasoning_effort") is not None:
        changes["reasoning_effort"] = value["reasoning_effort"]
    selected = replace(config, **changes)
    if hasattr(config, '_source_path'):
        object.__setattr__(selected, '_source_path', config._source_path)
    return selected


def save_active_selection(config, identifier, model_key, reasoning_effort=None, *, settings=None):
    """Caller owns exclusive model access and has verified this instance."""
    path = _selection_path(config)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    value = {"version": 1, "endpoint": config.endpoint, "identifier": identifier,
             "model_key": model_key, "reasoning_effort": reasoning_effort, "updated": time.time()}
    value["settings"] = (settings_for_model(config, model_key) if settings is None
                         else validate_settings(config, settings))
    atomic_write(path, json.dumps(value, indent=2) + "\n")
    path.chmod(0o600)


def clear_active_selection(config, identifier):
    """Remove only the verified selection that the caller explicitly unloaded."""
    value = read_active_selection(config)
    if value and value["identifier"] == identifier:
        _selection_path(config).unlink(missing_ok=True)


class ModelSelection:
    """Minimal model/effort state for management commands, without an agent."""

    def __init__(self, config):
        selected = selected_config(config)
        self.selected = selected.model
        self.effort = selected.reasoning_effort

    def status(self):
        return {"model": self.selected, "reasoning_effort": self.effort}

    def set_model(self, identifier, *, reasoning_effort=None):
        self.selected = identifier
        if reasoning_effort is not None:
            self.effort = reasoning_effort
