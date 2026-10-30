"""Development reload for the local Python server and browser assets."""

import hashlib
from pathlib import Path
import threading


class LiveReload:
    def __init__(self, root, enabled=True):
        self.root = Path(root)
        self.enabled = enabled
        self.restarting = False
        self._stop = threading.Event()
        self._lock = threading.RLock()
        self._cache = {}
        self._thread = None
        self._loaded_backend = self.backend_revision()

    def _digest(self, paths):
        digest = hashlib.sha256()
        with self._lock:
            for path in sorted(paths):
                try:
                    stat = path.stat()
                    stamp = (stat.st_mtime_ns, stat.st_size)
                    cached = self._cache.get(path)
                    if cached is None or cached[0] != stamp:
                        cached = (stamp, hashlib.sha256(path.read_bytes()).digest())
                        self._cache[path] = cached
                    digest.update(str(path.relative_to(self.root)).encode())
                    digest.update(cached[1])
                except FileNotFoundError:
                    continue
        return digest.hexdigest()

    def backend_revision(self):
        return self._digest([self.root / "server.py", self.root / "cli.py",
                             *(self.root / "local_harness").glob("*.py"),
                             self.root / "scripts/model_service/service.mjs",
                             self.root / "scripts/model_service/ocr.mjs",
                             self.root / "scripts/model_service/probe.mjs"])

    def version(self):
        assets = [path for path in (self.root / "ui").glob("*") if path.suffix in {".html", ".css", ".js"}]
        revision = hashlib.sha256((self._loaded_backend + self._digest(assets)).encode()).hexdigest()
        return {"revision": revision, "reload_enabled": self.enabled}

    def start(self, server):
        if not self.enabled:
            return

        def watch():
            while not self._stop.wait(1):
                if self.backend_revision() != self._loaded_backend and server.begin_reload():
                    self.restarting = True
                    server.shutdown()
                    return

        self._thread = threading.Thread(target=watch, name="qode-live-reload", daemon=True)
        self._thread.start()

    def close(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
