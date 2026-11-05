"""Bounded executable discovery shared by installation and SDK workers."""

import json
from pathlib import Path
import shutil
import subprocess


def capture(arguments, timeout=5):
    result = subprocess.run(arguments, capture_output=True, text=True, timeout=timeout, check=True)
    if len(result.stdout) > 65536:
        raise ValueError("Executable returned oversized diagnostic output")
    return result.stdout.strip()


DEEPSEEK_VERSION = "0.2.1-rc.5"


def deepseek_install_directory():
    return Path.home() / ".local/share/qode/deepseek"


def default_deepseek_executable():
    # Use Qode's private, tested runtime before general-purpose installations.
    private = deepseek_install_directory() / "node_modules/.bin/dsh"
    return str(private) if private.is_file() else shutil.which("dsh") or "dsh"


def linux_node(executable="node"):
    found = shutil.which(str(Path(executable).expanduser()))
    if not found:
        raise ValueError("Linux Node 22.19+ is missing. Install it from https://nodejs.org/en/download")
    value = json.loads(capture([found, "-p", "JSON.stringify({platform:process.platform,major:Number(process.versions.node.split('.')[0]),minor:Number(process.versions.node.split('.')[1])})"]))
    if not isinstance(value, dict) or value.get("platform") != "linux" or type(value.get("major")) is not int or value["major"] < 22 or (value["major"] == 22 and value.get("minor", 0) < 19):
        raise ValueError("Select Linux Node 22.19+, not an inherited Windows Node executable")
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
