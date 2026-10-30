"""Local Responses transport compatibility for Qwen chat templates.

Codex can append developer instructions between turns. Qwen's template requires
system instructions at the beginning. Only the outbound provider request is
adapted; native session history and response streams remain unchanged.
"""

import copy
import http.client
import http.server
import json
import queue
import re
import select
import socket
import threading
import time
from urllib.parse import urlsplit

from .patch_protocol import NativePatchResponse, provider_patch_request

CONNECT_TIMEOUT_SECONDS = 10
KEEPALIVE_SECONDS = 10
STREAM_IDLE_TIMEOUT_MS = 60000
KEEPALIVE = b'event: ping\ndata: {"type":"ping"}\n\n'

OWNED_NAMESPACE = "mcp__qode_files"
OWNED_TOOLS = {"find_files", "read_file", "search_files", "collect_file_result"}


def flatten_owned_tools(payload):
    """Only the application's four MCP tools may cross this compatibility map."""
    result = copy.deepcopy(payload)
    tools = []
    for tool in result.get("tools", []):
        if tool.get("type") == "namespace" and tool.get("name") == OWNED_NAMESPACE:
            for function in tool.get("tools", []):
                if function.get("type") != "function" or function.get("name") not in OWNED_TOOLS:
                    raise ValueError("Unowned function in file namespace.")
                tools.append({**function, "name": OWNED_NAMESPACE + "__" + function["name"]})
        else:
            tools.append(tool)
    result["tools"] = tools
    for item in result.get("input", []):
        if isinstance(item, dict) and item.get("type") == "function_call" and item.get("namespace") == OWNED_NAMESPACE:
            if item.get("name") not in OWNED_TOOLS:
                raise ValueError("Unowned namespaced history call.")
            item["name"] = OWNED_NAMESPACE + "__" + item["name"]
            item.pop("namespace", None)
    choice = result.get("tool_choice")
    if isinstance(choice, dict) and choice.get("namespace") == OWNED_NAMESPACE and choice.get("name") in OWNED_TOOLS:
        choice["name"] = OWNED_NAMESPACE + "__" + choice["name"]
        choice.pop("namespace", None)
    return result


def restore_owned_tools(value):
    if isinstance(value, list):
        return [restore_owned_tools(v) for v in value]
    if isinstance(value, dict):
        result = {k: restore_owned_tools(v) for k, v in value.items()}
        name = result.get("name", "")
        if result.get("type") == "function_call" and isinstance(name, str) and name.startswith(OWNED_NAMESPACE + "__"):
            name = name[len(OWNED_NAMESPACE) + 2:]
            if name in OWNED_TOOLS:
                result.update(name=name, namespace=OWNED_NAMESPACE)
        return result
    return value


def restore_event(event):
    lines = event.decode("utf-8").splitlines()
    for index, line in enumerate(lines):
        if line.startswith("data:") and line[5:].strip() != "[DONE]":
            lines[index] = "data: " + json.dumps(restore_owned_tools(json.loads(line[5:])))
    return ("\n".join(lines) + "\n\n").encode()


def leading_instructions(payload):
    """Preserve instruction order and content without mid-history system roles."""
    result = copy.deepcopy(payload)
    items = result.get("input")
    if not isinstance(items, list):
        return result
    instructions = result.get("instructions") or ""
    if not isinstance(instructions, str):
        raise ValueError("Provider instructions must be text")
    blocks = [instructions] if instructions else []
    remaining = []
    for item in items:
        if not isinstance(item, dict) or item.get("role") not in ("developer", "system"):
            remaining.append(item)
            continue
        content = item.get("content", [])
        if isinstance(content, str):
            blocks.append(content)
        elif isinstance(content, list):
            for part in content:
                if not isinstance(part, dict) or part.get("type") not in ("input_text", "output_text", "text") or not isinstance(part.get("text"), str):
                    raise ValueError("Non-text system instructions cannot be adapted safely")
                blocks.append(part["text"])
        else:
            raise ValueError("Unsupported system instruction content")
    result["input"] = remaining
    result["instructions"] = "\n\n".join(blocks)
    return result


