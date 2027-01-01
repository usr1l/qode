"""Prerequisites, platform discovery, and explicit LM Studio server commands."""

from dataclasses import replace
import json
import ipaddress
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from urllib.parse import urlsplit

from .coordination import model_access
from .model_transport import SERVICE_DIR
from .models import ModelManager
from .executables import capture, linux_node, inference_host_cli


def prerequisites(node="node"):
    if sys.platform != "linux" or sys.version_info < (3, 10):
        raise ValueError("Qode requires Linux Python 3.10+ (including WSL2)")
    node = linux_node(node)
    npm = shutil.which("npm", path=str(Path(node).parent) + os.pathsep + os.environ.get("PATH", ""))
    if not npm or npm.endswith((".cmd", ".exe")):
        raise ValueError("Linux npm is missing. Install Linux Node 22.19+ with npm")
    capture([npm, "--version"])
    return node, npm


def prerequisite_help():
    try:
        release = Path("/etc/os-release").read_text()
    except OSError:
        release = ""
    if any(value in release for value in ('ID=ubuntu', 'ID=debian', 'ID="ubuntu"')):
        command = "sudo apt update && sudo apt install python3 bash"
    elif 'ID=fedora' in release or 'ID="fedora"' in release:
        command = "sudo dnf install python3 bash"
    elif 'ID=arch' in release:
        command = "sudo pacman -S python bash"
    elif 'suse' in release:
        command = "sudo zypper install python3 bash"
    else:
        command = "Install Bash and Python 3.10+ using your distribution's package manager."
    return command + "\nInstall Linux Node 22.19+ and npm: https://nodejs.org/en/download\nOn WSL, install these inside Linux. Install LM Studio on the chosen inference host: https://lmstudio.ai/download"


def is_wsl():
    return "microsoft" in platform.release().lower() or "WSL_INTEROP" in os.environ


def endpoint_candidates(saved):
    result = [saved, "http://127.0.0.1:1234/v1"]
    if is_wsl():
        try:
            route = capture(["ip", "-4", "route", "show", "default"])
            for line in route.splitlines():
                words = line.split()
                if "via" in words:
                    result.append("http://" + words[words.index("via") + 1] + ":1234/v1")
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return list(dict.fromkeys(result))


def discover_executable(name, *, windows=False):
    """Discover without assuming usernames, WSL distributions, or drive letters."""
    if not windows:
        return shutil.which(name) or ""
    if not is_wsl():
        return ""
    found = shutil.which(name + ".exe")
    if found:
        return found
    try:
        # All cmd arguments here are fixed program names supplied by this module.
        if name not in {"lms", "node", "nvidia-smi"}:
            return ""
        lines = capture(["cmd.exe", "/c", "where", name + ".exe"]).splitlines()
        return capture(["wslpath", "-u", lines[0]]) if lines else ""
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""


def server_command(config, action):
    if action == "stop":
        with model_access(config.state_dir, exclusive=True):
            return _stop_server(config)
    if action == "status":
        manager = ModelManager(config)
        try:
            models = manager._catalog()
            print(f"Connected: {config.endpoint}; {len(models)} inventory entries")
        finally:
            manager.adapter.close()
        return 0
    if action != "start":
        raise ValueError("Unknown server command")
    arguments = server_start_command(config)
    executable = arguments[0]
    if _host_runtime(executable) is None:
        print("Starting the LM Studio daemon.", flush=True)
        capture([executable, "daemon", "up"], timeout=30)
        if _host_runtime(executable) is None:
            raise ValueError("LM Studio daemon startup could not be verified.")
    print(f"Starting LM Studio on {config.deployment}: bind {arguments[-1]}, port {arguments[-3]}", flush=True)
    subprocess.run(arguments, check=True, timeout=30)
    try:
        return server_command(config, "status")
    except (OSError, ValueError, RuntimeError) as exc:
        raise ValueError("LM Studio startup returned, but the configured endpoint is unreachable. "
                         "An existing server may use a different bind address. Check the host listener "
                         "and endpoint; Qode did not stop or restart it.") from exc


def _host_runtime(executable):
    """Check the host without launching it or using the configured HTTP address."""
    state = json.loads(capture([executable, "daemon", "status", "--json"]))
    if isinstance(state, dict):
        if state.get("status") == "not-running":
            return None
        pid = state.get("pid")
        if (state.get("status") == "running" and type(pid) is int and pid > 0
                and isinstance(state.get("isDaemon"), bool)):
            return pid, state["isDaemon"]
    raise ValueError("Cannot identify the running LM Studio process.")


