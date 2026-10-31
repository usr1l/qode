"""Native Codex terminal lifecycle with Qode's local provider and state."""

from pathlib import Path
from contextlib import closing
import sys
import threading

from .models import ModelManager
from .network import NetworkPolicy
from .relay import LocalResponsesAdapter
from .runtime import ConfigurationError, Runtime, _image_inputs
from .coordination import model_access
from .terminal_process import run_foreground
from .terminal_control import TerminalControl
from .inference_state import InferenceReservation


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
                unsupported = [str(tool.get("name") or tool.get("type") or "unknown")
                               for tool in payload.get("tools", [])
                               if tool.get("type") != "function" or tool.get("name") != "request_user_input"]
                if unsupported:
                    raise ValueError("This Qode version permits only native clarification questions. Unsupported tools: "
                                     + ", ".join(unsupported))
                state = models.state(config.model, refresh=True)
                if not state["ready"]:
                    raise ValueError("Qode model is not ready. " + state.get("message", "Check the loaded model and context settings."))
                network.status(refresh=True)

        runtime.set_network_access(network.status(refresh=True)["effective"] == "online")
        adapter = LocalResponsesAdapter(
            config.endpoint, config.instruction_policy, config.max_output_tokens,
            config.temperature, config.reasoning_effort, before_request=before_request,
            request_context=lambda payload: model_access(config.state_dir),
            reservation_factory=lambda payload: InferenceReservation(config.state_dir, config.endpoint, config.model))
        try:
            arguments, environment, workspace = runtime.prepare_terminal(adapter.endpoint)
            if session_id:
                # Explicit IDs must belong to Qode, just like browser resume.
                runtime.read_thread(session_id)
            with TerminalControl(config, arguments, environment, workspace) as control_endpoint:
                # The backend owns configuration. Remote resume rejects client
                # permission overrides; the TUI receives only interface options.
                arguments = [arguments[0], "--remote", control_endpoint]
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
                print(f"Codex | {config.model} | {config.context_tokens:,} context | {config.network_mode} network", flush=True)
                print("The configured model must already be loaded. /quit exits Codex.", flush=True)
                return run_foreground(arguments, environment, workspace)
        finally:
            try:
                adapter.close()
            finally:
                models.adapter.close()
