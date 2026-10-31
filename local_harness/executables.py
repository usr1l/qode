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


def linux_node(executable="node"):
    found = shutil.which(str(Path(executable).expanduser()))
    if not found:
        raise ValueError("Linux Node 22+ is missing. Install it from https://nodejs.org/en/download")
    value = json.loads(capture([found, "-p", "JSON.stringify({platform:process.platform,major:Number(process.versions.node.split('.')[0])})"]))
    if not isinstance(value, dict) or value.get("platform") != "linux" or type(value.get("major")) is not int or value["major"] < 22:
        raise ValueError("Select Linux Node 22+, not an inherited Windows Node executable")
    return found