def _server_running(executable, config):
    state = json.loads(capture([executable, "server", "status", "--json"]))
    if not isinstance(state, dict) or not isinstance(state.get("running"), bool):
        raise ValueError("Invalid LM Studio server status.")
    if state["running"]:
        endpoint = urlsplit(config.endpoint)
        port = endpoint.port or (443 if endpoint.scheme == "https" else 80)
        if type(state.get("port")) is not int or state["port"] != port:
            raise ValueError("LM Studio's running port does not match the configured endpoint.")
    return state["running"]


def _idle_models(executable):
    models = json.loads(capture([executable, "ps", "--json"]))
    if not isinstance(models, list) or any(
            not isinstance(model, dict) or model.get("status") != "idle"
            or type(model.get("queued")) is not int or model["queued"] != 0
            for model in models):
        raise ValueError("Cannot confirm all LM Studio models are idle with no queued requests.")
    return models


def _stop_server(config):
    executable = inference_host_cli(config)
    runtime = _host_runtime(executable)
    if runtime is None:
        print("LM Studio is already stopped.")
        return 0

    def check_owner():
        if _host_runtime(executable) != runtime:
            raise ValueError("LM Studio process changed during shutdown.")

    running = _server_running(executable, config)
    if running:
        _idle_models(executable)
        check_owner()
        print("Stopping the LM Studio HTTP server.", flush=True)
        capture([executable, "server", "stop"], timeout=30)
        if _server_running(executable, config):
            raise ValueError("LM Studio HTTP server is still running. Shutdown halted.")
    print("LM Studio HTTP server stopped.", flush=True)

    # The CLI still works with HTTP off. Recheck for work queued during shutdown.
    check_owner()
    if _idle_models(executable):
        print("Unloading all LM Studio models.", flush=True)
        capture([executable, "unload", "--all"], timeout=30)
        if _idle_models(executable):
            raise ValueError("LM Studio still has loaded models. Shutdown halted.")
    print("No LM Studio models remain loaded.", flush=True)
    check_owner()
    if not runtime[1]:
        raise ValueError("Quit the LM Studio desktop app manually to finish shutdown.")
    print("Stopping the LM Studio daemon.", flush=True)
    capture([executable, "daemon", "down"], timeout=30)
    if _host_runtime(executable) is not None:
        raise ValueError("LM Studio daemon shutdown could not be verified.")
    print("LM Studio daemon stopped.")
    return 0


def server_bind_address(config):
    """Use the saved interface, otherwise the explicitly configured endpoint IP."""
    host = config.lms_server_bind or urlsplit(config.endpoint).hostname
    if host == "localhost":
        host = "127.0.0.1"
    # RuntimeConfig validates both the endpoint and an explicit bind override.
    return str(ipaddress.ip_address(host))


def server_start_command(config):
    endpoint = urlsplit(config.endpoint)
    if endpoint.scheme != "http":
        raise ValueError("Managed server startup requires an http endpoint; start an HTTPS/proxy deployment on its host.")
    return [inference_host_cli(config), "server", "start", "--port", str(endpoint.port or 80),
            "--bind", server_bind_address(config)]


def doctor(config):
    failures = []
    def check(name, operation):
        try:
            value = operation()
            print(name + ": " + str(value))
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            failures.append(name)
            print(name + ": " + str(exc))
    check("Platform", lambda: platform.platform())
    check("Python", lambda: platform.python_version())
    check("Linux Node/npm", lambda: prerequisites(config.model_service_node))
    def sdk():
        value = json.loads((SERVICE_DIR / "node_modules/@lmstudio/sdk/package.json").read_text())
        if value.get("version") != "2.0.0":
            raise ValueError("Run ./setup.sh to install @lmstudio/sdk 2.0.0")
        return value["version"]
    check("LM Studio SDK", sdk)
    check("Server", lambda: server_command(config, "status"))
    from .harnesses import executable_version
    def harness_status():
        from .deepseek_runtime import patch_runtime
        resolved, version = executable_version(config.executable)
        patch_runtime(resolved, apply=False)
        return resolved, version
    check("DeepSeek Harness", harness_status)
    from .coordination import needs_recovery
    from .model_operations import ModelOperations
    from .inference_state import _records
    manager = ModelManager(config)
    try:
        job = ModelOperations(manager).snapshot()
        print("Model operation: " + json.dumps(job))
        pending = _records(config.state_dir)
        print("Unresolved inference: " + json.dumps(pending))
        if needs_recovery(job) or pending:
            failures.append("recovery")
    finally:
        manager.adapter.close()
    print("Readiness does not establish generation or cancellation. Test a prompt separately.")
    return 1 if failures else 0
