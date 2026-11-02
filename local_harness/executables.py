"""Bounded executable discovery shared by installation and SDK workers."""

import json
from pathlib import Path
import re
import shutil
import subprocess


def capture(arguments, timeout=5):
    result = subprocess.run(arguments, capture_output=True, text=True, timeout=timeout, check=True)
    if len(result.stdout) > 65536:
        raise ValueError("Executable returned oversized diagnostic output")
    return result.stdout.strip()


def codex_version(executable, output):
    """Recognize upstream Codex without requiring a particular release."""
    if "-qode." in str(executable) or "-qode." in output:
        raise ValueError("Choose upstream Codex. The old branded cache is retained separately")
    match = re.fullmatch(r"codex-cli (\S+)", output.strip())
    if not match:
        raise ValueError("Selected executable did not report a Codex CLI version")
    return match.group(1)


def codex_install_directory():
    return Path.home() / ".local/share/qode/codex"


def default_codex_executable():
    found = shutil.which("codex")
    if found:
        return found
    root = codex_install_directory()
    for candidate in (root / "node_modules/.bin/codex", root / "0.163.0/node_modules/.bin/codex"):
        found = shutil.which(str(candidate))
        if found:
            return found
    return "codex"


def linux_node(executable="node"):
    found = shutil.which(str(Path(executable).expanduser()))
    if not found:
        raise ValueError("Linux Node 22+ is missing. Install it from https://nodejs.org/en/download")
    value = json.loads(capture([found, "-p", "JSON.stringify({platform:process.platform,major:Number(process.versions.node.split('.')[0])})"]))
    if not isinstance(value, dict) or value.get("platform") != "linux" or type(value.get("major")) is not int or value["major"] < 22:
        raise ValueError("Select Linux Node 22+, not an inherited Windows Node executable")
    return found


def inference_host_cli(config):
    """Resolve the LM Studio CLI for the configured inference operating system."""
    executable = shutil.which(str(Path(config.lms_executable).expanduser()))
    if not executable:
        raise ValueError("LM Studio CLI was not found. Run qode setup and configure its path")
    windows = executable.lower().endswith(".exe")
    if config.deployment == "wsl-windows" and not windows:
        raise ValueError("Choose the Windows lms.exe path for Windows LM Studio.")
    if config.deployment == "linux" and windows:
        raise ValueError("Choose the Linux LM Studio CLI for the Linux inference host.")
    return executable
