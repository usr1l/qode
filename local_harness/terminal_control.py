"""Own a private Codex terminal control connection without an inference lease."""

from collections import deque
import json
from pathlib import Path
import queue
import subprocess
import tempfile
import threading

from .executables import linux_node
from .model_transport import SERVICE_DIR
from .http_relay import MAX_REQUEST_BYTES
from .runtime import ConfigurationError, Runtime

STARTUP_TIMEOUT_SECONDS = 15


class TerminalControl:
    def __init__(self, config, arguments, environment, workspace):
        self.config, self.arguments = config, list(arguments)
        self.environment, self.workspace = environment, workspace
        self.process = self.directory = None
        self.readers = []

    def __enter__(self):
        try:
            node = linux_node(self.config.model_service_node)
            self.directory = tempfile.TemporaryDirectory(prefix="qode-codex-")
            socket = str(Path(self.directory.name) / "control.sock")
            self.process = subprocess.Popen([node, str(SERVICE_DIR / "codex_terminal.mjs")],
                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                            env=self.environment, cwd=self.workspace, start_new_session=True)
            process = self.process
            messages, errors = queue.Queue(maxsize=8), deque(maxlen=8)

            def read():
                try:
                    while line := process.stdout.readline(4097):
                        if len(line) > 4096:
                            raise ValueError("Oversized terminal control diagnostic")
                        messages.put(json.loads(line), timeout=1)
                except (OSError, ValueError, queue.Full):
                    pass
                finally:
                    try:
                        messages.put(None, timeout=1)
                    except queue.Full:
                        pass

            def read_errors():
                for line in iter(lambda: process.stderr.readline(2048), b""):
                    errors.append(line.decode(errors="replace"))

            self.readers = [threading.Thread(target=target, daemon=True) for target in (read, read_errors)]
            for reader in self.readers:
                reader.start()
            payload = {"arguments": self.arguments, "environment": self.environment,
                       "cwd": str(self.workspace), "socket": socket, "messageLimit": MAX_REQUEST_BYTES}
            self.process.stdin.write((json.dumps(payload) + "\n").encode())
            self.process.stdin.flush()
            ready = messages.get(timeout=STARTUP_TIMEOUT_SECONDS)
            if not isinstance(ready, dict) or ready.get("event") != "ready":
                detail = ready.get("error") if isinstance(ready, dict) else "".join(errors)[-1200:]
                raise ConfigurationError("Cannot start Codex terminal control: " + str(detail or "worker closed"))
            return "unix://" + socket
        except (OSError, ValueError, queue.Empty) as exc:
            self.close()
            raise ConfigurationError("Cannot start Codex terminal control. Run ./setup.sh. " + str(exc)) from exc
        except BaseException:
            self.close()
            raise

    def close(self):
        process, self.process = self.process, None
        try:
            if process is not None:
                Runtime._stop(process, graceful=True)
        finally:
            for reader in self.readers:
                if reader.ident is not None:
                    reader.join(timeout=2)
            if process is not None:
                for stream in (process.stdin, process.stdout, process.stderr):
                    stream.close()
            if self.directory is not None:
                self.directory.cleanup()
                self.directory = None

    def __exit__(self, *_):
        self.close()
