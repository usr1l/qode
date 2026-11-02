"""Codex discovery, installation, and launch."""

from dataclasses import replace
import os
from pathlib import Path
import shutil
import subprocess

from .executables import codex_install_directory, codex_version
from .installation import capture, prerequisites
from .prompts import confirm
from .terminal_ui import ask_text, detail, note, styled

CODEX_SOURCE = "https://github.com/openai/codex"


def executable_version(executable, *, codex=False, version_args=None):
    resolved = shutil.which(str(Path(executable).expanduser()))
    if not resolved:
        raise ValueError("Executable not found: " + executable)
    arguments = ["--version"] if version_args is None else version_args
    version = capture([resolved, *arguments]) if arguments else "version not reported"
    if codex:
        codex_version(resolved, version)
    return resolved, version


def available_harnesses(config):
    resolved = shutil.which(str(Path(config.executable).expanduser()))
    version = None
    try:
        resolved, version = executable_version(config.executable, codex=True)
        status = "open source; " + version
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        status = "open source; unavailable: " + str(exc)
    return [{"name": "codex", "label": "Codex CLI", "availability": "installed" if resolved else "missing",
             "executable": resolved, "version": version, "status": status}]


def describe_harness(config, name):
    from .harness_evidence import verification_status
    from .model_selection import selected_config
    row = next(row for row in available_harnesses(config) if row["name"] == name)
    print()
    print(styled(row["label"] + ": " + row["availability"]))
    if row.get("version"):
        detail("Detected version", row["version"])
    if row.get("executable"):
        detail("Executable", row["executable"])
    try:
        evidence = verification_status(selected_config(config), row)
    except ValueError:
        evidence = "not tested for the current model selection"
    detail("Verification", evidence)
    print()
    note("Configuration does not send a prompt. Run qode harness verify " + name + " after loading a model.")
    print()


def choose_harness(config, name=None, *, ask=input):
    """Configure a preference without starting a model or a conversation."""
    name = name or "codex"
    if name != "codex":
        raise ValueError("Only Codex is supported")
    describe_harness(config, name)
    note("Codex is open source.")
    detail("Source", CODEX_SOURCE)
    executable = config.executable
    try:
        executable_version(executable, codex=True)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        note(str(exc))
        private = codex_install_directory()
        detail("Optional private install", f"npm install --prefix {private} --no-audit --no-fund @openai/codex")
        if confirm("Install private Codex now?", ask=ask):
            node, npm = prerequisites(config.model_service_node)
            environment = {**os.environ, "PATH": str(Path(node).parent) + os.pathsep + os.environ.get("PATH", "")}
            subprocess.run([npm, "install", "--prefix", str(private), "--no-audit", "--no-fund", "@openai/codex"], check=True, env=environment)
            executable = str(private / "node_modules/.bin/codex")
        else:
            executable = ask_text("Existing upstream Codex path (blank keeps current preference)", ask=ask).strip()
            if not executable:
                note("Codex is unavailable. Rerun qode setup when ready to install or configure it.")
                return config
        executable_version(executable, codex=True)
    return replace(config, terminal_harness=name, executable=executable)


def launch(config, *, harness=None, **options):
    from .model_selection import selected_config
    config = selected_config(config)
    return launch_selected(config, harness=harness, **options)


def launch_selected(config, *, harness=None, **options):
    """Launch an already-resolved client selection without redirecting its model."""
    if harness not in (None, "codex"):
        raise ValueError("Only Codex is supported")
    executable_version(config.executable, codex=True)
    from .terminal import run_terminal
    return run_terminal(config, **options)
