"""Local Responses transport compatibility for Qwen chat templates.

Codex can append developer instructions between turns. Qwen's template requires
system instructions at the beginning. Only the outbound provider request is
adapted; native session history and response streams remain unchanged.
"""

import copy
from contextlib import ExitStack
import http.client
import http.server
import json
import queue
import re
import select
import socket
import threading
from urllib.parse import urlsplit

CONNECT_TIMEOUT_SECONDS = 10
KEEPALIVE_SECONDS = 10
STREAM_IDLE_TIMEOUT_MS = 60000
KEEPALIVE = b'event: ping\ndata: {"type":"ping"}\n\n'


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
    """Loopback forwarder with a single fixed local upstream target."""
    def __init__(self, endpoint, instruction_policy="leading", max_output_tokens=4096, temperature=0.1,
                 reasoning_effort=None, before_request=None, request_context=None):
        upstream = urlsplit(endpoint)
        self._connections = set()
        self._lock = threading.Lock()
        self._closed = threading.Event()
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

            def client_disconnected(self):
                try:
                    readable, _, _ = select.select([self.connection], [], [], 0)
                    return bool(readable and not self.connection.recv(1, socket.MSG_PEEK))
                except OSError:
                    return True

            def do_POST(self):
                with ExitStack() as scope:
                    self.forward_request(scope)

            def forward_request(self, scope):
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
                    requested_cap = payload.get("max_output_tokens", max_output_tokens)
                    if isinstance(requested_cap, bool) or not isinstance(requested_cap, int) or requested_cap < 1:
                        raise ValueError("Invalid provider output token limit")
                    payload["max_output_tokens"] = min(requested_cap, max_output_tokens)
                    payload["temperature"] = temperature
                    if reasoning_effort is not None:
                        payload["reasoning"] = {**(payload.get("reasoning") or {}), "effort": reasoning_effort}
                    if request_context is not None:
                        scope.enter_context(request_context(payload))
                    if before_request is not None:
                        before_request(payload)
                    body = json.dumps(payload, separators=(",", ":")).encode()
                except (ValueError, TypeError) as exc:
                    self.send_error(getattr(exc, "status_code", 400), str(exc))
                    return
                # Readiness checks can outlive a native interruption. Do not send
                # that cancelled prompt after the check eventually returns.
                if owner._closed.is_set() or self.client_disconnected():
                    return
                connection_type = http.client.HTTPSConnection if upstream.scheme == "https" else http.client.HTTPConnection
                connection = connection_type(upstream.hostname, upstream.port, timeout=CONNECT_TIMEOUT_SECONDS)
                with owner._lock:
                    owner._connections.add(connection)
                done = threading.Event()
                aborted = threading.Event()

                def watch_client():
                    while not done.wait(0.1):
                        if self.client_disconnected():
                            aborted.set()
                            owner._disconnect(connection)
                            return

                threading.Thread(target=watch_client, daemon=True).start()
                headers_sent = False
                try:
                    connection.connect()
                    connection._local_harness_socket = connection.sock
                    if owner._closed.is_set() or aborted.is_set():
                        return
                    # No generation/read deadline, including prefill before headers.
                    connection.sock.settimeout(None)
                    connection.request("POST", upstream.path.rstrip("/") + "/responses", body=body,
                                       headers={"Content-Type": "application/json", "Accept": "text/event-stream"})
                    connection._local_harness_socket = connection.sock
                    response = connection.getresponse()
                    if 300 <= response.status < 400:
                        self.send_error(502, "Local model redirects are disabled")
                        self.close_connection = True
                        return
                    self.send_response(response.status)
                    self.send_header("Content-Type", response.getheader("Content-Type", "application/json"))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    headers_sent = True
                    self.close_connection = True
                    if response.getheader("Content-Type", "").split(";", 1)[0] == "text/event-stream":
                        self.forward_events(response, connection, done)
                    else:
                        while chunk := response.read1(65536):
                            self.wfile.write(chunk)
                            self.wfile.flush()
                except (OSError, http.client.HTTPException):
                    self.close_connection = True
                    if not headers_sent:
                        try:
                            self.send_error(502, "Local model endpoint unavailable")
                        except OSError:
                            pass
                finally:
                    done.set()
                    connection.close()
                    with owner._lock:
                        owner._connections.discard(connection)

            def forward_events(self, response, connection, done):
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
                        self.wfile.write(event)
                        self.wfile.flush()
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
