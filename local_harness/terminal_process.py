"""Foreground process ownership shared by terminal harness launchers."""

import os
import signal
import subprocess
import sys


# Set job control in a fresh interpreter, never preexec_fn in a threaded parent.
FOREGROUND_EXEC = """
import os, signal, sys
os.setpgid(0, 0)
signal.signal(signal.SIGTTOU, signal.SIG_IGN)
os.tcsetpgrp(0, os.getpgrp())
signal.signal(signal.SIGTTOU, signal.SIG_DFL)
os.execvpe(sys.argv[1], sys.argv[1:], os.environ)
"""


def signal_terminal(process, sig):
    try:
        os.killpg(process.pid, sig)
    except ProcessLookupError:
        if process.poll() is None:
            process.send_signal(sig)


def restore_foreground(group):
    previous = signal.signal(signal.SIGTTOU, signal.SIG_IGN)
    try:
        os.tcsetpgrp(sys.stdin.fileno(), group)
    finally:
        signal.signal(signal.SIGTTOU, previous)


def run_foreground(arguments, environment, cwd=None):
    if os.name != "posix" or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError("Run this harness in an interactive Linux terminal.")
    process, foreground = None, None
    previous_interrupt = signal.signal(signal.SIGINT, lambda *_: None)

    def terminate(*_):
        raise SystemExit(143)

    previous_terminate = signal.signal(signal.SIGTERM, terminate)
    try:
        foreground = os.tcgetpgrp(sys.stdin.fileno())
        process = subprocess.Popen([sys.executable, "-c", FOREGROUND_EXEC, *arguments],
                                   env=environment, cwd=cwd)
        return process.wait()
    finally:
        try:
            if process is not None:
                if process.poll() is None:
                    signal_terminal(process, signal.SIGTERM)
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        pass
                signal_terminal(process, signal.SIGKILL)
                process.wait(timeout=5)
        finally:
            try:
                if foreground is not None:
                    restore_foreground(foreground)
            finally:
                signal.signal(signal.SIGINT, previous_interrupt)
                signal.signal(signal.SIGTERM, previous_terminate)
