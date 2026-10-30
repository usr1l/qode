"""Native Codex terminal lifecycle with Qode's local provider and state."""

from pathlib import Path
from contextlib import closing
import os
import signal
import subprocess
import sys
import threading

from .models import ModelManager
from .network import NetworkPolicy
from .relay import LocalResponsesAdapter
from .runtime import ConfigurationError, Runtime, _image_inputs
from .coordination import model_access


# Run job-control setup in a fresh child interpreter, never preexec_fn in this
# threaded process. Descendants share a group that can be cleaned up as a unit.
_FOREGROUND_EXEC = """
import os, signal, sys
os.setpgid(0, 0)
signal.signal(signal.SIGTTOU, signal.SIG_IGN)
os.tcsetpgrp(0, os.getpgrp())
signal.signal(signal.SIGTTOU, signal.SIG_DFL)
os.execvpe(sys.argv[1], sys.argv[1:], os.environ)
"""


def _signal_terminal(process, sig):
    try:
        os.killpg(process.pid, sig)
    except ProcessLookupError:
        # The child may not have established its process group yet.
        if process.poll() is None:
            process.send_signal(sig)


def _restore_foreground(group):
    previous = signal.signal(signal.SIGTTOU, signal.SIG_IGN)
    try:
        os.tcsetpgrp(sys.stdin.fileno(), group)
    finally:
        signal.signal(signal.SIGTTOU, previous)


def run_terminal(config, *, prompt=None, images=(), resume=False, session_id=None,
                 last=False, no_alt_screen=False):
    """Give native Codex the foreground terminal; keep its local relay alive."""
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ConfigurationError("Run qode in an interactive terminal. Use qode web for the browser interface.")
    if session_id:
        Runtime._validate_session_id(session_id)
    if (session_id or last) and not resume:
        raise ValueError("A session ID or --last requires qode resume")
    if session_id and last:
        raise ValueError("Choose a session ID or --last, not both")
    if prompt is not None and (not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 100000):
        raise ValueError("The initial prompt must contain 1 through 100000 characters")
    image_paths = [Path(image).expanduser().resolve(strict=True) for image in images]
    _image_inputs(image_paths)

    with closing(Runtime(config)) as runtime:
        network = NetworkPolicy(config.network_mode)
        models = ModelManager(config)
        request_lock = threading.Lock()

        def before_request(payload):
            # Native TUI can also make background title requests. Serialize the
            # readiness probe and constrain every request to the configured model.
            with request_lock:
                if payload.get("model") != config.model:
                    raise ValueError("Choose the configured Qode model; change config.json to switch models.")
                if any(tool.get("type") != "function" or tool.get("name") != "request_user_input"
                       for tool in payload.get("tools", [])):
                    raise ValueError("This Qode version permits only native clarification questions.")
                state = models.state(config.model, refresh=True)
                if not state["ready"]:
                    raise ValueError("Qode model is not ready. " + state.get("message", "Check the loaded model and context settings."))
                network.status(refresh=True)

        runtime.set_network_access(network.status(refresh=True)["effective"] == "online")
        adapter = LocalResponsesAdapter(
            config.endpoint, config.instruction_policy, config.max_output_tokens,
            config.temperature, config.reasoning_effort, before_request=before_request,
            request_context=lambda payload: model_access(config.state_dir))
        process = None
        foreground = None
        previous_interrupt = None
        previous_terminate = None
        try:
            arguments, environment, workspace = runtime.prepare_terminal(adapter.endpoint)
            if session_id:
                # Explicit IDs must belong to Qode, just like browser resume.
                runtime.read_thread(session_id)
            if no_alt_screen:
                arguments.append("--no-alt-screen")
            if resume:
                arguments.extend(["resume", "--include-non-interactive"])
                if last:
                    arguments.append("--last")
                elif session_id:
                    arguments.append(session_id)
            for image in image_paths:
                arguments.extend(["--image", str(image)])
            if prompt is not None:
                arguments.extend(["--", prompt])
            print(f"Qode | {config.model} | {config.context_tokens:,} context | {config.network_mode} network", flush=True)
            print("The configured model must already be loaded. /quit exits Qode.", flush=True)
            # Codex owns the foreground group. Keep the relay alive if an
            # interrupt reaches the parent during the foreground transition.
            previous_interrupt = signal.signal(signal.SIGINT, lambda *_: None)

            def terminate(*_):
                raise SystemExit(143)

            previous_terminate = signal.signal(signal.SIGTERM, terminate)
            foreground = os.tcgetpgrp(sys.stdin.fileno())
            process = subprocess.Popen([sys.executable, "-c", _FOREGROUND_EXEC, *arguments],
                                       env=environment, cwd=workspace)
            return process.wait()
        finally:
            try:
                if process is not None:
                    if process.poll() is None:
                        _signal_terminal(process, signal.SIGTERM)
                        try:
                            process.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            pass
                    # Also clear a child left behind if the launcher exited first.
                    _signal_terminal(process, signal.SIGKILL)
                    process.wait(timeout=5)
            finally:
                try:
                    if foreground is not None:
                        _restore_foreground(foreground)
                finally:
                    if previous_interrupt is not None:
                        signal.signal(signal.SIGINT, previous_interrupt)
                    if previous_terminate is not None:
                        signal.signal(signal.SIGTERM, previous_terminate)
                    adapter.close()
