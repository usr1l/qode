"""Explicit operator downloads through the inference host's own LM Studio CLI."""

import os
import sys

from .terminal_process import run_foreground
from .executables import inference_host_cli


def download_command(config):
    executable = inference_host_cli(config)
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
