#!/usr/bin/env python3
"""Qode: a local browser client for Codex and a configured local model."""
import base64
from contextlib import ExitStack
import hashlib
import json
import mimetypes
import os
import threading
import time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from local_harness import Runtime, RuntimeConfig
from local_harness.network import NetworkPolicy
from local_harness.live_reload import LiveReload
from local_harness.models import ModelManager
from local_harness.model_operations import ModelOperations
from local_harness.runtime import BusyError, CancelledError, HarnessError
from local_harness.coordination import model_access

HOST, PORT = "127.0.0.1", 8765
SCREENSHOTS = Path("/mnt/c/Users/zheng/OneDrive/Pictures/Screenshots 1")
MAX_BODY = 12 * 1024 * 1024
FILES = {}
EXTENSIONS = {".png", ".jpg", ".jpeg"}

UI_DIR = Path(__file__).resolve().parent / "ui"



def screenshot_files():
    if not SCREENSHOTS.is_dir():
        raise ValueError("Screenshot folder was not found. Use Attach image to choose a local file instead.")
    root = SCREENSHOTS.resolve()
    candidates = []
    with os.scandir(SCREENSHOTS) as entries:
        for entry in entries:
            try:
                if Path(entry.name).suffix.lower() not in EXTENSIONS or not entry.is_file(follow_symlinks=False):
                    continue
                candidates.append((entry.stat(follow_symlinks=False).st_mtime, Path(entry.path)))
            except OSError:
                continue
    candidates.sort(key=lambda item: item[0], reverse=True)
    result = []
    for _, p in candidates[:20]:
        try:
            resolved = p.resolve(strict=True)
            if resolved.parent != root:
                continue
            key = hashlib.sha256(str(resolved).encode()).hexdigest()
            FILES[key] = resolved
            result.append({"id": key, "name": p.name})
        except OSError:
            continue
    return result


def validate_chat(body):
    if not isinstance(body, dict):
        raise ValueError("Expected a JSON object.")
    if set(body) - {"prompt", "instructions", "session_id", "images"}:
        raise ValueError("Unknown chat setting.")
    prompt, instructions = body.get("prompt"), body.get("instructions", "")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 120000:
        raise ValueError("Send a nonempty prompt of at most 120,000 characters.")
    if not isinstance(instructions, str) or len(instructions) > 12000:
        raise ValueError("Instructions must contain at most 12,000 characters.")
    images = body.get("images", [])
    if not isinstance(images, list) or len(images) > 1:
        raise ValueError("Attach at most one image per message.")
    for image in images:
        if not isinstance(image, str) or not image.startswith("data:image/jpeg;base64,"):
            raise ValueError("Only locally attached JPEG images are accepted.")
        base64.b64decode(image.split(",", 1)[1], validate=True)
    session = body.get("session_id")
    if session is not None and (not isinstance(session, str) or len(session) > 128):
        raise ValueError("Invalid conversation ID.")
    return prompt, instructions, session, images


class HarnessServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, runtime, network=None, live_reload=None, models=None):
        self.runtime = runtime
        self.models = models
        self._model_operations = ModelOperations(models, runtime) if models is not None else None
        self.network = network or NetworkPolicy("offline")
        self._request_lock = threading.RLock()
        self._active_request = None
        self._reloading = False
        self.live_reload = live_reload or LiveReload(Path(__file__).resolve().parent, enabled=False)
        self._network_status = self.network.status()
        super().__init__(address, Handler)

    def begin_reload(self):
        with self._request_lock:
            if self._active_request is not None or self.runtime.status().get("busy") or self.model_busy():
                return False
            self._reloading = True
            return True

    def status(self):
        with self._request_lock:
            state = dict(self.runtime.status())
            request = self._active_request
            state["turn_busy"] = bool(state.get("busy") or request)
            if self.models is not None:
                state["model_operation"] = self.model_operations().snapshot()
                state["busy"] = bool(state.get("busy") or self.model_busy())
            if request is not None:
                state["cancel_requested"] = request["cancel"].is_set()
                if not state.get("active_progress"):
                    state["active_progress"] = {
                        "phase": request["phase"],
                        "elapsed_seconds": round(time.monotonic() - request["started"], 1),
                    }
                state["busy"] = True
            network = dict(self._network_status)
        # Slow provider probes never hold the mutation/cancellation lock.
        if self.models is not None:
            if state.get("busy"):
                cached = self.models._state_cache
                state["model_state"] = dict(cached[2]) if cached and cached[0] == state["model"] else {
                    "configured": state["model"], "ready": False, "loaded": False,
                    "connected": None, "message": "Model state is being checked."}
            else:
                state["model_state"] = self.models.state(state["model"])
        state["network"] = network if state.get("busy") else self.network.status(refresh=True)
        return state

    def model_operations(self):
        if self.models is None:
            raise HarnessError("Model switching is unavailable for this backend.")
        if self._model_operations is None:
            self._model_operations = ModelOperations(self.models, self.runtime)
        return self._model_operations

    def model_busy(self):
        return self._model_operations is not None and self._model_operations.busy

    def set_network_mode(self, mode):
        with self._request_lock:
            if self._active_request is not None or self.runtime.status().get("busy") or self.model_busy():
                raise BusyError("Finish or stop the active request before changing network mode.")
            self.network.set_mode(mode)
            self._network_status = self.network.status(refresh=True)
            return dict(self._network_status)

    def cancel(self):
        with self._request_lock:
            request = self._active_request
            if request is not None and request["phase"] in {"loading_model", "updating_effort"}:
                return False  # These settings operations do not run an interruptible native turn.
            if request is not None:
                request["cancel"].set()
            # Keep the reservation while stopping, so this cannot cancel a later turn.
            cancelled = self.runtime.cancel()
            return request is not None or cancelled

    def set_permission_mode(self, mode):
        with self._request_lock:
            if self._active_request is not None or self.runtime.status().get("busy") or self.model_busy():
                raise BusyError("Finish or stop the active request before changing permissions.")
            self.runtime.set_permission_mode(mode)
            return {"permission_mode": self.runtime.status()["permission_mode"]}

    def model_inventory(self):
        if self.models is None:
            raise HarnessError("Model switching is unavailable for this backend.")
        return self.models.inventory(self.runtime.status()["model"])

    def set_reasoning_effort(self, effort):
        request = {"cancel": threading.Event(), "started": time.monotonic(), "phase": "updating_effort"}
        with self._request_lock:
            if self._reloading or self._active_request is not None or self.runtime.status().get("busy") or self.model_busy():
                raise BusyError("Finish the active request before changing reasoning effort.")
            if self.models is None:
                raise HarnessError("Model capabilities are unavailable for this backend.")
            selected = self.runtime.status()["model"]
            self._active_request = request
        try:
            validated = self.models.validate_effort(effort, selected)
            self.runtime.set_reasoning_effort(validated)
            return {"reasoning_effort": self.runtime.status()["reasoning_effort"]}
        finally:
            with self._request_lock:
                self._active_request = None

    def select_model(self, key, assessment_id=None, accept_warnings=False):
        with self._request_lock:
            if self._reloading or self._active_request is not None or self.runtime.status().get("busy"):
                raise BusyError("Finish the active request before switching models.")
            # Reserve the operation here; provider validation runs in its worker.
            return self.model_operations().start(key, assessment_id=assessment_id, accept_warnings=accept_warnings)

    def chat(self, prompt, instructions, *, session_id=None, images=None):
        request = {"cancel": threading.Event(), "started": time.monotonic(),
                   "phase": "checking_model" if self.models is not None else "checking_network"}
        with self._request_lock:
            if self._reloading:
                raise BusyError("Qode is reloading changed code. Try again when it reconnects.")
            if self._active_request is not None or self.runtime.status().get("busy") or self.model_busy():
                raise BusyError("Another request is active. Finish or stop it first.")
            self._active_request = request
        access = ExitStack()
        try:
            access.enter_context(model_access(self.runtime.config.state_dir))
            if self.models is not None:
                state = self.models.state(self.runtime.status()["model"], refresh=True)
                with self._request_lock:
                    if request["cancel"].is_set():
                        raise CancelledError("Request cancelled before model submission.")
                    if not state["ready"]:
                        raise HarnessError("Select a loaded model with compatible settings before sending a message.")
                    request["phase"] = "checking_network"
            network = self.network.status(refresh=True)
            with self._request_lock:
                self._network_status = network
                if request["cancel"].is_set():
                    raise CancelledError("Request cancelled before model submission.")
                self.runtime.set_network_access(network["effective"] == "online")
                request["phase"] = "starting_runtime"
            # The same Event closes the gap between preflight and native startup.
            return self.runtime.chat(prompt, instructions, session_id=session_id,
                                     images=images, cancel_event=request["cancel"])
        finally:
            try:
                access.close()
            finally:
                with self._request_lock:
                    self._active_request = None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        # Do not log chat content, filenames, or query strings.
        print("Local browser request:", self.command, args[1] if len(args) > 1 else "")

    def send_bytes(self, data, content_type="application/json", code=200):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def json_reply(self, obj, code=200):
        self.send_bytes(json.dumps(obj).encode(), code=code)

    def allowed_host(self):
        port = self.server.server_address[1]
        return self.headers.get("Host") in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def do_GET(self):
        if not self.allowed_host():
            return self.json_reply({"error": "Open this app at http://127.0.0.1:8765"}, 403)
        parsed = urlsplit(self.path)
        try:
            if parsed.path == "/":
                return self.send_bytes((UI_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
            assets = {"/assets/app.js": ("app.js", "text/javascript; charset=utf-8"),
                      "/assets/workspace.js": ("workspace.js", "text/javascript; charset=utf-8"),
                      "/assets/permissions.js": ("permissions.js", "text/javascript; charset=utf-8"),
                      "/assets/composer.js": ("composer.js", "text/javascript; charset=utf-8"),
                      "/assets/models.js": ("models.js", "text/javascript; charset=utf-8"),
                      "/assets/model_loading.js": ("model_loading.js", "text/javascript; charset=utf-8"),
                      "/assets/styles.css": ("styles.css", "text/css; charset=utf-8")}
            if parsed.path in assets:
                name, content_type = assets[parsed.path]
                return self.send_bytes((UI_DIR / name).read_bytes(), content_type)
            if parsed.path == "/version":
                return self.json_reply(self.server.live_reload.version())
            if parsed.path == "/threads":
                return self.json_reply(self.server.runtime.list_threads(parse_qs(parsed.query).get("cursor", [None])[0]))
            if parsed.path == "/thread":
                return self.json_reply(self.server.runtime.read_thread(parse_qs(parsed.query).get("id", [""])[0]))
            if parsed.path == "/health":
                return self.json_reply({"application": "local-llm-harness", "checkout": str(Path(__file__).resolve().parent)})
            if parsed.path == "/status":
                return self.json_reply(self.server.status())
            if parsed.path == "/models":
                return self.json_reply(self.server.model_inventory())
            if parsed.path == "/screenshots":
                return self.json_reply({"files": screenshot_files()})
            if parsed.path == "/image":
                key = parse_qs(parsed.query).get("id", [""])[0]
                p = FILES.get(key)
                if p is None or p.resolve().parent != SCREENSHOTS.resolve() or p.suffix.lower() not in EXTENSIONS or not p.is_file():
                    return self.json_reply({"error": "Unknown screenshot. Refresh the screenshot list."}, 404)
                if p.stat().st_size > 40 * 1024 * 1024:
                    raise ValueError("Screenshot exceeds 40 MB. Choose a smaller file.")
                return self.send_bytes(p.read_bytes(), mimetypes.guess_type(p.name)[0] or "application/octet-stream")
            return self.json_reply({"error": "Not found"}, 404)
        except (OSError, ValueError) as e:
            return self.json_reply({"error": str(e)}, 400)
        except HarnessError as e:
            return self.json_reply({"error": str(e)}, e.status_code)

    def do_POST(self):
        origin = self.headers.get("Origin")
        if not self.allowed_host() or origin != "http://" + self.headers.get("Host", ""):
            return self.json_reply({"error": "Only requests from this local browser page are accepted."}, 403)
        if self.path not in {"/chat", "/cancel", "/network", "/permissions", "/approval", "/model", "/effort",
                             "/model/preflight", "/model/cancel", "/model/reconcile"}:
            return self.json_reply({"error": "Not found"}, 404)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BODY:
                return self.json_reply({"error": "Request must be smaller than 12 MB."}, 413)
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise ValueError("Expected JSON.")
            body = json.loads(self.rfile.read(size))
            if self.path == "/model/preflight":
                if not isinstance(body, dict) or set(body) != {"key"}:
                    raise ValueError("Specify only the downloaded model key.")
                if self.server.model_busy() or self.server.runtime.status().get("busy"):
                    raise BusyError("Finish the active request before checking another load.")
                return self.json_reply(self.server.model_operations().preflight(body["key"]))
            if self.path in {"/model/cancel", "/model/reconcile"}:
                allowed = {"id"} if self.path == "/model/cancel" else {"id", "confirm_stopped"}
                if not isinstance(body, dict) or "id" not in body or set(body) - allowed:
                    raise ValueError("Specify the current operation ID.")
                operations = self.server.model_operations()
                if self.path == "/model/cancel":
                    return self.json_reply(operations.cancel(body["id"]))
                confirmed = body.get("confirm_stopped", False)
                if not isinstance(confirmed, bool):
                    raise ValueError("confirm_stopped must be a boolean")
                return self.json_reply(operations.reconcile(body["id"], confirm_stopped=confirmed))
            if self.path == "/effort":
                if not isinstance(body, dict) or set(body) != {"effort"}:
                    raise ValueError("Specify only reasoning effort.")
                return self.json_reply(self.server.set_reasoning_effort(body["effort"]))
            if self.path == "/model":
                if not isinstance(body, dict) or "key" not in body or set(body) - {"key", "assessment_id", "accept_warnings"}:
                    raise ValueError("Specify the model key and optional reviewed memory assessment.")
                return self.json_reply(self.server.select_model(body["key"], body.get("assessment_id"), body.get("accept_warnings", False)), 202)
            if self.path == "/permissions":
                if not isinstance(body, dict) or set(body) != {"mode"}:
                    raise ValueError("Specify only permission mode.")
                return self.json_reply(self.server.set_permission_mode(body["mode"]))
            if self.path == "/approval":
                if not isinstance(body, dict) or set(body) != {"id", "decision"}:
                    raise ValueError("Specify only an approval ID and decision.")
                self.server.runtime.resolve_approval(body["id"], body["decision"])
                return self.json_reply({"resolved": True})
            if self.path == "/network":
                if not isinstance(body, dict) or set(body) != {"mode"}:
                    raise ValueError("Specify only network mode.")
                return self.json_reply(self.server.set_network_mode(body["mode"]))
            if self.path == "/cancel":
                if body != {}:
                    raise ValueError("Cancellation accepts an empty JSON object.")
                return self.json_reply({"cancelled": self.server.cancel()})
            prompt, instructions, session, images = validate_chat(body)
            result = self.server.chat(prompt, instructions, session_id=session, images=images)
            self.json_reply(result)
        except (ValueError, KeyError, TypeError, OSError) as e:
            self.json_reply({"error": str(e)}, getattr(e, "status_code", 400))
        except CancelledError as e:
            self.json_reply({"error": str(e), "session_id": e.session_id,
                             "partial_text": e.partial_text, "interruption": e.interruption}, e.status_code)
        except Exception as e:
            # Runtime exceptions contain bounded public errors, never raw prompts.
            code = getattr(e, "status_code", 502)
            self.json_reply({"error": str(e), "session_id": getattr(e, "session_id", None)}, code)


def run_server(config: RuntimeConfig, *, port=PORT, reload_enabled=True):
    """Run one browser backend; terminal clients use request-level model locks."""
    from local_harness.state import browser_server_lease

    with browser_server_lease(config.state_dir):
        return _run_server(config, port=port, reload_enabled=reload_enabled)


def _run_server(config: RuntimeConfig, *, port=PORT, reload_enabled=True):
    """Serve the browser application; return 75 when its supervisor should reload."""
    from local_harness.model_selection import selected_config
    config = selected_config(config)
    runtime = Runtime(config)
    runtime.start()
    live_reload = LiveReload(Path(__file__).resolve().parent, enabled=reload_enabled)
    server = HarnessServer((HOST, port), runtime, NetworkPolicy(config.network_mode), live_reload,
                           models=ModelManager(config))
    print(f"Open Qode at http://127.0.0.1:{port} in your browser.")
    print("Keep this terminal open. Ctrl+C stops this browser helper, not LM Studio.")
    print("The configured local model server must already be running.")
    if live_reload.enabled:
        print("Live reload enabled. Code changes reload the page; Python changes restart the server when idle.")
    live_reload.start(server)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBrowser helper stopped.")
    finally:
        server.cancel()
        if server._model_operations:
            server._model_operations.close()
        runtime.close()
        server.server_close()
        live_reload.close()
    if live_reload.restarting:
        print("Reloading changed Python code...", flush=True)
        return 75
    return 0
