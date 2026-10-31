"""Codex stdio app-server adapter. No SDK or model service dependency.

The experimental environments=[] field is required to omit native environment
tools in 0.163.0. It is sent at thread creation and every turn, including resume.
The read-only sandbox is additional protection, not the execution prohibition.
"""

import base64
from dataclasses import replace
from collections import deque
import json
import os
from pathlib import Path
import queue
import re
import shutil
import signal
import subprocess
import threading
import time
import uuid

from .config import RuntimeConfig
from .coordination import model_access
from .conversations import HistoryError, query_history, thread_messages, thread_summary
from .relay import LocalResponsesAdapter, STREAM_IDLE_TIMEOUT_MS
from .permissions import ApprovalQueue, APPROVAL_METHODS, native_policy, validate_mode
from .state import atomic_write, prepare_state_directory
from .errors import HarnessError, ConfigurationError, BusyError, CancelledError
from .inference_state import InferenceReservation
from .executables import codex_version
from .codex_rpc import CodexQueryError, query_native

MAX_IMAGE_BYTES = 40 * 1024 * 1024
MAX_PROTOCOL_LINE = 4 * 1024 * 1024
STARTUP_TIMEOUT_SECONDS = 15
INTERRUPT_GRACE_SECONDS = 5
DISABLED_FEATURES = (
    "shell_tool", "unified_exec", "shell_snapshot", "stable_environment_tools",
    "code_mode", "code_mode_only", "code_mode_host", "code_mode_prewarm",
    "multi_agent", "multi_agent_v2", "apps", "plugins", "remote_plugin",
    "hooks", "in_app_browser", "in_app_local_automation", "browser_use",
    "browser_use_external", "browser_use_full_cdp_access", "computer_use",
    "image_generation", "view_image", "request_permissions_tool", "deferred_executor",
    "skill_search", "skill_mcp_dependency_install", "memories", "goals", "sleep_tool",
    "realtime_conversation", "daemon_auto_start", "api_key_model_discovery",
    "api_key_cyber_access_programs", "unbounded_connection_retries", "guardian_approval",
    "enable_request_compression", "workspace_dependencies", "in_app_updates",
    "tool_suggest", "plugin_sharing", "system_proxy_fallback", "respect_system_proxy", "worktrees",
)
QODE_INSTRUCTIONS = (
    "Shell, file-change, and web tools are disabled in this integration. "
    "Selected permissions do not enable tools."
)


def _toml_value(value):
    if isinstance(value, dict):
        return "{ " + ", ".join(json.dumps(k) + " = " + _toml_value(v) for k, v in value.items()) + " }"
    return json.dumps(value)


def codex_context(config):
    """Pinned Codex reserves 5% of context and needs a compaction allowance."""
    effective = config.context_tokens * 95 // 100
    compact = effective - config.max_output_tokens - 2048
    if compact < 4096:
        raise ConfigurationError("Codex needs at least 4096 history tokens after output and 2048 overhead within 95% of context")
    return effective, compact


def _image_inputs(images):
    if images is None:
        return []
    if not isinstance(images, (list, tuple)) or len(images) > 8:
        raise ValueError("images must be a list of at most eight local images")
    result, total = [], 0
    for image in images:
        declared_mime = None
        if isinstance(image, Path):
            if image.stat().st_size > MAX_IMAGE_BYTES:
                raise ValueError("Images exceed the 40 MiB limit")
            with image.open("rb") as stream:
                data = stream.read(MAX_IMAGE_BYTES + 1)
        elif isinstance(image, bytes):
            data = image
        elif isinstance(image, str):
            match = re.fullmatch(r"data:(image/(?:png|jpeg|webp));base64,([A-Za-z0-9+/=\r\n]+)", image)
            if not match or len(image) > MAX_IMAGE_BYTES * 4 // 3 + 1024:
                raise ValueError("Images must be local PNG, JPEG, or WebP data URLs")
            declared_mime = match[1]
            try:
                data = base64.b64decode(match[2].replace("\r", "").replace("\n", ""), validate=True)
            except ValueError as exc:
                raise ValueError("Invalid image base64") from exc
        else:
            raise ValueError("Unsupported image input")
        total += len(data)
        if total > MAX_IMAGE_BYTES:
            raise ValueError("Images exceed the 40 MiB limit")
        mime = ("image/png" if data.startswith(b"\x89PNG\r\n\x1a\n") else
                "image/jpeg" if data.startswith(b"\xff\xd8\xff") else
                "image/webp" if data[:4] == b"RIFF" and data[8:12] == b"WEBP" else None)
        if not mime or (declared_mime and declared_mime != mime):
            raise ValueError("Image format does not match its PNG, JPEG, or WebP content")
        result.append({"type": "image", "url": f"data:{mime};base64," + base64.b64encode(data).decode("ascii")})
    return result