class LocalResponsesAdapter:
    """Per-turn loopback forwarder with a single fixed local upstream target."""
    def __init__(self, endpoint, instruction_policy="leading", max_output_tokens=16384, temperature=0.1,
                 reasoning_effort=None, inference_lock=None, cancel=None, model_instance=None, model_adapter=None,
                 edit_validator=None):
        upstream = urlsplit(endpoint)
        self._connections = set()
        self._lock = threading.Lock()
        self._closed = threading.Event()
        self._flat_tools = False
        owner = self

        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = False

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def setup(self):
                super().setup()
                self.connection.settimeout(30)  # Bound local request upload and blocked writes only.

            def log_message(self, *args):
                pass

            def do_POST(self):
                if self.path != "/v1/responses":
                    self.send_error(404, "Only local Responses requests are supported")
                    return
                expected_host = f"127.0.0.1:{self.server.server_port}"
                if self.headers.get("Host") != expected_host or self.headers.get("Origin") is not None:
                    self.send_error(403, "Only the local runtime may use this endpoint")
                    return
                if self.headers.get_content_type() != "application/json":
                    self.send_error(415, "application/json is required")
                    return
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= 64 * 1024 * 1024:
                        raise ValueError("Provider request size is invalid")
                    payload = json.loads(self.rfile.read(size))
                    if not isinstance(payload, dict):
                        raise ValueError("Provider request must be an object")
                    if instruction_policy == "leading":
                        payload = leading_instructions(payload)
                    # Resource helpers have no supported application surface.
                    payload["tools"] = [t for t in payload.get("tools", []) if t.get("name") not in {
                        "list_mcp_resources", "list_mcp_resource_templates", "read_mcp_resource"}]
                    requested_cap = payload.get("max_output_tokens", max_output_tokens)
                    if isinstance(requested_cap, bool) or not isinstance(requested_cap, int) or requested_cap < 1:
                        raise ValueError("Invalid provider output token limit")
                    payload["max_output_tokens"] = min(requested_cap, max_output_tokens)
                    payload["temperature"] = temperature
                    if reasoning_effort is not None:
                        payload["reasoning"] = {**(payload.get("reasoning") or {}), "effort": reasoning_effort}
                    if model_instance:
                        payload["model"] = model_instance["identifier"]
                    payload, patch_enabled = provider_patch_request(payload)
                    patch_response = NativePatchResponse(patch_enabled, edit_validator)
                    if owner._flat_tools:
                        payload = flatten_owned_tools(payload)
                    body = json.dumps(payload, separators=(",", ":")).encode()
                except (ValueError, TypeError) as exc:
                    self.send_error(400, str(exc))
                    return
                connection_type = http.client.HTTPSConnection if upstream.scheme == "https" else http.client.HTTPConnection
                connection = connection_type(upstream.hostname, upstream.port, timeout=CONNECT_TIMEOUT_SECONDS)
                with owner._lock:
                    owner._connections.add(connection)
                done = threading.Event()
                aborted = threading.Event()

                def watch_client():
                    while not done.wait(0.1):
                        try:
                            readable, _, _ = select.select([self.connection], [], [], 0)
                            if readable and not self.connection.recv(1, socket.MSG_PEEK):
                                aborted.set()
                                owner._disconnect(connection)
                                return
                        except OSError:
                            return

                threading.Thread(target=watch_client, daemon=True).start()
                headers_sent = False
                acquired = False
                def ping():
                    nonlocal headers_sent
                    if not headers_sent:
                        self.send_response(200)
                        self.send_header("Content-Type", "text/event-stream")
                        self.send_header("Connection", "close")
                        self.end_headers()
                        headers_sent = True
                    self.wfile.write(KEEPALIVE)
                    self.wfile.flush()

                def wait_response():
                    # Slow prefill can precede upstream headers. Keep native transport alive.
                    replies = queue.Queue(maxsize=1)
                    def read_headers():
                        try:
                            replies.put(connection.getresponse())
                        except (OSError, http.client.HTTPException) as exc:
                            replies.put(exc)
                    reader = threading.Thread(target=read_headers, daemon=True)
                    reader.start()
                    while True:
                        try:
                            reply = replies.get(timeout=KEEPALIVE_SECONDS)
                            reader.join(timeout=.1)
                            if isinstance(reply, Exception):
                                raise reply
                            return reply
                        except queue.Empty:
                            if owner._closed.is_set() or aborted.is_set():
                                raise OSError("Provider request cancelled.")
                            if payload.get("stream"):
                                ping()
                try:
                    last_ping = time.monotonic()
                    if inference_lock:
                        while not inference_lock.acquire(timeout=.05):
                            if owner._closed.is_set() or aborted.is_set() or cancel and cancel.is_set():
                                return
                            if payload.get("stream") and time.monotonic() - last_ping >= KEEPALIVE_SECONDS:
                                ping()
                                last_ping = time.monotonic()
                        acquired = True
                    if owner._closed.is_set() or aborted.is_set() or cancel and cancel.is_set():
                        return
                    if model_instance and model_adapter:
                        snapshots = model_adapter.call("snapshot")
                        if not any(s["info"].get("instanceReference") == model_instance["instance_reference"]
                                   and s["info"].get("identifier") == model_instance["identifier"] for s in snapshots):
                            raise OSError("The frozen model instance was replaced.")
                    connection.connect()
                    connection._local_harness_socket = connection.sock
                    if owner._closed.is_set() or aborted.is_set() or cancel and cancel.is_set():
                        return
                    # No generation/read deadline, including prefill before headers.
                    connection.sock.settimeout(None)
                    connection.request("POST", upstream.path.rstrip("/") + "/responses", body=body,
                                       headers={"Content-Type": "application/json", "Accept": "text/event-stream"})
                    connection._local_harness_socket = connection.sock
                    response = wait_response()
                    # Retry only a rejected schema, before any prediction output exists.
                    if response.status == 400 and not owner._flat_tools and any(
                            t.get("type") == "namespace" and t.get("name") == OWNED_NAMESPACE for t in payload.get("tools", [])):
                        error_body = response.read(65537)
                        if len(error_body) <= 65536 and re.search(br"namespace|namespaced", error_body, re.I) and re.search(br"unsupported|unknown|invalid|not supported", error_body, re.I):
                            if owner._closed.is_set() or aborted.is_set() or cancel and cancel.is_set():
                                self.close_connection = True
                                return
                            owner._flat_tools = True
                            connection.close()
                            connection.connect()
                            connection.sock.settimeout(None)
                            connection._local_harness_socket = connection.sock
                            if owner._closed.is_set() or aborted.is_set() or cancel and cancel.is_set():
                                self.close_connection = True
                                return
                            body = json.dumps(flatten_owned_tools(payload)).encode()
                            connection.request("POST", upstream.path.rstrip("/") + "/responses", body=body,
                                               headers={"Content-Type": "application/json", "Accept": "text/event-stream"})
                            response = wait_response()
                        else:
                            raise OSError("Provider rejected the file-tool schema.")
                    if 300 <= response.status < 400:
                        if headers_sent:
                            raise OSError("Local model redirects are disabled.")
                        self.send_error(502, "Local model redirects are disabled")
                        self.close_connection = True
                        return
                    if headers_sent and response.status != 200:
                        raise OSError("Local model request failed (HTTP " + str(response.status) + ").")
                    if not headers_sent:
                        self.send_response(response.status)
                        self.send_header("Content-Type", response.getheader("Content-Type", "application/json"))
                        self.send_header("Connection", "close")
                        self.end_headers()
                    headers_sent = True
                    self.close_connection = True
                    if response.getheader("Content-Type", "").split(";", 1)[0] == "text/event-stream":
                        self.forward_events(response, connection, done, patch_response)
                    else:
                        raw = response.read(16 * 1024 * 1024 + 1)
                        if len(raw) > 16 * 1024 * 1024:
                            raise OSError("Provider response exceeded its limit.")
                        if response.status == 200:
                            parsed = json.loads(raw)
                            if owner._flat_tools:
                                parsed = restore_owned_tools(parsed)
                            raw = json.dumps(patch_response.response(parsed), ensure_ascii=False).encode()
                        self.wfile.write(raw)
                        self.wfile.flush()
                except (OSError, http.client.HTTPException, RuntimeError, ValueError) as exc:
                    self.close_connection = True
                    if not headers_sent:
                        try:
                            self.send_error(502, str(exc)[:300] or "Local model endpoint unavailable")
                        except OSError:
                            pass
                    else:
                        try:
                            self.wfile.write(("event: error\ndata: " + json.dumps({"type": "error",
                                              "code": "provider_unavailable", "message": str(exc)[:300]}) + "\n\n").encode())
                            self.wfile.flush()
                        except OSError:
                            pass
                finally:
                    if acquired:
                        inference_lock.release()
                    done.set()
                    connection.close()
                    with owner._lock:
                        owner._connections.discard(connection)

            def forward_events(self, response, connection, done, patch_response):
                events = queue.Queue(maxsize=1)

                def put(value):
                    while not done.is_set():
                        try:
                            events.put(value, timeout=0.1)
                            return
                        except queue.Full:
                            pass

                def read_events():
                    pending = b""
                    try:
                        while not done.is_set():
                            chunk = response.read1(65536)
                            if not chunk:
                                if pending:
                                    put(pending)
                                break
                            pending += chunk
                            while boundary := re.search(br"\r?\n\r?\n", pending):
                                put(pending[:boundary.end()])
                                pending = pending[boundary.end():]
                            if len(pending) > 8 * 1024 * 1024:
                                raise OSError("Provider event exceeded its limit")
                    except (OSError, http.client.HTTPException) as exc:
                        put(exc)
                    finally:
                        put(None)

                reader = threading.Thread(target=read_events, daemon=True)
                reader.start()
                last_forwarded = time.monotonic()
                try:
                    while not done.is_set():
                        try:
                            event = events.get(timeout=KEEPALIVE_SECONDS)
                        except queue.Empty:
                            event = KEEPALIVE
                        if event is None:
                            break
                        if isinstance(event, Exception):
                            raise event
                        # Insert keepalives only between complete SSE events.
                        # Codex ignores ping events but resets its transport idle timer.
                        event = restore_event(event) if owner._flat_tools and event != KEEPALIVE else event
                        event = patch_response.event(event)
                        if event is None:
                            if time.monotonic() - last_forwarded < KEEPALIVE_SECONDS:
                                continue
                            event = KEEPALIVE
                        self.wfile.write(event)
                        self.wfile.flush()
                        last_forwarded = time.monotonic()
                finally:
                    done.set()
                    owner._disconnect(connection)
                    reader.join(timeout=1)

        self._server = Server(("127.0.0.1", 0), Handler)
        self.endpoint = f"http://127.0.0.1:{self._server.server_port}/v1"
        self._thread = threading.Thread(target=lambda: self._server.serve_forever(poll_interval=0.05), daemon=True)
        self._thread.start()

    @staticmethod
    def _disconnect(connection):
        try:
            active_socket = connection.sock or getattr(connection, "_local_harness_socket", None)
            if active_socket:
                active_socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        connection.close()

    def close(self):
        self._closed.set()
        self._server.shutdown()
        with self._lock:
            connections = list(self._connections)
        for connection in connections:
            self._disconnect(connection)
        self._server.server_close()
        self._thread.join(timeout=1)
