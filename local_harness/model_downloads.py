"""Explicit operator downloads through the inference host's own LM Studio CLI."""

import os
from pathlib import Path
import shutil
import sys

from .terminal_process import run_foreground


def download_command(config):
    executable = shutil.which(str(Path(config.lms_executable).expanduser()))
    if not executable:
        raise ValueError("LM Studio CLI was not found. Configure its path or download through LM Studio on the inference host.")
    windows_executable = executable.lower().endswith(".exe")
    if config.deployment == "wsl-windows" and not windows_executable:
        raise ValueError("Choose the Windows lms.exe path to download into Windows LM Studio.")
    if config.deployment == "linux" and windows_executable:
        raise ValueError("Choose the Linux LM Studio CLI to download on the Linux inference host.")
    # LM Studio owns search, variant selection, confirmation, and its model store.
    # No automatic approval, model loading, or shell-string evaluation.
    return [executable, "get"]


def download_model(config):
    arguments = download_command(config)
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError("Open the downloader in an interactive terminal, or run lms get on the inference host and refresh setup.")
    host = "Windows" if config.deployment == "wsl-windows" else "Linux"
    print(f"Opening lms get for {host} LM Studio. Choose the model and download options there.", flush=True)
    print("Downloads use that CLI's model directory. Setup will refresh the server's model list when it exits.", flush=True)
    return run_foreground(arguments, dict(os.environ))
