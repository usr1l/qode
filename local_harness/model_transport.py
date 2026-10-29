"""Bounded process boundaries for the LM Studio SDK and inference-host probe."""

from collections import deque
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
import uuid

SERVICE_DIR = Path(__file__).resolve().parents[1] / "scripts/model_service"


class AdapterError(RuntimeError):
    pass


class AdapterSetupError(AdapterError):
    pass


class ModelAdapter:
    def __init__(self, config):
        self.config = config
        self._lock = threading.RLock()
        self._pending = {}
        self._process = None
        self._errors = deque(maxlen=8)
        self._readers = []
        self._processes = []

    def _start(self):
        if self._process and self._process.poll() is None:
            return
        if not (SERVICE_DIR / "node_modules/@lmstudio/sdk/package.json").is_file():
            raise AdapterSetupError("Model service dependency is missing. Run npm ci in scripts/model_service using Linux Node 22 or newer.")
        package = json.loads((SERVICE_DIR / "node_modules/@lmstudio/sdk/package.json").read_text())
        if package.get("version") != "2.0.0":
            raise AdapterSetupError("The model service requires @lmstudio/sdk 2.0.0; run npm ci in scripts/model_service.")
        try:
            version = subprocess.run([self.config.model_service_node, "--version"], capture_output=True, text=True,
                                     timeout=5, check=True).stdout.strip()
            if int(version.lstrip("v").split(".")[0]) < 22:
                raise ValueError("Node version")
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            raise AdapterSetupError("Configure model_service_node to a Linux Node 22 or newer executable.") from exc
        env = {key: value for key, value in os.environ.items()
               if key in {"PATH", "HOME", "LANG", "SystemRoot", "WINDIR"}}
        self._process = subprocess.Popen([self.config.model_service_node, str(SERVICE_DIR / "service.mjs"), self.config.endpoint],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                         env=env, text=True, encoding="utf-8", bufsize=1)
        process = self._process
        self._processes.append(process)
        readers = [threading.Thread(target=self._read, args=(process,), daemon=True),
                   threading.Thread(target=self._drain_errors, args=(process,), daemon=True)]
        self._readers.extend(readers)
        for reader in readers:
            reader.start()

    def _drain_errors(self, process):
        for line in process.stderr:
            self._errors.append(line[:1200])

    def _read(self, process):
        try:
            while True:
                line = process.stdout.readline(2 * 1024 * 1024 + 1)
                if not line:
                    break
                if len(line) > 2 * 1024 * 1024:
                    raise AdapterError("Oversized model service response")
                value = json.loads(line)
                if not isinstance(value, dict):
                    raise AdapterError("Invalid model service response")
                with self._lock:
                    pending = self._pending.get(value.get("id"))
                if pending:
                    result, progress, owner = pending
                    if owner is not process:
                        continue
                    if value.get("event") == "progress":
                        if progress:
                            progress(value.get("progress"))
                    else:
                        result.put(value)
        except (OSError, ValueError, AdapterError):
            pass
        finally:
            with self._lock:
                for result, _, owner in self._pending.values():
                    if owner is process:
                        result.put({"error": "Model service connection ended; operation outcome unknown"})
            if process.poll() is None:
                process.terminate()  # Broken owned adapter; its load outcome stays unknown.

    def begin(self, action, *, request_id=None, progress=None, **arguments):
        identifier = request_id or str(uuid.uuid4())
        result = queue.Queue()
        with self._lock:
            self._start()
            self._pending[identifier] = (result, progress, self._process)
            try:
                self._process.stdin.write(json.dumps({"id": identifier, "action": action, **arguments}) + "\n")
                self._process.stdin.flush()
            except OSError as exc:
                self._pending.pop(identifier, None)
                raise AdapterError("Cannot reach model service") from exc
        return identifier, result

    def finish(self, identifier, result, timeout):
        try:
            value = result.get(timeout=timeout)
            if "error" in value:
                raise AdapterError(value["error"])
            return value["result"]
        except queue.Empty as exc:
            raise AdapterError("Model service did not confirm the operation; outcome unknown") from exc
        finally:
            with self._lock:
                self._pending.pop(identifier, None)

    def call(self, action, *, timeout=10, **arguments):
        identifier, result = self.begin(action, **arguments)
        return self.finish(identifier, result, timeout)

    def close(self):
        with self._lock:
            processes = list(self._processes)
        for process in processes:
            if process.poll() is None:
                process.stdin.close()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.terminate()  # Owned adapter only, never the inference service.
                    process.wait(timeout=2)
        for reader in self._readers:
            reader.join(timeout=2)
        for process in processes:
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream and not stream.closed:
                    stream.close()


def host_memory(config):
    probe = config.model_host_probe
    if not probe or probe.get("endpoint", "").rstrip("/") != config.endpoint:
        return {"error": "Inference-host memory probe is not configured for this endpoint"}
    try:
        source = (SERVICE_DIR / "probe.mjs").read_text()
        env = {key: value for key, value in os.environ.items()
               if key in {"PATH", "HOME", "USERPROFILE", "SystemRoot", "WINDIR", "TEMP", "TMP"}}
        result = subprocess.run([probe["node"], "--input-type=module", "-e", source, probe.get("nvidia_smi", "")],
                                capture_output=True, text=True, timeout=5, check=True, env=env)
        if len(result.stdout) > 65536:
            raise ValueError("Oversized probe response")
        value = json.loads(result.stdout)
        if value.get("platform") != "win32" or not isinstance(value.get("available_ram"), int):
            raise ValueError("Probe must measure the Windows inference host")
        return value
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"error": "Inference-host memory telemetry unavailable"}
