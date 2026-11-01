"""Guided, rerunnable setup with explicit connection and PATH choices."""

from dataclasses import replace
import os
from pathlib import Path
import shutil
import subprocess
import uuid

from .config import (MAX_CONTEXT_TOKENS, MIN_CONTEXT_TOKENS, MAX_OUTPUT_TOKENS, MIN_OUTPUT_TOKENS,
                     configuration_path, save_settings, saved_settings)
from .harnesses import choose_harness
from .installation import discover_executable, endpoint_candidates, is_wsl, linux_node
from .models import ModelManager
from .state import atomic_write
from .prompts import confirm, select_option
from .model_downloads import download_model
from .terminal_text import terminal_text
from .terminal_ui import ask_text, note, section, styled

ROOT = Path(__file__).resolve().parents[1]
_DOWNLOAD_MODEL = object()


def _choose_token_count(name, presets, default, minimum, limit, suggested, *, ask=input):
    sizes = {size for size in presets if minimum <= size <= limit}
    sizes.update((default, limit))
    options = []
    for size in sorted(sizes):
        label = f"{size // 1024}K ({size:,} tokens)" if size % 1024 == 0 else f"{size:,} tokens"
        if size == suggested:
            label += "; suggested starting point"
        options.append((size, label))
    options.append((None, "Custom... (enter a token count)"))
    count = select_option(f"{name} tokens", options, default, ask=ask)
    if count is not None:
        return count
    while True:
        reply = ask_text(f"Custom {name.lower()} tokens ({minimum}-{limit})", default, ask=ask).strip()
        try:
            count = int(reply or default)
        except ValueError:
            print("Enter a whole number of tokens.")
            continue
        if minimum <= count <= limit:
            return count
        print(f"{name} must be between {minimum:,} and {limit:,} tokens.")


def _choose_context(config, maximum, *, ask=input):
    if type(maximum) is not int or maximum < MIN_CONTEXT_TOKENS:
        raise ValueError("Selected model does not advertise a supported context size")
    limit = min(maximum, MAX_CONTEXT_TOKENS)
    default = min(config.context_tokens, limit)
    presets = [1024 * size for size in (4, 8, 16, 32, 64, 128, 256)]
    note("Larger contexts can require more memory. Memory fit is checked when loading.")
    return _choose_token_count("Context", presets, default, MIN_CONTEXT_TOKENS, limit, 32768, ask=ask)


def _choose_output(config, context, *, ask=input):
    if type(context) is not int or not MIN_CONTEXT_TOKENS <= context <= MAX_CONTEXT_TOKENS:
        raise ValueError("Choose a supported context size before output tokens")
    limit = min(MAX_OUTPUT_TOKENS, context - 1)
    default = config.max_output_tokens if config.max_output_tokens <= limit else max(MIN_OUTPUT_TOKENS, context // 8)
    presets = [256, 512, 1024, 2048, 4096, 8192, 16384]
    note("Output tokens set the maximum reply length; replies can finish earlier.")
    return _choose_token_count("Output", presets, default, MIN_OUTPUT_TOKENS, limit, 4096, ask=ask)


def _choose_model(config, manager, catalog, *, ask=input):
    host = "Windows" if config.deployment == "wsl-windows" else "Linux"
    while True:
        models = [row for row in catalog if row.get("type") == "llm"]
        options = [(row["key"], f"{row['key']}; maximum context {row.get('max_context_length', 'unknown')}") for row in models]
        default = config.default_model_key or (models[0]["key"] if models else None)
        if not models:
            print(f"No downloaded language models were found in {host} LM Studio.")
            options.append((None, "Continue setup without downloading a model"))
        options.append((_DOWNLOAD_MODEL, f"Download a model... (open {host} lms get)"))
        choice = select_option(f"Models downloaded in {host} LM Studio", options, default, ask=ask)
        if choice is not _DOWNLOAD_MODEL:
            return next((row for row in models if row["key"] == choice), None)
        try:
            result = download_model(config)
        except (OSError, ValueError) as exc:
            print(terminal_text("Cannot open the downloader: " + str(exc)))
            continue
        if result == 0:
            print("Returned from lms get. Refreshing the inference host's model list.")
        elif result in (130, -2):
            print("Downloader interrupted. LM Studio manages any partial download. Refreshing the model list.")
        else:
            print(f"Downloader exited with status {result}. Refreshing the model list; you can retry or choose an existing model.")
        try:
            catalog = manager._catalog()
        except (OSError, ValueError, RuntimeError) as exc:
            raise ValueError("Cannot refresh models after lms get. Check the inference host's server, then rerun qode setup. "
                             "Settings have not been saved. " + str(exc)) from exc


def register_launcher(*, ask=input, home=None, shell=None):
    home = Path(home) if home else Path.home()
    destination = home / ".local/bin/qode"
    source = ROOT / "qode"
    section("Launcher")
    note(f"Optional launcher: {destination} -> {source}")
    if not confirm("Create the user-local launcher?", ask=ask):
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
    if not confirm("Add this PATH entry?", ask=ask):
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
    section("Qode setup")
    note("Existing conversations and model files are preserved.")
    section("Connection")
    default_deployment = config.deployment if configuration_path(path).exists() else "wsl-windows" if is_wsl() else "linux"
    deployment = select_option("Inference host", [
        ("linux", "Linux: LM Studio runs on Linux"),
        ("wsl-windows", "WSL with Windows: LM Studio runs on Windows"),
    ], default_deployment, ask=ask)
    config = replace(config, deployment=deployment)
    node = ask_text("Linux Node 22+ executable", shutil.which(config.model_service_node) or config.model_service_node,
                    ask=ask).strip() or config.model_service_node
    config = replace(config, model_service_node=linux_node(node))
    for candidate in endpoint_candidates(config.endpoint):
        note("Connection candidate: " + candidate)
    endpoint = ask_text("LM Studio endpoint", config.endpoint, ask=ask).strip() or config.endpoint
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
    print()
    print(styled("Verified LM Studio endpoint: " + endpoint))
    windows = deployment == "wsl-windows"
    lms = discover_executable("lms", windows=windows) or config.lms_executable
    lms = ask_text("LM Studio CLI executable on inference host", lms, ask=ask).strip() or lms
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
            probe_node = ask_text("Windows Node executable for host memory (blank skips)", probe_node, ask=ask).strip() or probe_node
        if probe_node:
            config = replace(config, model_host_probe={"endpoint": config.endpoint, "node": probe_node,
                **({"nvidia_smi": discover_executable("nvidia-smi", windows=windows)} if discover_executable("nvidia-smi", windows=windows) else {})})
    section("Model and generation")
    selected = _choose_model(config, manager, catalog, ask=ask)
    if selected:
        context = _choose_context(config, selected.get("max_context_length"), ask=ask)
        output = _choose_output(config, context, ask=ask)
        config = replace(config, default_model_key=selected["key"], context_tokens=context, max_output_tokens=output)
    else:
        print("Download a model in LM Studio on the inference host when ready, then rerun qode setup and qode load.")
    config = choose_harness(config, ask=ask)
    backup = save_settings(config, path)
    section("Settings saved")
    print("Saved settings: " + str(configuration_path(path)))
    if backup:
        print("Previous settings backup: " + str(backup))
    if register_path:
        register_launcher(ask=ask)
    section("Setup complete")
    note("Setup does not load a model or open a conversation.")
    print("  " + styled("Next: qode load, then qode."))
    return 0
