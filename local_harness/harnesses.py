"""Harness selection, optional integrations, and launch dispatch."""

from dataclasses import replace
import json
import os
from pathlib import Path
import shutil
import subprocess

from .executables import codex_install_directory, codex_version
from .installation import capture, prerequisites
from .prompts import confirm, select_option
from .terminal_text import terminal_text
from .terminal_ui import ask_text, detail, note, styled

CODEX_SOURCE = "https://github.com/openai/codex"
CLAUDE_LICENSE = "https://github.com/anthropics/claude-code/blob/main/LICENSE.md"
CLAUDE_SETUP = "https://code.claude.com/docs/en/overview"
LMSTUDIO_CLAUDE = "https://lmstudio.ai/blog/claudecode"
ANTHROPIC_BOUNDARY = "https://code.claude.com/docs/en/llm-gateway"
PI_SOURCE = "https://github.com/earendil-works/pi/tree/main/packages/coding-agent"
_CUSTOM_ACTION = "__custom__"


def executable_version(executable, *, codex=False, version_args=None):
    resolved = shutil.which(str(Path(executable).expanduser()))
    if not resolved:
        raise ValueError("Executable not found: " + executable)
    arguments = ["--version"] if version_args is None else version_args
    version = capture([resolved, *arguments]) if arguments else "version not reported"
    if codex:
        codex_version(resolved, version)
    return resolved, version


