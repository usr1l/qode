"""One owned SDK worker per built-in chat turn, with streamed events."""

import base64
from collections import deque
import json
import os
from pathlib import Path
import queue
import signal
import subprocess
import threading
import time

from .chat_store import MAX_IMAGE_BYTES
from .model_transport import AdapterSetupError, SERVICE_DIR, validate_sdk


class ChatTransport:
    def __init__(self, config, *, command=None):
        self.config = config
        self._command = command

    def _arguments(self):
        if self._command is not None:
            return list(self._command)
        return [validate_sdk(self.config), str(SERVICE_DIR / "chat.mjs")]

    def _payload(self, messages, model):
        history = []
        for message in messages:
            images = []
            for filename in message.get("images", []):
                path = Path(filename)
                with path.open("rb") as source:
                    data = source.read(MAX_IMAGE_BYTES + 1)
                if len(data) > MAX_IMAGE_BYTES:
                    raise ValueError("Saved image exceeds the 10 MiB attachment limit.")
                images.append({"name": path.name, "base64": base64.b64encode(data).decode("ascii")})
            history.append({"role": message["role"], "content": message["content"], "images": images})
        payload = json.dumps({"action": "chat", "endpoint": self.config.endpoint, "model": model,
                              "max_output_tokens": self.config.max_output_tokens,
                              "context_tokens": self.config.context_tokens, "temperature": self.config.temperature,
                              "messages": history}, ensure_ascii=False) + "\n"
        if len(payload.encode("utf-8")) > 64 * 1024 * 1024:
            raise ValueError("Conversation and images exceed the built-in chat transfer limit. Start a new chat.")
        return payload

    def run(self, messages, model, on_event, cancel_event=None):
        try:
            arguments = self._arguments()
            payload = self._payload(messages, model)
        except (OSError, ValueError, AdapterSetupError) as exc:
            return {"outcome": "failed", "submitted": False, "settled": False, "error": str(exc)}
        cancel_event = cancel_event or threading.Event()
        if cancel_event.is_set():
            return {"outcome": "interrupted", "submitted": False, "settled": False}
        environment = {key: value for key, value in os.environ.items() if key in {"PATH", "HOME", "LANG", "SystemRoot", "WINDIR"}}
        try:
            process = subprocess.Popen(arguments, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       text=True, encoding="utf-8", bufsize=1, env=environment, start_new_session=True)
        except OSError as exc:
            return {"outcome": "failed", "submitted": False, "settled": False, "error": str(exc)}
        messages_queue = queue.Queue(maxsize=64)
        stop = threading.Event()
        write_lock = threading.Lock()
        errors = deque(maxlen=4)

        def enqueue(value):
            while not stop.is_set():
                try:
                    messages_queue.put(value, timeout=0.1)
                    return
                except queue.Full:
                    pass

        def read():
            try:
                while line := process.stdout.readline(4 * 1024 * 1024 + 1):
                    if len(line) > 4 * 1024 * 1024:
                        raise ValueError("Oversized chat event")
                    event = json.loads(line)
                    if not isinstance(event, dict):
                        raise ValueError("Invalid chat event")
                    enqueue(event)
            except (OSError, ValueError) as exc:
                enqueue({"event": "worker_error", "error": str(exc)[:1000]})
            finally:
                enqueue({"event": "closed"})

        def read_errors():
            try:
                while line := process.stderr.readline(2048):
                    errors.append(line)
            except OSError:
                pass

        def write(value):
            try:
                with write_lock:
                    process.stdin.write(value)
                    process.stdin.flush()
            except (OSError, ValueError):
                enqueue({"event": "worker_error", "error": "Chat worker input closed"})

        workers = [threading.Thread(target=read, daemon=True), threading.Thread(target=read_errors, daemon=True),
                   threading.Thread(target=write, args=(payload,), daemon=True)]
        for worker in workers:
            worker.start()
        old_interrupt = None
        if threading.current_thread() is threading.main_thread():
            old_interrupt = signal.signal(signal.SIGINT, lambda *_: cancel_event.set())
        result = None
        started = time.monotonic()
        ready = False
        cancel_started = None
        try:
            while result is None:
                if cancel_event.is_set() and cancel_started is None:
                    cancel_started = time.monotonic()
                    cancel_writer = threading.Thread(target=write, args=('{"action":"cancel"}\n',), daemon=True)
                    workers.append(cancel_writer)
                    cancel_writer.start()
                    on_event({"event": "cancelling"})
                if cancel_started is not None and time.monotonic() - cancel_started >= self.config.model_cancel_grace:
                    result = {"outcome": "unknown", "submitted": True, "settled": False,
                              "error": "The model did not confirm interruption. Model changes remain blocked until recovery."}
                    break
                if not ready and time.monotonic() - started > 15:
                    result = {"outcome": "unknown", "submitted": True, "settled": False,
                              "error": "The chat worker did not initialize. Check qode doctor and recover model state."}
                    break
                try:
                    event = messages_queue.get(timeout=0.1)
                except queue.Empty:
                    continue
                if event.get("event") == "ready":
                    ready = True
                elif event.get("event") == "result":
                    result = event
                elif event.get("event") in {"closed", "worker_error"}:
                    result = {"outcome": "unknown", "submitted": True, "settled": False,
                              "error": event.get("error", "Chat worker ended without confirming the request outcome.")}
                else:
                    on_event(event)
        finally:
            stop.set()
            try:
                # A final SDK result is emitted after disposal. Still finish all
                # owned workers before the caller releases its model lease.
                if process.poll() is None:
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        process.terminate()
                        try:
                            process.wait(timeout=2)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait(timeout=2)
                for worker in workers:
                    worker.join(timeout=2)
                for stream in (process.stdin, process.stdout, process.stderr):
                    stream.close()
            finally:
                if old_interrupt is not None:
                    signal.signal(signal.SIGINT, old_interrupt)
        return result
