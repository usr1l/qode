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
    if action == "status":
        manager = ModelManager(config)
        try:
            models = manager._catalog()
            print(f"Connected: {config.endpoint}; {len(models)} inventory entries")
        finally:
            manager.adapter.close()
        return 0
    arguments = server_start_command(config)
    print(f"Starting LM Studio on {config.deployment}: bind {arguments[-1]}, port {arguments[-3]}", flush=True)
    subprocess.run(arguments, check=True, timeout=30)
    try:
        return server_command(config, "status")
    except (OSError, ValueError, RuntimeError) as exc:
        raise ValueError("LM Studio startup returned, but the configured endpoint is unreachable. "
                         "An existing server may use a different bind address. Check the host listener "
                         "and endpoint; Qode did not stop or restart it.") from exc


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
    from .model_operations import ModelOperations
    from .inference_state import _records
    manager = ModelManager(config)
    try:
        job = ModelOperations(manager).snapshot()
        print("Model operation: " + json.dumps(job))
        pending = _records(config.state_dir)
        print("Unresolved inference: " + json.dumps(pending))
        if job and job.get("phase") in {"unknown", "loading", "unloading", "preparing", "cancelling", "verifying"} or pending:
            failures.append("recovery")
    finally:
        manager.adapter.close()
    print("Readiness does not establish generation or cancellation. Test a prompt separately.")
    return 1 if failures else 0
