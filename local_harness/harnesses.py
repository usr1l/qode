"""DeepSeek discovery and explicit private installation."""

from dataclasses import replace
import os
from pathlib import Path
import re
import shutil
import subprocess

from .executables import capture, deepseek_install_directory
from .installation import prerequisites
from .prompts import confirm
from .terminal_ui import ask_text, detail, note


def executable_version(executable):
    resolved = shutil.which(str(Path(executable).expanduser()))
    if not resolved:
        raise ValueError("DeepSeek Harness is missing. Run qode harness configure")
    version = capture([resolved, "--version"])
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[\w.]+)?", version):
        raise ValueError("Executable did not report a DeepSeek Harness version")
    return resolved, version


def install_deepseek(node="node"):
    node, npm = prerequisites(node)
    root = deepseek_install_directory()
    environment = {**os.environ, "PATH": str(Path(node).parent) + os.pathsep + os.environ.get("PATH", "")}
    manifests = Path(__file__).resolve().parents[1] / "scripts/deepseek_runtime"
    root.mkdir(parents=True, exist_ok=True)
    for name in ("package.json", "package-lock.json"):
        shutil.copyfile(manifests / name, root / name)
    subprocess.run([npm, "ci", "--prefix", str(root), "--no-audit", "--no-fund"], env=environment, check=True)
    executable = str(root / "node_modules/.bin/dsh")
    from .deepseek_runtime import patch_runtime
    patch_runtime(executable)
    return executable


def choose_harness(config, name=None, *, ask=input):
    if name not in (None, "deepseek"):
        raise ValueError("Only DeepSeek Harness is supported")
    detail("Harness", "DeepSeek Harness (MIT; developer preview)")
    detail("Source", "https://github.com/deepseek-ai/deepseek-harness")
    executable = config.executable
    try:
        resolved, version = executable_version(executable)
        from .deepseek_runtime import patch_runtime
        patch_runtime(resolved, apply=False)
        detail("Detected", f"{resolved} ({version})")
    except (OSError, ValueError, subprocess.SubprocessError):
        detail("Private installation", str(deepseek_install_directory()))
        if confirm("Install DeepSeek Harness now?", ask=ask):
            executable = install_deepseek(config.model_service_node)
        else:
            supplied = ask_text("Existing dsh executable (blank to configure later)", ask=ask).strip()
            if supplied:
                executable_version(supplied)
                from .deepseek_runtime import patch_runtime
                patch_runtime(supplied, apply=False)
                executable = supplied
            else:
                note("Run qode harness configure when ready to install DeepSeek Harness.")
    return replace(config, terminal_harness="deepseek", executable=executable)