class Runtime:
    def __init__(self, config: RuntimeConfig):
        self.config = config
        self._state_lock = threading.RLock()
        self._turn_lock = threading.Lock()
        self._start_lock = threading.Lock()
        self._cancel = threading.Event()
        self._ready = False
        self._version = None
        self._last_error = None
        self._session_id = None
        self._busy = False
        self._process = None
        self._progress = None
        self._network_access = False
        self._permission_mode = config.permission_mode
        self._approvals = ApprovalQueue()
        self._state_dir = Path(config.state_dir)
        self._codex_home = self._state_dir / "codex"
        self._workspace = self._state_dir / "workspace"
        self._terminal_catalogs = []

    def status(self):
        with self._state_lock:
            progress = dict(self._progress) if self._progress else None
            if progress:
                progress["elapsed_seconds"] = round(time.monotonic() - progress.pop("started"), 1)
            return {"ready": self._ready, "busy": self._busy, "version": self._version,
                    "model": self.config.model, "last_error": self._last_error,
                    "session_id": self._session_id, "active_progress": progress,
                    "tools_enabled": False, "telemetry_enabled": False,
                    "permission_mode": self._permission_mode,
                    "workspace": str(self._workspace), "approvals": self._approvals.snapshot(),
                    "network_access": self._network_access, "web_search_enabled": False,
                    "instruction_policy": self.config.instruction_policy,
                    "agent_name": "Qode", "context_tokens": self.config.context_tokens,
                    "reasoning_effort": self.config.reasoning_effort,
                    "effective_context_tokens": codex_context(self.config)[0],
                    "auto_compact_token_limit": codex_context(self.config)[1],
                    "max_output_tokens": self.config.max_output_tokens, "temperature": self.config.temperature}

    def set_model(self, model, *, reasoning_effort=None):
        """Change subsequent native turns without replacing the thread or its history."""
        with self._state_lock:
            if self._busy:
                raise BusyError("Finish or stop the active request before switching models.")
            self.config = replace(self.config, model=model,
                                  reasoning_effort=(self.config.reasoning_effort if reasoning_effort is None
                                                    else reasoning_effort))

    def set_reasoning_effort(self, effort):
        with self._state_lock:
            if self._busy:
                raise BusyError("Finish or stop the active request before changing reasoning effort.")
            self.config = replace(self.config, reasoning_effort=effort)

    def set_permission_mode(self, mode):
        validate_mode(mode)
        with self._state_lock:
            if self._busy:
                raise BusyError("Finish or stop the active request before changing permissions.")
            self._permission_mode = mode

    def resolve_approval(self, request_id, decision):
        with self._state_lock:
            if not self._busy or self._cancel.is_set():
                raise BusyError("This approval is no longer pending.")
            try:
                self._approvals.decide(request_id, decision)
            except LookupError as exc:
                raise BusyError(str(exc)) from exc
            if decision == "cancel":
                self._cancel.set()

    def set_network_access(self, enabled):
        if not isinstance(enabled, bool):
            raise ValueError("Network access must be a boolean")
        with self._state_lock:
            if self._busy:
                raise BusyError("Cannot change network access during a turn", session_id=self._session_id)
            self._network_access = enabled

    @staticmethod
    def _validate_session_id(session_id):
        try:
            if not isinstance(session_id, str) or str(uuid.UUID(session_id)) != session_id:
                raise ValueError()
        except (ValueError, AttributeError) as exc:
            raise ValueError("session_id must be a native Codex UUID") from exc

    def _history_request(self, method, params):
        if not self._turn_lock.acquire(blocking=False):
            raise BusyError("Finish or stop the active request before opening another conversation.")
        try:
            self.start()
            return query_history(self._executable, self._env, self._workspace, method, params, self._stop,
                                 arguments=self._native_arguments())
        except (HistoryError, OSError) as exc:
            raise HarnessError(str(exc)) from exc
        finally:
            self._turn_lock.release()

    def list_threads(self, cursor=None):
        if cursor is not None and (not isinstance(cursor, str) or len(cursor) > 2048):
            raise ValueError("Invalid conversation cursor")
        result = self._history_request("thread/list", {
            "limit": 40, "cursor": cursor, "sortKey": "updated_at", "sortDirection": "desc",
            "cwd": str(self._workspace), "modelProviders": ["local_harness"],
        })
        return {"threads": [thread_summary(thread) for thread in result.get("data", [])],
                "next_cursor": result.get("nextCursor")}

    def read_thread(self, session_id):
        self._validate_session_id(session_id)
        result = self._history_request("thread/read", {"threadId": session_id, "includeTurns": True})
        thread = result.get("thread", {})
        if (thread.get("id") != session_id or thread.get("modelProvider") != "local_harness"
                or thread.get("cwd") != str(self._workspace)):
            raise HarnessError("Conversation does not belong to this application.", status_code=404)
        return {**thread_summary(thread), "messages": thread_messages(thread)}

    def _settings(self, endpoint=None):
        sandbox, approval, _ = native_policy(self._permission_mode, self._workspace, self._network_access)
        return {
            "model": self.config.model, "model_provider": "local_harness",
            "model_context_window": self.config.context_tokens,
            "model_auto_compact_token_limit": codex_context(self.config)[1],
            "model_reasoning_effort": self.config.reasoning_effort,
            "model_reasoning_summary": "none", "web_search": "disabled",
            "check_for_update_on_startup": False, "approval_policy": approval,
            "approvals_reviewer": "user", "sandbox_mode": sandbox,
            "sandbox_workspace_write": {"network_access": self._network_access},
            "project_doc_max_bytes": 0,
            "analytics": {"enabled": False}, "feedback": {"enabled": False},
            "otel": {"exporter": "none", "trace_exporter": "none", "metrics_exporter": "none"},
            "features": {**{name: False for name in DISABLED_FEATURES}, "skip_host_skill_discovery": True},
            "mcp_servers": {},
            "model_providers": {"local_harness": {
                "name": "Local model", "base_url": endpoint or self.config.endpoint,
                "wire_api": "responses", "requires_openai_auth": False,
                "supports_websockets": False, "request_max_retries": 0,
                "stream_max_retries": 0, "stream_idle_timeout_ms": STREAM_IDLE_TIMEOUT_MS,
            }},
        }

    def _native_arguments(self, endpoint=None, *, strict=True):
        # Every child pins this client's settings, even when another client
        # atomically refreshes the shared on-disk configuration.
        arguments = [self._executable, "--no-daemon"]
        if strict:
            arguments.append("--strict-config")
        for key, value in self._settings(endpoint).items():
            arguments.extend(["-c", key + "=" + _toml_value(value)])
        return arguments

    def _prepare(self):
        if os.name != "posix":
            raise ConfigurationError("This runtime integration currently requires Linux or WSL")
        executable = os.path.expanduser(self.config.executable)
        found = shutil.which(executable)
        if not found:
            raise ConfigurationError("Codex executable was not found; configure CODEX_EXECUTABLE")
        # Keep the original NVM launcher directory, before resolving its symlink.
        self._executable = os.path.abspath(found)
        try:
            prepare_state_directory(self._state_dir)
        except ValueError as exc:
            raise ConfigurationError(str(exc)) from exc
        for directory in (self._codex_home, self._workspace, self._state_dir / "home", self._state_dir / "tmp"):
            directory.mkdir(mode=0o700, exist_ok=True)
        self._env = {
            "PATH": str(Path(self._executable).parent) + os.pathsep + os.environ.get("PATH", os.defpath),
            "HOME": str(self._state_dir / "home"), "CODEX_HOME": str(self._codex_home),
            "XDG_CONFIG_HOME": str(self._state_dir / "home/.config"),
            "XDG_CACHE_HOME": str(self._state_dir / "home/.cache"),
            "TMPDIR": str(self._state_dir / "tmp"), "LANG": "C.UTF-8", "NO_COLOR": "1",
            "NO_PROXY": "*", "no_proxy": "*",
        }
        # The app owns only this isolated configuration; no user config is read.
        config_text = "\n".join(key + " = " + _toml_value(value) for key, value in self._settings().items()) + "\n"
        atomic_write(self._codex_home / "config.toml", config_text)

    def prepare_terminal(self, endpoint):
        """Validate native policy and prepare a TUI using this application's history.

        The relay URL and terminal-only overrides belong to the child process,
        never the persistent config used by browser history queries.
        """
        self.start()
        model = {
            "slug": self.config.model, "display_name": self.config.model,
            "description": "Configured Qode local model",
            "default_reasoning_level": self.config.reasoning_effort,
            "supported_reasoning_levels": [{"effort": self.config.reasoning_effort,
                                             "description": "Configured Qode reasoning effort"}],
            "shell_type": "disabled", "visibility": "list", "supported_in_api": True,
            "priority": 0, "support_verbosity": False,
            "truncation_policy": {"mode": "tokens", "limit": 10000},
            "experimental_supported_tools": [], "base_instructions": QODE_INSTRUCTIONS,
            "context_window": self.config.context_tokens, "max_context_window": self.config.context_tokens,
            "input_modalities": ["text", "image"], "tool_mode": "direct",
            "include_apps_usage_instructions": False, "default_reasoning_summary": "none",
            "node_repl_disabled": True,
        }
        catalog = self._state_dir / "tmp" / ("qode-models-" + uuid.uuid4().hex + ".json")
        atomic_write(catalog, json.dumps({"models": [model]}) + "\n")
        self._terminal_catalogs.append(catalog)
        settings = self._settings(endpoint)
        settings["model_catalog_json"] = str(catalog)
        settings["features"]["default_mode_request_user_input"] = True
        arguments = [self._executable, "--no-daemon", "--strict-config"]
        for key, value in settings.items():
            arguments.extend(["-c", key + "=" + _toml_value(value)])
        environment = dict(self._env)
        environment.pop("NO_COLOR", None)
        for key in ("TERM", "COLORTERM", "TERM_PROGRAM", "TERM_PROGRAM_VERSION", "NO_COLOR"):
            if key in os.environ:
                environment[key] = os.environ[key]
        return arguments, environment, self._workspace

    def start(self):
        """Validate executable identity, configuration, and policy without inference."""
        with self._start_lock:
            if self._ready:
                return self.status()
            try:
                self._prepare()
                version = subprocess.run([self._executable, "--version"], env=self._env,
                                         cwd=self._workspace, capture_output=True, text=True, timeout=15, check=True)
                try:
                    detected_version = codex_version(self._executable, version.stdout)
                except ValueError as exc:
                    raise ConfigurationError(str(exc)) from exc
                checked = subprocess.run([*self._native_arguments(strict=False), "features", "list"],
                                         env=self._env, cwd=self._workspace, capture_output=True, text=True, timeout=15)
                if checked.returncode:
                    raise ConfigurationError("Codex rejected the isolated runtime configuration: " + checked.stderr[-1200:])
                states = {}
                for line in checked.stdout.splitlines():
                    parts = line.split()
                    if len(parts) >= 3:
                        states[parts[0]] = (" ".join(parts[1:-1]), parts[-1])
                # Some releases force unified_exec on; shell_tool and environments
                # control registration, so unified_exec is not a security gate.
                invalid = [feature for feature in DISABLED_FEATURES if feature != "unified_exec"
                           and states.get(feature, (None, None))[0] != "removed"
                           and states.get(feature, (None, None))[1] != "false"]
                if invalid:
                    raise ConfigurationError("Codex could not verify disabled action features: " + ", ".join(invalid))
                try:
                    query_native(self._executable, self._env, self._workspace, None, {}, self._stop,
                                 arguments=self._native_arguments(), timeout=STARTUP_TIMEOUT_SECONDS,
                                 max_bytes=MAX_PROTOCOL_LINE)
                except CodexQueryError as exc:
                    raise ConfigurationError("Codex app-server initialization could not be verified: " + str(exc)) from exc
                with self._state_lock:
                    self._version, self._ready, self._last_error = detected_version, True, None
            except (OSError, subprocess.SubprocessError) as exc:
                error = ConfigurationError("Codex startup validation failed: " + str(exc))
                self._last_error = str(error)
                raise error from exc
            except HarnessError as exc:
                self._last_error = str(exc)
                raise
        return self.status()

    @staticmethod
    def _stop(process, graceful=False):
        if process is None:
            return
        if graceful and process.poll() is None:
            try:
                process.stdin.close()
                process.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                pass
        # Kill the whole process group, including any unexpected descendants.
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=2)
        # The parent may exit before a child which ignored TERM. Do not leave
        # such descendants alive when releasing the next-turn lock.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def cancel(self):
        with self._state_lock:
            if not self._busy:
                return False
            self._cancel.set()
        # The turn's reader owns protocol writes and handles the native interrupt.
        return True

    def close(self):
        """Finish owned work and remove only this client's terminal catalogs."""
        try:
            self.cancel()
            if self._turn_lock.acquire(timeout=INTERRUPT_GRACE_SECONDS + 10):
                self._turn_lock.release()
                return
            with self._state_lock:
                process = self._process
            self._stop(process)
        finally:
            for catalog in self._terminal_catalogs:
                catalog.unlink(missing_ok=True)
            self._terminal_catalogs.clear()

    def chat(self, prompt, instructions="", session_id=None, images=None, cancel_event=None):
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 500000:
            raise ValueError("prompt must contain 1 through 500000 characters")
        if not isinstance(instructions, str) or len(instructions) > 100000:
            raise ValueError("instructions must be a string of at most 100000 characters")
        if cancel_event is not None and not isinstance(cancel_event, threading.Event):
            raise ValueError("cancel_event must be a threading.Event")
        if session_id is not None:
            self._validate_session_id(session_id)
        inputs = [{"type": "text", "text": prompt}, *_image_inputs(images)]
        if not self._turn_lock.acquire(blocking=False):
            raise BusyError("A chat turn is already running", session_id=self._session_id)
        process = None
        adapter = None
        access = None
        readers = []
        succeeded = False
        try:
            with self._state_lock:
                self._cancel = cancel_event if cancel_event is not None else threading.Event()
                self._busy = True
                self._last_error = None
                self._session_id = session_id
                self._progress = {"phase": "starting", "events": 0, "started": time.monotonic()}
                network_access = self._network_access
                permission_mode = self._permission_mode
                self._approvals.clear()
            sandbox, approval, sandbox_policy = native_policy(permission_mode, self._workspace, network_access)
            if self._cancel.is_set():
                raise CancelledError("Chat cancelled", session_id=self._session_id)
            self.start()
            if self._cancel.is_set():
                raise CancelledError("Chat cancelled", session_id=self._session_id)
            access = model_access(self.config.state_dir)
            access.__enter__()
            adapter = LocalResponsesAdapter(self.config.endpoint,
                                            self.config.instruction_policy, self.config.max_output_tokens,
                                            self.config.temperature, reasoning_effort=self.config.reasoning_effort,
                                            reservation_factory=lambda payload: InferenceReservation(
                                                self.config.state_dir, self.config.endpoint, self.config.model))
            messages = queue.Queue(maxsize=1024)
            stderr = deque(maxlen=20)
            process = subprocess.Popen([*self._native_arguments(adapter.endpoint),
                                        "app-server", "--listen", "stdio://"],
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       env=self._env, cwd=self._workspace, start_new_session=True)
            with self._state_lock:
                self._process = process

            def read_stdout():
                try:
                    while True:
                        line = process.stdout.readline(MAX_PROTOCOL_LINE + 1)
                        if not line:
                            break
                        if len(line) > MAX_PROTOCOL_LINE:
                            messages.put(HarnessError("Codex protocol message exceeded its limit"), timeout=1)
                            break
                        try:
                            value = json.loads(line)
                            if not isinstance(value, dict):
                                raise ValueError()
                        except ValueError:
                            value = HarnessError("Codex returned malformed protocol JSON")
                        messages.put(value, timeout=1)
                except (OSError, queue.Full):
                    pass
                finally:
                    try:
                        messages.put(None, timeout=1)
                    except queue.Full:
                        pass

            def read_stderr():
                for line in iter(lambda: process.stderr.readline(4096), b""):
                    stderr.append(line.decode("utf-8", errors="replace"))

            for target in (read_stdout, read_stderr):
                thread = threading.Thread(target=target, daemon=True)
                thread.start()
                readers.append(thread)
            request_id = 0
            pending = {}
            completed_items = {}
            usage = {}
            completed_turn = None
            turn_id = None
            turn_submitted = False
            interrupt_sent = False
            cancel_started = None
            partial_items = {}

            def send(value):
                process.stdin.write((json.dumps(value, separators=(",", ":")) + "\n").encode())
                process.stdin.flush()

            def partial_text():
                return "\n\n".join(partial_items.values()).strip()

            def next_message(rpc_deadline=None):
                nonlocal usage, completed_turn, interrupt_sent, cancel_started, turn_id
                while True:
                    for response in self._approvals.responses(cancelled=self._cancel.is_set()):
                        send(response)
                    if self._cancel.is_set():
                        if not turn_submitted:
                            raise CancelledError("Chat cancelled before model submission", session_id=self._session_id)
                        if cancel_started is None:
                            cancel_started = time.monotonic()
                            with self._state_lock:
                                self._progress["phase"] = "interrupting"
                        if turn_id and not interrupt_sent and completed_turn is None:
                            send({"id": "qode-interrupt", "method": "turn/interrupt",
                                  "params": {"threadId": self._session_id, "turnId": turn_id}})
                            interrupt_sent = True
                        if time.monotonic() - cancel_started >= INTERRUPT_GRACE_SECONDS:
                            raise CancelledError("Codex did not confirm interruption; its process was stopped",
                                                 session_id=self._session_id, partial_text=partial_text(),
                                                 interruption="terminated")
                    elif rpc_deadline is not None and time.monotonic() >= rpc_deadline:
                        raise HarnessError("Codex startup request did not respond", session_id=self._session_id)
                    try:
                        message = messages.get(timeout=0.1)
                    except queue.Empty:
                        continue
                    if message is None:
                        if self._cancel.is_set():
                            raise CancelledError("Codex closed before confirming interruption", session_id=self._session_id,
                                                 partial_text=partial_text(), interruption="terminated")
                        raise HarnessError("Codex app-server closed before the turn completed", session_id=self._session_id)
                    if isinstance(message, Exception):
                        raise message
                    if "id" in message and "method" in message:
                        if message["method"] in APPROVAL_METHODS:
                            params = message.get("params")
                            with self._state_lock:
                                self._approvals.add(message["id"], message["method"], params,
                                                    self._session_id, turn_id, self._workspace)
                                if permission_mode == "full-access":
                                    request = self._approvals.snapshot()[-1]
                                    self._approvals.decide(request["id"], "accept")
                                    for response in self._approvals.responses(cancelled=self._cancel.is_set()):
                                        send(response)
                                    self._approvals.resolved(message["id"])
                            continue
                        # No host tool, authorization, or auth-refresh requests are granted.
                        send({"id": message["id"], "error": {"code": -32601, "message": "Host actions are disabled"}})
                        raise HarnessError("Codex requested a disabled host action", session_id=self._session_id)
                    if "id" in message:
                        if message["id"] == "qode-interrupt":
                            # Confirmation is turn/completed, not the RPC acknowledgement.
                            continue
                        return message
                    method = message.get("method", "")
                    params = message.get("params") or {}
                    if method == "serverRequest/resolved":
                        if params.get("threadId") == self._session_id:
                            self._approvals.resolved(params.get("requestId"))
                        continue
                    with self._state_lock:
                        self._progress["events"] += 1
                    if method == "turn/started":
                        turn_id = (params.get("turn") or {}).get("id")
                    elif method == "item/agentMessage/delta":
                        item_id = params.get("itemId", "answer")
                        partial_items[item_id] = partial_items.get(item_id, "") + params.get("delta", "")
                    elif method in ("item/started", "item/completed"):
                        item = params.get("item") or {}
                        kind = item.get("type")
                        if kind in ("commandExecution", "fileChange", "mcpToolCall", "dynamicToolCall", "collabAgentToolCall", "webSearch", "imageGeneration"):
                            raise HarnessError("Codex emitted an action disabled by the chat-only policy", session_id=self._session_id)
                        if method == "item/completed" and kind == "agentMessage":
                            completed_items[item.get("id", str(len(completed_items)))] = item
                            partial_items[item.get("id", "answer")] = item.get("text", "")
                    elif method == "thread/tokenUsage/updated":
                        usage = params.get("tokenUsage") or {}
                    elif method == "turn/completed":
                        completed_turn = params.get("turn") or {}
                        return message

            def request(method, params):
                nonlocal request_id, turn_submitted
                if self._cancel.is_set():
                    raise CancelledError("Chat cancelled before model submission", session_id=self._session_id)
                request_id += 1
                current_id = request_id
                send({"id": current_id, "method": method, "params": params})
                if method == "turn/start":
                    turn_submitted = True
                rpc_deadline = None if method == "turn/start" else time.monotonic() + STARTUP_TIMEOUT_SECONDS
                while current_id not in pending:
                    message = next_message(rpc_deadline)
                    if "id" in message:
                        pending[message["id"]] = message
                reply = pending.pop(current_id)
                if "error" in reply:
                    error = reply["error"]
                    raise HarnessError("Codex " + method + " failed: " + str(error.get("message", "Unknown error"))[:1000], session_id=self._session_id)
                return reply.get("result", {})

            request("initialize", {"clientInfo": {"name": "local_llm_harness", "version": "0.1.0"},
                                   "capabilities": {"experimentalApi": True}})
            send({"method": "initialized"})
            thread_params = {"model": self.config.model, "modelProvider": "local_harness",
                             "cwd": str(self._workspace), "approvalPolicy": approval, "approvalsReviewer": "user",
                             "sandbox": sandbox,
                             "config": self._settings(adapter.endpoint)}
            if session_id:
                thread_params.update(threadId=session_id, excludeTurns=True)
                response = request("thread/resume", thread_params)
            else:
                thread_params.update(environments=[], ephemeral=False)
                response = request("thread/start", thread_params)
            native_id = response.get("thread", {}).get("id")
            if not native_id or (session_id and native_id != session_id):
                raise HarnessError("Codex did not return the requested native session")
            with self._state_lock:
                self._session_id = native_id
                self._progress["phase"] = "generating"
            result = request("turn/start", {"threadId": native_id, "input": inputs, "environments": [],
                                            "effort": self.config.reasoning_effort, "summary": "none",
                                            "collaborationMode": {"mode": "default", "settings": {
                                                "model": self.config.model, "reasoning_effort": self.config.reasoning_effort,
                                                "developer_instructions": QODE_INSTRUCTIONS + "\n\n" + instructions}},
                                            "approvalPolicy": approval, "approvalsReviewer": "user",
                                            "sandboxPolicy": sandbox_policy})
            turn_id = result.get("turn", {}).get("id")
            if not turn_id:
                raise HarnessError("Codex did not return a turn ID", session_id=native_id)
            while completed_turn is None:
                next_message()
            if completed_turn.get("id") != turn_id:
                raise HarnessError("Codex completed an unexpected turn", session_id=native_id)
            state = completed_turn.get("status")
            if state == "interrupted":
                succeeded = True  # Let native shutdown flush the interrupted session.
                raise CancelledError("Chat interrupted.",
                                     session_id=native_id, partial_text=partial_text(), interruption="native")
            if state != "completed":
                error = completed_turn.get("error") or {}
                raise HarnessError("Local model turn failed: " + str(error.get("message", state))[:1000], session_id=native_id)
            for item in completed_turn.get("items", []):
                if item.get("type") == "agentMessage":
                    completed_items[item.get("id", str(len(completed_items)))] = item
            finals = [item for item in completed_items.values() if item.get("phase") == "final_answer"]
            text = "\n\n".join(item.get("text", "") for item in (finals or completed_items.values())).strip()
            if not text:
                raise HarnessError("Codex completed without an assistant answer", session_id=native_id)
            succeeded = True
            return {"text": text, "session_id": native_id, "usage": usage, "status": "completed", "reasoning": ""}
        except HarnessError as exc:
            if not exc.session_id:
                exc.session_id = self._session_id
            with self._state_lock:
                self._last_error = str(exc)
            raise
        except (OSError, ValueError, TypeError) as exc:
            error = (CancelledError("Chat cancelled", session_id=self._session_id) if self._cancel.is_set()
                     else HarnessError("Codex transport failed: " + str(exc)[:500], session_id=self._session_id,
                                       status_code=getattr(exc, "status_code", None)))
            with self._state_lock:
                self._last_error = str(error)
            raise error from exc
        finally:
            self._stop(process, graceful=succeeded)
            if adapter:
                adapter.close()
            for reader in readers:
                reader.join(timeout=1)
            if process:
                for stream in (process.stdin, process.stdout, process.stderr):
                    try:
                        stream.close()
                    except OSError:
                        pass
            with self._state_lock:
                self._process = None
                self._busy = False
                self._progress = None
                self._approvals.clear()
            if access is not None:
                access.__exit__(None, None, None)
            self._turn_lock.release()
