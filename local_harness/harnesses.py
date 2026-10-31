"""Harness selection, optional integrations, and launch dispatch."""

from dataclasses import replace
import json
import os
from pathlib import Path
import shutil
import subprocess

from .config import save_settings
from .installation import capture, prerequisites
from .prompts import confirm, select_option

CODEX_SOURCE = "https://github.com/openai/codex"
CLAUDE_LICENSE = "https://github.com/anthropics/claude-code/blob/main/LICENSE.md"
CLAUDE_SETUP = "https://code.claude.com/docs/en/overview"
LMSTUDIO_CLAUDE = "https://lmstudio.ai/blog/claudecode"
ANTHROPIC_BOUNDARY = "https://code.claude.com/docs/en/llm-gateway"
PI_SOURCE = "https://github.com/earendil-works/pi/tree/main/packages/coding-agent"


def executable_version(executable, *, pinned=False):
    resolved = shutil.which(str(Path(executable).expanduser()))
    if not resolved:
        raise ValueError("Executable not found: " + executable)
    if pinned and "-qode." in resolved:
        raise ValueError("Choose upstream Codex 0.163.0. The old branded cache is retained separately")
    version = capture([resolved, "--version"])
    if pinned and version != "codex-cli 0.163.0":
        raise ValueError("Codex 0.163.0 is required; found " + version[:100])
    return resolved, version


def claude_profile(executable="claude"):
    return {"executable": executable, "protocol": "anthropic", "args": ["--model", "{model}"],
            "env": {"ANTHROPIC_BASE_URL": "{endpoint}", "ANTHROPIC_AUTH_TOKEN": "lmstudio",
                    "ANTHROPIC_MODEL": "{model}", "ANTHROPIC_DEFAULT_HAIKU_MODEL": "{model}",
                    "ANTHROPIC_DEFAULT_SONNET_MODEL": "{model}", "ANTHROPIC_DEFAULT_OPUS_MODEL": "{model}",
                    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"},
            "resume_args": ["--resume", "{session_id}"]}


def available_harnesses(config):
    rows = [{"name": "qode", "status": "built-in; no external harness dependency"}]
    for name, executable, label in [("codex", config.executable, "open source; pinned 0.163.0"),
                                    ("claude", config.harnesses.get("claude", {}).get("executable", "claude"),
                                     "proprietary; local models experimental, unsupported by Anthropic")]:
        try:
            _, version = executable_version(executable, pinned=name == "codex")
            status = label + "; " + version
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            status = label + "; unavailable: " + str(exc)
        rows.append({"name": name, "status": status})
    for name, profile in config.harnesses.items():
        if name == "claude":
            continue
        rows.append({"name": name, "status": "configured; " + (shutil.which(str(Path(profile["executable"]).expanduser())) or "executable missing")})
    if "pi" not in config.harnesses:
        rows.append({"name": "pi", "status": "curated installation; configure with qode harness select pi"})
    return rows


def choose_harness(config, name=None, *, ask=input):
    """Configure a preference without starting a model or a conversation."""
    if name is None:
        options = [(row["name"], f"{row['name']}: {row['status']}") for row in available_harnesses(config)]
        options.append(("custom", "Custom: configure an existing executable"))
        name = select_option("Terminal harness", options, config.terminal_harness, ask=ask)
    if name == "qode":
        return replace(config, terminal_harness=name)
    if name == "codex":
        print("Codex is open source. Sources: " + CODEX_SOURCE)
        executable = config.executable
        try:
            executable_version(executable, pinned=True)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            print(str(exc))
            private = Path.home() / ".local/share/qode/codex/0.163.0"
            print(f"Optional private install: npm install --prefix {private} --no-audit --no-fund @openai/codex@0.163.0")
            if confirm("Install private pinned Codex now?", ask=ask):
                node, npm = prerequisites(config.model_service_node)
                environment = {**os.environ, "PATH": str(Path(node).parent) + os.pathsep + os.environ.get("PATH", "")}
                subprocess.run([npm, "install", "--prefix", str(private), "--no-audit", "--no-fund", "@openai/codex@0.163.0"], check=True, env=environment)
                executable = str(private / "node_modules/.bin/codex")
            else:
                executable = ask("Existing upstream Codex 0.163.0 path (blank keeps current preference): ").strip()
                if not executable:
                    return config
            executable_version(executable, pinned=True)
        return replace(config, terminal_harness=name, executable=executable)
    if name == "claude":
        print("Claude Code is proprietary. Local-model compatibility is experimental.")
        print("License: " + CLAUDE_LICENSE)
        print("LM Studio connection guide: " + LMSTUDIO_CLAUDE)
        print("Anthropic does not support routing Claude Code to non-Claude models: " + ANTHROPIC_BOUNDARY)
        print("Official installation instructions: " + CLAUDE_SETUP)
        profile = config.harnesses.get("claude", claude_profile())
        try:
            executable_version(profile["executable"])
        except (OSError, ValueError, subprocess.SubprocessError):
            path = ask("Install using the official instructions, then enter its executable (blank skips): ").strip()
            if not path:
                return config
            executable_version(path)
            profile = claude_profile(path)
        return replace(config, terminal_harness=name, harnesses={**config.harnesses, name: profile})
    if name == "pi" and name not in config.harnesses:
        print("Pi installation and configuration: " + PI_SOURCE)
        print("Linux Bash: npm install -g --ignore-scripts @earendil-works/pi-coding-agent")
        print("Configure Pi's local provider using its documentation, then map its endpoint/model through this launcher.")
        name = "custom"
    if name == "custom":
        name = ask("Profile name (lowercase): ").strip()
        executable = ask("Existing executable: ").strip()
        resolved, version = executable_version(executable)
        print("Found " + version)
        print("Placeholders: {endpoint}, {model}, {context_tokens}, {max_output_tokens}, {session_id}, {prompt}, {image}")
        profile = {"executable": resolved,
                   "args": json.loads(ask('Arguments as a JSON array [[]]: ').strip() or "[]"),
                   "env": json.loads(ask('Endpoint/model environment mappings as JSON [{}]: ').strip() or "{}"),
                   "protocol": select_option("Endpoint convention", [
                       ("openai", "OpenAI: endpoint includes /v1"),
                       ("anthropic", "Anthropic: endpoint uses the server origin"),
                   ], "openai", ask=ask)}
        resume = ask("Resume arguments as JSON (blank means unsupported): ").strip()
        if resume:
            profile["resume_args"] = json.loads(resume)
        return replace(config, terminal_harness=name, harnesses={**config.harnesses, name: profile})
    if name not in config.harnesses:
        raise ValueError("Unknown harness. Run qode harness select for available choices")
    executable_version(config.harnesses[name]["executable"])
    return replace(config, terminal_harness=name)


def launch(config, *, harness=None, **options):
    from .model_selection import selected_config
    config = selected_config(config)
    name = harness or config.terminal_harness
    if name == "qode":
        from .basic_chat import run_chat
        return run_chat(config, **options)
    if name == "codex":
        executable_version(config.executable, pinned=True)
        from .terminal import run_terminal
        return run_terminal(config, **options)
    if name == "claude" or name in config.harnesses:
        from .external_terminal import run_external
        profile = config.harnesses.get(name, claude_profile() if name == "claude" else None)
        return run_external(config, profile, **options)
    raise ValueError("Unknown harness: " + name)
