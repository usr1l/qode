"""Per-model defaults shared by loading, readiness and both harness interfaces."""

from copy import deepcopy
from dataclasses import replace
import os


SETTING_FIELDS = ("context_tokens", "max_output_tokens", "temperature", "model_load_options")
SESSION_ENV = {"context_tokens": "LOCAL_LLM_CONTEXT_TOKENS",
               "max_output_tokens": "LOCAL_LLM_MAX_OUTPUT_TOKENS",
               "temperature": "LOCAL_LLM_TEMPERATURE"}


def _merge(config, profile):
    settings = {name: deepcopy(getattr(config, name)) for name in SETTING_FIELDS}
    for name, value in profile.items():
        if name == "model_load_options" and isinstance(value, dict):
            options = settings[name]
            for option, setting in value.items():
                if isinstance(setting, dict) and isinstance(options.get(option), dict):
                    options[option] = {**options[option], **deepcopy(setting)}
                else:
                    options[option] = deepcopy(setting)
        else:
            settings[name] = deepcopy(value)
    return settings


def validate_settings(config, settings):
    """Validate a complete snapshot using the ordinary configuration rules."""
    if not isinstance(settings, dict) or set(settings) != set(SETTING_FIELDS):
        raise ValueError("Model settings must contain context, output, temperature and load options")
    # An empty profile map prevents recursive profile validation.
    replace(config, model_profiles={}, **settings)
    return deepcopy(settings)


def validate_model_profiles(config):
    profiles = config.model_profiles
    if not isinstance(profiles, dict) or len(profiles) > 64:
        raise ValueError("model_profiles must contain at most 64 model profiles")
    for key, profile in profiles.items():
        if (not isinstance(key, str) or not key.strip() or len(key) > 256
                or any(c in key for c in "\r\n\x00") or key in config.model_aliases):
            raise ValueError("model_profiles keys must be canonical downloaded model keys")
        if not isinstance(profile, dict) or set(profile) - set(SETTING_FIELDS):
            raise ValueError("Invalid model profile for " + key + "; allowed fields: " + ", ".join(SETTING_FIELDS))
        try:
            validate_settings(config, _merge(config, profile))
        except ValueError as exc:
            raise ValueError("Invalid model profile for " + key + ": " + str(exc)) from exc


def settings_for_model(config, model_key, *, session=True):
    """Session overrides > canonical model profile > saved global defaults.

    Resolve against the original config every time, so switching from A to B
    cannot inherit A's settings. No files or active clients are changed here.
    """
    key = config.model_aliases.get(model_key, model_key)
    settings = _merge(config, config.model_profiles.get(key, {}))
    for name, variable in SESSION_ENV.items():
        if session and variable in os.environ:
            # from_env already parsed and validated these temporary values.
            settings[name] = getattr(config, name)
    return validate_settings(config, settings)


def apply_request_settings(payload, settings):
    """Enforce the selected model's reply ceiling and sampling temperature."""
    maximum = payload.get("max_tokens", settings["max_output_tokens"])
    if type(maximum) is not int or maximum < 1:
        raise ValueError("max_tokens must be a positive integer")
    payload["max_tokens"] = min(maximum, settings["max_output_tokens"])
    payload["temperature"] = settings["temperature"]
    return payload
