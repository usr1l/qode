"""Pinned, checkout-local terminal libraries; startup never installs packages."""

import importlib.metadata
from pathlib import Path
import subprocess
import sys

RUNTIME = Path(__file__).resolve().parents[1] / "scripts/terminal_runtime"
VENDOR = RUNTIME / "vendor"
PINS = {"prompt_toolkit": "3.0.53", "wcwidth": "0.2.13"}


def enable_terminal_dependencies():
    installed = {(d.metadata.get("Name") or "").replace("-", "_"): d.version
                 for d in importlib.metadata.distributions(path=[str(VENDOR)])}
    if any(installed.get(name) != version for name, version in PINS.items()):
        return False
    if str(VENDOR) not in sys.path:
        sys.path.insert(0, str(VENDOR))
    return True


def install_terminal_dependencies():
    subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                    "--require-hashes", "--only-binary=:all:", "--no-compile", "--upgrade",
                    "--target", str(VENDOR), "-r", str(RUNTIME / "requirements.txt")], check=True)
