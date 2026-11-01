"""Launch user-selected harnesses with their own UI and a coordinated provider."""

from contextlib import closing
import os
from pathlib import Path
import re
import shutil
import sys

from .external_relay import ExternalModelRelay
from .terminal_process import run_foreground


_PROVIDER_ENV = {
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "ANTHROPIC_MODEL",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL", "ANTHROPIC_DEFAULT_OPUS_MODEL",
    "ANTHROPIC_SMALL_FAST_MODEL", "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_API_BASE",
    "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY", "CLAUDE_CODE_OAUTH_TOKEN",
    "OPENAI_ORG_ID", "OPENAI_PROJECT_ID", "QODE_MODEL_API_KEY",
    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy",
}
_PLACEHOLDERS = re.compile(r"\{(endpoint|base_url|model|context_tokens|max_output_tokens|session_id|prompt|image)\}")


def build_launch(config, profile, relay_endpoint, *, prompt=None, images=(), resume=False,
                 session_id=None, last=False, no_alt_screen=False):
    """Expand literal placeholders without shell evaluation or format syntax."""
    if not isinstance(profile, dict) or profile.get("protocol", "openai") not in {"openai", "anthropic"}:
        raise ValueError("Choose an OpenAI-compatible or Anthropic-compatible custom profile")
    if images and not profile.get("image_args"):
        raise ValueError("This launcher has no attachment mapping. Attach images through the harness's own interface.")
    if (resume or session_id or last) and not profile.get("resume_args"):
        raise ValueError("Resume through this harness's own interface; Qode does not translate its session format.")
    if last or resume and not session_id:
        raise ValueError("This harness requires an explicit session ID. Use its own session picker")
    if session_id and (not isinstance(session_id, str) or len(session_id) > 256 or any(c in session_id for c in "\x00\r\n")):
        raise ValueError("Invalid external conversation ID")
    if no_alt_screen:
        raise ValueError("Configure terminal display options in this harness's argument list.")
    executable = profile.get("executable")
    if not isinstance(executable, str) or not executable or "\x00" in executable:
        raise ValueError("The harness profile must name an executable")
    executable = str(Path(executable).expanduser())
    resolved = shutil.which(executable)
    if not resolved:
        raise ValueError("Harness executable was not found. Run qode harness select to review installation instructions.")
    arguments = profile.get("args", [])
    overrides = profile.get("env", {})
    if (not isinstance(arguments, list) or len(arguments) > 128
            or not all(isinstance(value, str) and "\x00" not in value for value in arguments)
            or not isinstance(overrides, dict)
            or not all(isinstance(key, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key)
                       and isinstance(value, str) and "\x00" not in value for key, value in overrides.items())):
        raise ValueError("Harness arguments and environment must be structured strings")
    endpoint = relay_endpoint.removesuffix("/v1") if profile.get("protocol") == "anthropic" else relay_endpoint
    replacements = {"endpoint": endpoint, "model": config.model, "context_tokens": str(config.context_tokens),
                    "base_url": relay_endpoint.removesuffix("/v1"), "session_id": session_id or "",
                    "prompt": prompt or "", "image": "", "max_output_tokens": str(config.max_output_tokens)}

    def expand(value):
        return _PLACEHOLDERS.sub(lambda match: replacements[match.group(1)], value)

    argv = [resolved, *(expand(value) for value in arguments)]
    if resume:
        argv.extend(expand(value) for value in profile["resume_args"])
    for image in images:
        replacements["image"] = str(Path(image).expanduser().resolve(strict=True))
        argv.extend(expand(value) for value in profile["image_args"])
    if prompt is not None:
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 100000 or "\x00" in prompt:
            raise ValueError("The initial prompt must contain 1 through 100000 characters")
        if not any("{prompt}" in value for value in arguments):
            argv.extend(["--", prompt])
    environment = {key: value for key, value in os.environ.items()
                   if key not in _PROVIDER_ENV and not key.startswith(("ANTHROPIC_", "OPENAI_", "AZURE_OPENAI_"))}
    environment.update({key: expand(value) for key, value in overrides.items()})
    environment.update(QODE_MODEL=config.model, QODE_MODEL_ENDPOINT=endpoint,
                       NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
    return argv, environment


def run_external(config, profile, prompt=None, images=(), resume=False, session_id=None,
                 last=False, no_alt_screen=False, relay_factory=None):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError("Run this harness in an interactive terminal.")
    # Validate unsupported requests before starting the listener or SDK adapter.
    options = dict(prompt=prompt, images=images, resume=resume, session_id=session_id,
                   last=last, no_alt_screen=no_alt_screen)
    build_launch(config, profile, "http://127.0.0.1:1/v1", **options)
    with closing((relay_factory or ExternalModelRelay)(config)) as relay:
        argv, environment = build_launch(config, profile, relay.endpoint, **options)
        print("Starting the selected harness with Qode's local model connection.", flush=True)
        print("Its own interface manages conversations and permissions. Exit it to return to the shell.", flush=True)
        return run_foreground(argv, environment)
