"""Bounded, cancellable parser processes and private fingerprinted OCR cache."""

import hashlib
import json
import os
from pathlib import Path
import queue
import signal
import subprocess
import sys
import threading
import time
import uuid

from .workspaces import open_source


def fingerprint(path, cancel=None):
    result = parse_source(path, cancel if cancel is not None else threading.Event(), action="fingerprint")
    if result["failures"] or "sha256" not in result:
        raise ValueError("; ".join(result["failures"]) or "Source fingerprinting failed.")
    return {"identity": result["identity"], "sha256": result["sha256"]}


def source_identity(path):
    fd, identity = open_source(path)
    os.close(fd)
    return identity


def verify_source(path, source, cancel):
    if tuple(source["identity"]) != source_identity(path):
        raise ValueError("Source changed during extraction; result discarded.")
    if cancel.is_set():
        return False
    try:
        current = fingerprint(path, cancel)
    except ValueError:
        if cancel.is_set():
            return False
        raise
    if source != current:
        raise ValueError("Source changed during extraction; result discarded.")
    return True


def parse_source(path, cancel, *, cursor=None, action="extract", page=1, timeout=30):
    fd, identity = open_source(path)
    process, reader = None, None
    result = {"records": [], "failures": [], "continuation": cursor or {}, "partial": False, "identity": identity}
    events = queue.Queue(maxsize=128)
    finished = threading.Event()
    try:
        process = subprocess.Popen([sys.executable, "-m", "local_harness.file_parser"],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   pass_fds=(fd,), cwd=Path(__file__).resolve().parents[1], start_new_session=True)
        process.stdin.write((json.dumps({"fd": fd, "suffix": path.suffix.lower(), "cursor": cursor or {},
                                        "action": action, "page": page}) + "\n").encode())
        process.stdin.close()

        def read():
            try:
                while line := process.stdout.readline(12 * 1024 * 1024 + 1):
                    if len(line) > 12 * 1024 * 1024:
                        raise ValueError("Parser output exceeded its bound.")
                    value = json.loads(line)
                    while not finished.is_set():
                        try:
                            events.put(value, timeout=.05)
                            break
                        except queue.Full:
                            pass
            except (ValueError, OSError):
                pass
            finally:
                while not finished.is_set():
                    try:
                        events.put(None, timeout=.05)
                        break
                    except queue.Full:
                        pass

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        deadline, done = time.monotonic() + timeout, False
        while not done:
            if cancel.is_set() or time.monotonic() >= deadline:
                result["failures"].append("Parser cancelled." if cancel.is_set() else "Parser exceeded 30 seconds.")
                break
            try:
                event = events.get(timeout=.05)
            except queue.Empty:
                continue
            if event is None:
                if not done:
                    result["failures"].append("Parser exited before confirming completion.")
                break
            kind = event.pop("event")
            if kind == "record":
                result["continuation"] = event.pop("next_cursor", result["continuation"])
                result["records"].append(event)
            elif kind == "image":
                result["image"] = event["data"]
            elif kind == "error":
                result["failures"].append(event["error"])
                break
            elif kind == "done":
                result.update(event)
                done = True
        result["partial"] = bool(result["failures"] or result.get("continuation"))
        if identity != source_identity(path):
            raise ValueError("Source changed during extraction; results discarded.")
        return result
    finally:
        finished.set()
        if process:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=2)
            process.stdout.close()
        if reader:
            reader.join(timeout=1)
        os.close(fd)


class OCRCache:
    def __init__(self, directory, *, max_bytes=128 * 1024 * 1024, ttl=30 * 86400):
        self.directory = Path(directory)
        self.max_bytes, self.ttl = max_bytes, ttl
        self._lock = threading.RLock()

    def key(self, path, page, model, source=None):
        # Reopen before each reuse, even when one read operation shares a fingerprint.
        if source is None:
            source = fingerprint(path)
        elif tuple(source["identity"]) != source_identity(path):
            raise ValueError("Source changed before cache reuse.")
        value = {"path": str(path), "source": source, "page": page, "model": model,
                 "settings": {"version": 1, "max_tokens": 4096, "render_side": 2048}}
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()

    def _prune(self):
        if not self.directory.exists():
            return
        entries, total = [], 0
        for path in self.directory.glob("*.json"):
            info = path.stat()
            if time.time() - info.st_mtime > self.ttl:
                path.unlink(missing_ok=True)
            else:
                entries.append((info.st_mtime, path, info.st_size))
                total += info.st_size
        for _, path, size in sorted(entries):
            if total <= self.max_bytes:
                break
            path.unlink(missing_ok=True)
            total -= size

    def get(self, path, page, model, source=None):
        with self._lock:
            key = self.key(path, page, model, source)
            self._prune()
            entry = self.directory / (key + ".json")
            try:
                raw = entry.read_bytes()
                if len(raw) > 128 * 1024:
                    raise ValueError()
                value = json.loads(raw)
                if not isinstance(value.get("text"), str) or len(value["text"]) > 18000 or not isinstance(value.get("partial"), bool):
                    raise ValueError()
                return value
            except (OSError, ValueError, TypeError, AttributeError):
                return None

    def put(self, path, page, model, value, expected_key, source=None):
        with self._lock:
            if self.key(path, page, model, source) != expected_key:
                raise ValueError("Source changed during OCR; output was not cached.")
            self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
            os.chmod(self.directory, 0o700)
            entry = self.directory / (expected_key + ".json")
            temporary = self.directory / (uuid.uuid4().hex + ".new")
            try:
                with temporary.open("x", encoding="utf-8") as stream:
                    os.chmod(temporary, 0o600)
                    json.dump(value, stream, ensure_ascii=False)
                temporary.replace(entry)
            finally:
                temporary.unlink(missing_ok=True)
            self._prune()
