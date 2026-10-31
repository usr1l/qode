"""Bounded read-only Codex RPC for startup validation and native history."""

from collections import deque
import json
import queue
import subprocess
import threading
import time


class CodexQueryError(RuntimeError):
    pass


def query_native(executable, env, workspace, method, params, stop, *, arguments=None,
                 timeout=15, max_bytes=12 * 1024 * 1024):
    if method not in {None, "thread/list", "thread/read"}:
        raise ValueError("Unsupported read-only Codex operation")
    process = subprocess.Popen(
        [*(arguments or [executable, "--no-daemon", "--strict-config"]), "app-server", "--listen", "stdio://"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        env=env, cwd=workspace, start_new_session=True,
    )
    messages = queue.Queue(maxsize=16)
    errors = deque(maxlen=12)

    def read():
        try:
            while True:
                line = process.stdout.readline(max_bytes + 1)
                if not line:
                    messages.put(None, timeout=1)
                    break
                if len(line) > max_bytes:
                    raise CodexQueryError(f"Codex response exceeds the {max_bytes // (1024 * 1024)} MiB display limit.")
                value = json.loads(line)
                if not isinstance(value, dict):
                    raise ValueError()
                messages.put(value, timeout=1)
        except (OSError, ValueError, CodexQueryError) as exc:
            try:
                messages.put(exc, timeout=1)
            except queue.Full:
                pass
        except queue.Full:
            pass

    def read_errors():
        for line in iter(lambda: process.stderr.readline(4096), b""):
            errors.append(line.decode("utf-8", errors="replace"))

    readers = [threading.Thread(target=target, daemon=True) for target in (read, read_errors)]
    for reader in readers:
        reader.start()

    def send(value):
        process.stdin.write((json.dumps(value) + "\n").encode())
        process.stdin.flush()

    def request(identifier, operation, arguments):
        send({"id": identifier, "method": operation, "params": arguments})
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise CodexQueryError("Codex read-only request timed out. Try again.")
            try:
                value = messages.get(timeout=remaining)
            except queue.Empty as exc:
                raise CodexQueryError("Codex read-only request timed out. Try again.") from exc
            if isinstance(value, CodexQueryError):
                raise value
            if isinstance(value, Exception):
                raise CodexQueryError("Codex returned invalid protocol JSON.") from value
            if value is None:
                raise CodexQueryError("Codex closed during a read-only request. " + "".join(errors)[-1200:])
            if "method" in value and "id" in value:
                raise CodexQueryError("Codex requested an action during a read-only operation.")
            if value.get("id") != identifier:
                continue
            if "error" in value:
                error = value["error"]
                message = error.get("message", "Unknown error") if isinstance(error, dict) else error
                raise CodexQueryError("Codex rejected the request: " + str(message)[:500])
            if not isinstance(value.get("result"), dict):
                raise CodexQueryError("Codex returned an invalid RPC result.")
            return value["result"]

    try:
        initialized = request(1, "initialize", {"clientInfo": {"name": "local_llm_harness", "version": "0.1.0"},
                                                "capabilities": {"experimentalApi": True}})
        send({"method": "initialized"})
        return initialized if method is None else request(2, method, params)
    finally:
        try:
            stop(process, graceful=True)
        finally:
            for reader in readers:
                reader.join(timeout=2)
            for stream in (process.stdin, process.stdout, process.stderr):
                stream.close()
