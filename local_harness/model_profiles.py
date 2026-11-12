"""Per-model defaults shared by loading, readiness and both harness interfaces."""

from copy import deepcopy
from dataclasses import replace
import os


SETTING_FIELDS = ("context_tokens", "max_output_tokens", "temperature", "model_load_options")
REASONING_FIELDS = ("reasoning_effort", "reasoning_budget_tokens")
REASONING_EFFORTS = ("auto", "off", "on", "minimal", "low", "medium", "high", "xhigh", "max")
REASONING_BUDGET_EFFORTS = ("on", "medium")
SESSION_ENV = {"context_tokens": "LOCAL_LLM_CONTEXT_TOKENS",
               "max_output_tokens": "LOCAL_LLM_MAX_OUTPUT_TOKENS",
               "temperature": "LOCAL_LLM_TEMPERATURE"}


def reasoning_overrides():
    """Read an explicit execution override without activating the legacy default."""
    effort = os.environ.get('LOCAL_LLM_REASONING_EFFORT')
    if effort is None:
        return {}
    if effort == 'none':
        effort = 'off'
    if effort not in REASONING_EFFORTS:
        raise ValueError('Invalid LOCAL_LLM_REASONING_EFFORT')
    return {'reasoning_effort': effort}


def thread_execution_overrides(config):
    return {**{key: getattr(config, key) for key, variable in SESSION_ENV.items() if variable in os.environ},
            **reasoning_overrides()}


def validate_reasoning_preferences(settings):
    effort = settings.get('reasoning_effort', 'auto')
    if effort not in REASONING_EFFORTS:
        raise ValueError('Invalid reasoning effort')
    if 'reasoning_budget_tokens' in settings:
        budget = settings['reasoning_budget_tokens']
        if type(budget) is not int or not 1 <= budget < settings['max_output_tokens']:
            raise ValueError('Reasoning budget must be a positive integer below maximum output tokens')
        if effort not in REASONING_BUDGET_EFFORTS:
            raise ValueError('A reasoning token budget requires On or Medium reasoning')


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
    if (not isinstance(settings, dict) or not set(SETTING_FIELDS) <= set(settings)
            or set(settings) - {*SETTING_FIELDS, *REASONING_FIELDS}):
        raise ValueError("Model settings must contain context, output, temperature and load options, with optional reasoning preferences")
    # An empty profile map prevents recursive profile validation.
    replace(config, model_profiles={}, **{key: settings[key] for key in SETTING_FIELDS})
    validate_reasoning_preferences(settings)
    return deepcopy(settings)


def validate_model_profiles(config):
    profiles = config.model_profiles
    if not isinstance(profiles, dict) or len(profiles) > 64:
        raise ValueError("model_profiles must contain at most 64 model profiles")
    for key, profile in profiles.items():
        if (not isinstance(key, str) or not key.strip() or len(key) > 256
                or any(c in key for c in "\r\n\x00") or key in config.model_aliases):
            raise ValueError("model_profiles keys must be canonical downloaded model keys")
        if not isinstance(profile, dict) or set(profile) - {*SETTING_FIELDS, *REASONING_FIELDS}:
            raise ValueError("Invalid model profile for " + key + "; allowed fields: " +
                             ", ".join((*SETTING_FIELDS, *REASONING_FIELDS)))
        try:
            validate_settings(config, _merge(config, profile))
        except ValueError as exc:
            raise ValueError("Invalid model profile for " + key + ": " + str(exc)) from exc


def settings_for_model(config, model_key, *, session=True, include_reasoning=False):
    """Session overrides > canonical model profile > saved global defaults.

    Resolve against the original config every time, so switching from A to B
    cannot inherit A's settings. No files or active clients are changed here.
    """
    key = config.model_aliases.get(model_key, model_key)
    settings = _merge(config, config.model_profiles.get(key, {}))
    if not include_reasoning:
        for name in REASONING_FIELDS:
            settings.pop(name, None)
    for name, variable in SESSION_ENV.items():
        if session and variable in os.environ:
            # from_env already parsed and validated these temporary values.
            settings[name] = getattr(config, name)
    return validate_settings(config, settings)