def claude_profile(executable="claude"):
    return {"executable": executable, "protocol": "anthropic", "args": ["--model", "{model}"],
            "env": {"ANTHROPIC_BASE_URL": "{endpoint}", "ANTHROPIC_AUTH_TOKEN": "lmstudio",
                    "ANTHROPIC_MODEL": "{model}", "ANTHROPIC_DEFAULT_HAIKU_MODEL": "{model}",
                    "ANTHROPIC_DEFAULT_SONNET_MODEL": "{model}", "ANTHROPIC_DEFAULT_OPUS_MODEL": "{model}",
                    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"},
            "resume_args": ["--resume", "{session_id}"]}


def available_harnesses(config):
    rows = [{"name": "qode", "label": "Qode", "availability": "built-in", "executable": None,
             "version": "@lmstudio/sdk 2.0.0", "status": "built-in; no external harness dependency"}]
    for name, executable, label in [("codex", config.executable, "open source"),
                                    ("claude", config.harnesses.get("claude", {}).get("executable", "claude"),
                                     "proprietary; local models experimental, unsupported by Anthropic")]:
        resolved = shutil.which(str(Path(executable).expanduser()))
        version = None
        try:
            resolved, version = executable_version(executable, codex=name == "codex",
                                                   version_args=config.harnesses.get(name, {}).get("version_args"))
            status = label + "; " + version
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            status = label + "; unavailable: " + str(exc)
        rows.append({"name": name, "label": "Codex CLI" if name == "codex" else "Claude Code",
                     "availability": "installed" if resolved else "missing", "executable": resolved,
                     "version": version, "status": status})
    for name, profile in config.harnesses.items():
        if name == "claude":
            continue
        resolved = shutil.which(str(Path(profile["executable"]).expanduser()))
        version = None
        if resolved:
            try:
                _, version = executable_version(resolved, version_args=profile.get("version_args"))
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
        rows.append({"name": name, "label": "Pi" if name == "pi" else name, "executable": resolved,
                     "version": version, "availability": "installed" if resolved else "missing",
                     "status": "configured; " + (resolved or "executable missing")})
    if "pi" not in config.harnesses:
        rows.append({"name": "pi", "label": "Pi", "availability": "needs configuration", "executable": None,
                     "version": None, "status": "curated installation; configure with qode harness select pi"})
    return rows


def describe_harness(config, name):
    from .harness_evidence import verification_status
    from .model_selection import selected_config
    row = next(row for row in available_harnesses(config) if row["name"] == name)
    print()
    print(styled(row["label"] + ": " + row["availability"]))
    if row.get("version"):
        detail("SDK pin" if name == "qode" else "Detected version", row["version"])
    if row.get("executable"):
        detail("Executable", row["executable"])
    try:
        evidence = verification_status(selected_config(config), row)
    except ValueError:
        evidence = "not tested for the current model selection"
    detail("Verification", evidence)
    print()
    note("Selecting a harness does not send a prompt. Run qode harness verify " + name + " after loading a model.")
    print()


def print_harnesses(config):
    from .harness_evidence import verification_status
    from .model_selection import selected_config
    try:
        selected = selected_config(config)
    except ValueError:
        selected = config
    rows = available_harnesses(config)
    for group, available in (("Available locally", True), ("Install or configure", False)):
        print(group)
        for row in rows:
            if (row["availability"] in {"built-in", "installed"}) != available:
                continue
            version = "; " + row["version"] if row["version"] else ""
            default = " (default)" if config.terminal_harness == row["name"] else ""
            print(terminal_text(f"  {row['name']}: {row['availability']}{version}{default}; " + verification_status(selected, row)))


def choose_harness(config, name=None, *, ask=input):
    """Configure a preference without starting a model or a conversation."""
    if name is None:
        rows = sorted(available_harnesses(config), key=lambda row: row["availability"] not in {"built-in", "installed"})
        options = [(row["name"], row["label"] + (" (built-in)" if row["name"] == "qode" else "")) for row in rows]
        options.append((_CUSTOM_ACTION, "Custom..."))
        groups = {row["name"]: "Available locally" if row["availability"] in {"built-in", "installed"}
                  else "Install or configure" for row in rows}
        groups[_CUSTOM_ACTION] = "Install or configure"
        name = select_option("Terminal harness", options, config.terminal_harness, ask=ask, groups=groups)
    if name == "qode":
        describe_harness(config, name)
        return replace(config, terminal_harness=name)
    if name == "codex":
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
                    note("Codex is unavailable. Run qode harness select codex when ready to install or configure it.")
                    return config
            executable_version(executable, codex=True)
        return replace(config, terminal_harness=name, executable=executable)
    if name == "claude":
        describe_harness(config, name)
        note("Claude Code is proprietary. Local-model compatibility is experimental.")
        detail("License", CLAUDE_LICENSE)
        detail("LM Studio connection guide", LMSTUDIO_CLAUDE)
        note("Anthropic does not support routing Claude Code to non-Claude models.")
        detail("Anthropic support boundary", ANTHROPIC_BOUNDARY)
        detail("Official installation instructions", CLAUDE_SETUP)
        profile = config.harnesses.get("claude", claude_profile())
        try:
            executable_version(profile["executable"], version_args=profile.get("version_args"))
        except (OSError, ValueError, subprocess.SubprocessError):
            path = ask_text("Install using the official instructions, then enter its executable (blank skips)", ask=ask).strip()
            if not path:
                return config
            executable_version(path, version_args=profile.get("version_args"))
            profile = {**profile, "executable": path}
        return replace(config, terminal_harness=name, harnesses={**config.harnesses, name: profile})
    if name == "pi" and name not in config.harnesses:
        detail("Pi installation and configuration", PI_SOURCE)
        detail("Linux Bash", "npm install -g --ignore-scripts @earendil-works/pi-coding-agent")
        note("Configure Pi's local provider using its documentation, then map its endpoint/model through this launcher.")
        name = _CUSTOM_ACTION
    if name == _CUSTOM_ACTION or name == "custom" and name not in config.harnesses:
        name = ask_text("Profile name (lowercase)", ask=ask).strip()
        executable = ask_text("Existing executable", ask=ask).strip()
        resolved, version = executable_version(executable)
        detail("Detected version", version)
        note("Placeholders: {endpoint}, {model}, {context_tokens}, {max_output_tokens}, {session_id}, {prompt}, {image}")
        profile = {"executable": resolved,
                   "args": json.loads(ask_text("Arguments as a JSON array", "[]", ask=ask).strip() or "[]"),
                   "env": json.loads(ask_text("Endpoint/model environment mappings as JSON", "{}", ask=ask).strip() or "{}"),
                   "protocol": select_option("Endpoint convention", [
                       ("openai", "OpenAI: endpoint includes /v1"),
                       ("anthropic", "Anthropic: endpoint uses the server origin"),
                   ], "openai", ask=ask)}
        resume = ask_text("Resume arguments as JSON (blank means unsupported)", ask=ask).strip()
        if resume:
            profile["resume_args"] = json.loads(resume)
        return replace(config, terminal_harness=name, harnesses={**config.harnesses, name: profile})
    if name not in config.harnesses:
        raise ValueError("Unknown harness. Run qode harness select for available choices")
    describe_harness(config, name)
    executable_version(config.harnesses[name]["executable"], version_args=config.harnesses[name].get("version_args"))
    return replace(config, terminal_harness=name)


def launch(config, *, harness=None, **options):
    from .model_selection import selected_config
    config = selected_config(config)
    return launch_selected(config, harness=harness, **options)


def launch_selected(config, *, harness=None, **options):
    """Launch an already-resolved client selection without redirecting its model."""
    name = harness or config.terminal_harness
    if name == "qode":
        from .basic_chat import run_chat
        return run_chat(config, **options)
    if name == "codex":
        executable_version(config.executable, codex=True)
        from .terminal import run_terminal
        return run_terminal(config, **options)
    if name == "claude" or name in config.harnesses:
        from .external_terminal import run_external
        profile = config.harnesses.get(name, claude_profile() if name == "claude" else None)
        return run_external(config, profile, **options)
    raise ValueError("Unknown harness: " + name)
