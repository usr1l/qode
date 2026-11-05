"""DeepSeek native web/headless lifecycle with Qode's coordinated provider."""

from contextlib import nullcontext
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

from .deepseek_runtime import patch_runtime
from .harnesses import executable_version
from .model_relay import ModelRelay
from .model_selection import selected_config
from .executables import linux_node
from .terminal_text import terminal_text
from .state import atomic_write, browser_server_lease, prepare_state_directory


def launch_patch(config, endpoint, *, web):
    # JSON is a YAML subset. Values are data, never interpolated JS or shell code.
    entries = [
        {"id": "agent-default-model", "config": {"provider": "qode-local", "model": config.model}},
        {"id": "llm-pi-ai", "config": {"providers": {"qode-local": {
            "api": "openai-completions", "baseURL": endpoint, "apiKeyEnv": "QODE_RELAY_TOKEN",
            "timeoutMs": 0, "streamIdleTimeoutMs": 0,
            "retryPolicy": {"mode": "normal", "maxRetries": 0},
            "compat": {"supportsDeveloperRole": False, "maxTokensField": "max_tokens"},
            "models": [{"id": config.model, "contextWindow": config.context_tokens,
                        "maxTokens": config.max_output_tokens, "input": ["text", "image"]}],
        }}}},
        # Background title generation has a hard deadline upstream. Use local fallback titles.
        {"id": "session-title-llm", "disabled": True},
    ]
    return entries


def run_child(arguments, environment):
    """Own a child process group, forward interruption, and wait before relay cleanup."""
    child = subprocess.Popen(arguments, env=environment, start_new_session=True)
    handlers = {}
    stopped = []
    def forward(sig, _frame):
        if not stopped:
            stopped.append((sig, time.monotonic()))
        if child.poll() is None:
            try:
                os.killpg(child.pid, sig)
            except ProcessLookupError:
                pass
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            handlers[sig] = signal.signal(sig, forward)
        while child.poll() is None:
            try:
                child.wait(timeout=.2)
            except subprocess.TimeoutExpired:
                if stopped and time.monotonic() - stopped[0][1] > 10:
                    os.killpg(child.pid, signal.SIGKILL)
        return 128 + stopped[0][0] if stopped else child.returncode
    finally:
        try:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait(timeout=5)
            # Reap descendants that outlived the harness.
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        finally:
            for sig, handler in handlers.items():
                signal.signal(sig, handler)


def launch(config, *, prompt=None, session_id=None, web=True, port=8765, no_open=False, json_events=False):
    if web and json_events:
        raise ValueError("--json requires a headless task prompt")
    if not web and (not isinstance(prompt, str) or not prompt.strip()):
        raise ValueError('A terminal task needs a prompt: qode chat "your task"')
    if prompt is not None and len(prompt) > 100000:
        raise ValueError("Prompt exceeds 100000 characters")
    if session_id and (len(session_id) > 256 or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in session_id)):
        raise ValueError("Invalid DeepSeek session ID")
    if not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError("Port must be between 1 and 65535")
    executable, _ = executable_version(config.executable)
    runtime = patch_runtime(executable, apply=False)
    node = linux_node(config.model_service_node)
    config = selected_config(config)
    state = prepare_state_directory(config.state_dir)
    home = state / "deepseek"
    home.mkdir(mode=0o700, exist_ok=True)
    # The web lease protects only the interface; CLI tasks never hold it.
    with browser_server_lease(config.state_dir) if web else nullcontext():
        def transform(payload):
            # A provider's catalog maxTokens is metadata, not an enforced request cap.
            payload["max_tokens"] = min(payload.get("max_tokens", config.max_output_tokens), config.max_output_tokens)
            payload["temperature"] = config.temperature
            return payload
        relay = ModelRelay(config, transform=transform)
        try:
            with tempfile.TemporaryDirectory(prefix="launch-", dir=home) as temporary:
                patch = Path(temporary) / "qode.json"
                atomic_write(patch, json.dumps(launch_patch(config, relay.endpoint, web=web)))
                env = {**os.environ, "DSH_HOME": str(home), "DSH_TELEMETRY_DISABLED": "1",
                       "QODE_RELAY_TOKEN": "local-only",
                       "QODE_DSH_PACKAGE": str(runtime / "@deepseek-ai/dsh/package.json"), "PATH": str(Path(node).parent) + os.pathsep + os.environ.get("PATH", "")}
                preload = Path(__file__).resolve().parents[1] / "scripts/deepseek_runtime/network.mjs"
                args = [node, "--import", str(preload), str(Path(executable).resolve()), "--profile", "web" if web else "headless", "--patch", str(patch)]
                if web:
                    args += ["--host", "127.0.0.1", "--port", str(port)]
                    if no_open:
                        args.append("--no-open")
                    print(terminal_text(f"DeepSeek Harness | {config.model} | http://127.0.0.1:{port}"), flush=True)
                    print("Select your workspace in DeepSeek. Its interface manages permissions and sessions.", flush=True)
                else:
                    if json_events:
                        args.append("--json")
                    if session_id:
                        args += ["--session-id", session_id]
                    args += ["--", prompt]
                return run_child(args, env)
        finally:
            relay.close()
