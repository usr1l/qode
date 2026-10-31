"""Guided, rerunnable setup with explicit connection and PATH choices."""

from dataclasses import replace
import os
from pathlib import Path
import shutil
import subprocess
import uuid

from .config import configuration_path, save_settings, saved_settings
from .harnesses import choose_harness
from .installation import discover_executable, endpoint_candidates, is_wsl, linux_node
from .models import ModelManager
from .state import atomic_write
from .terminal_text import terminal_text

ROOT = Path(__file__).resolve().parents[1]


def register_launcher(*, ask=input, home=None, shell=None):
    home = Path(home) if home else Path.home()
    destination = home / ".local/bin/qode"
    source = ROOT / "qode"
    print(f"Optional launcher: {destination} -> {source}")
    if ask("Create the user-local launcher? [y/N]: ").strip().lower() != "y":
        print("Use ./qode from this checkout. PATH and shell configuration were not changed.")
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() or destination.is_symlink():
        if destination.is_symlink() and destination.resolve() == source:
            pass
        else:
            raise ValueError(f"{destination} already exists. Inspect it before replacing the launcher")
    else:
        destination.symlink_to(source)
    if str(destination.parent) in os.environ.get("PATH", "").split(os.pathsep):
        print("The launcher directory is already on PATH.")
        return
    shell = Path(shell or os.environ.get("SHELL", "")).name
    if shell not in {"bash", "zsh"}:
        print('Add ~/.local/bin to PATH using your shell configuration. Bash/Zsh: export PATH="$HOME/.local/bin:$PATH"')
        return
    path = home / (".bashrc" if shell == "bash" else ".zshrc")
    if shell == "zsh" and os.environ.get("ZDOTDIR") and home == Path.home():
        path = Path(os.environ["ZDOTDIR"]) / ".zshrc"
    block = '\n# Qode launcher\nexport PATH="$HOME/.local/bin:$PATH"\n'
    print(f"Proposed addition to {path}:" + block)
    if ask("Add this PATH entry? [y/N]: ").strip().lower() != "y":
        print("PATH was not changed. Use ./qode or ~/.local/bin/qode.")
        return
    if path.is_symlink() or path.exists() and not path.is_file():
        raise ValueError("Shell configuration must be a regular file; add the displayed entry manually")
    previous = path.read_text() if path.exists() else ""
    if block.strip() not in previous:
        if path.exists():
            shutil.copy2(path, path.with_name(path.name + ".before-qode-" + uuid.uuid4().hex[:8]))
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(path, previous + block)
    print("Open a new shell to pick up PATH. ./qode remains usable now.")


def guided_setup(path=None, *, ask=input, register_path=True):
    config = saved_settings(path)
    print("Qode setup. Existing conversations and model files are preserved.")
    default_deployment = config.deployment if configuration_path(path).exists() else "wsl-windows" if is_wsl() else "linux"
    deployment = ask(f"Inference host, linux or wsl-windows [{default_deployment}]: ").strip() or default_deployment
    config = replace(config, deployment=deployment)
    node = ask(f"Linux Node 22+ executable [{shutil.which(config.model_service_node) or config.model_service_node}]: ").strip() or config.model_service_node
    config = replace(config, model_service_node=linux_node(node))
    for candidate in endpoint_candidates(config.endpoint):
        print("Connection candidate: " + candidate)
    endpoint = ask(f"LM Studio endpoint [{config.endpoint}]: ").strip() or config.endpoint
    candidate = replace(config, endpoint=endpoint)
    manager = ModelManager(candidate)
    try:
        catalog = manager._catalog()
    except (OSError, ValueError, RuntimeError) as exc:
        print("Connection could not be verified: " + str(exc))
        print("Start LM Studio's server on the inference host, verify its address, then rerun qode setup.")
        print("No connection settings were saved. Do not change CORS or firewall policy to bypass this check.")
        return 1
    finally:
        manager.adapter.close()
    config = candidate
    print("Verified LM Studio endpoint: " + endpoint)
    windows = deployment == "wsl-windows"
    lms = discover_executable("lms", windows=windows) or config.lms_executable
    lms = ask(f"LM Studio CLI executable on inference host [{lms}]: ").strip() or lms
    found = shutil.which(str(Path(lms).expanduser()))
    if found:
        from .installation import capture
        print("LM Studio CLI: " + capture([found, "--version"]))
        lms = found
    else:
        print("CLI not found. Server startup will need its executable; HTTP chat can use the verified server.")
    config = replace(config, lms_executable=lms)
    if not config.model_host_probe or config.model_host_probe.get("endpoint") != config.endpoint:
        probe_node = discover_executable("node", windows=windows) if windows else config.model_service_node
        if windows:
            probe_node = ask(f"Windows Node executable for host memory (blank skips) [{probe_node}]: ").strip() or probe_node
        if probe_node:
            config = replace(config, model_host_probe={"endpoint": config.endpoint, "node": probe_node,
                **({"nvidia_smi": discover_executable("nvidia-smi", windows=windows)} if discover_executable("nvidia-smi", windows=windows) else {})})
    models = [row for row in catalog if row.get("type") == "llm"]
    if models:
        for index, row in enumerate(models, 1):
            print(terminal_text(f"{index}. {row['key']}; maximum context {row.get('max_context_length', 'unknown')}"))
        default = config.default_model_key or "1"
        choice = ask(f"Downloaded model number or key [{default}]: ").strip() or default
        selected = next((row for i, row in enumerate(models, 1) if choice in {str(i), row["key"]}), None)
        if choice and selected is None:
            raise ValueError("Choose a displayed downloaded model")
        if selected:
            maximum = selected.get("max_context_length")
            if type(maximum) is not int or maximum < 1024:
                raise ValueError("Selected model does not advertise a supported context size")
            default_context = min(config.context_tokens, maximum)
            context = int(ask(f"Context tokens [{default_context}]: ").strip() or default_context)
            output_default = min(config.max_output_tokens, max(1, context // 8))
            output = int(ask(f"Output tokens [{output_default}]: ").strip() or output_default)
            if context > maximum:
                raise ValueError("Context exceeds the selected model's supported size")
            config = replace(config, default_model_key=selected["key"], context_tokens=context, max_output_tokens=output)
    else:
        print("No downloaded language model exists. Download one in LM Studio, then rerun qode setup and qode load.")
    config = choose_harness(config, ask=ask)
    backup = save_settings(config, path)
    print("Saved settings: " + str(configuration_path(path)))
    if backup:
        print("Previous settings backup: " + str(backup))
    if register_path:
        register_launcher(ask=ask)
    print("Setup does not load a model or open a conversation. Next: qode load, then qode.")
    return 0
