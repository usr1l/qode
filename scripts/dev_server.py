#!/usr/bin/env python3
"""Supervise Qode development reloads, including recovery after invalid edits."""

from pathlib import Path
import os
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from local_harness.live_reload import LiveReload
from local_harness.state import FRONTEND_BUSY_EXIT_CODE


def main(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    watcher = LiveReload(ROOT, enabled="--no-reload" not in arguments)
    process = None
    try:
        while True:
            revision = watcher.backend_revision()
            process = subprocess.Popen(
                [sys.executable, str(ROOT / "cli.py"), "web", *arguments],
                env={**os.environ, "QODE_RELOAD_SUPERVISED": "1"}, start_new_session=True,
            )
            code = process.wait()
            if not watcher.enabled or code in (0, FRONTEND_BUSY_EXIT_CODE):
                return code
            if code == 75:
                continue
            print("Qode could not start. Waiting for a Python code change before retrying. Ctrl+C exits.", flush=True)
            while watcher.backend_revision() == revision:
                time.sleep(1)
    except KeyboardInterrupt:
        if process is not None and process.poll() is None:
            process.send_signal(signal.SIGINT)
            try:
                process.wait()
            except KeyboardInterrupt:
                process.terminate()
                process.wait(timeout=5)
        return 130


if __name__ == "__main__":
    from cli import main as launch
    raise SystemExit(launch(["web", *sys.argv[1:]]))
