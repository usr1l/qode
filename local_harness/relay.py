"""Local Responses transport compatibility for Qwen chat templates.

Codex can append developer instructions between turns. Qwen's template requires
system instructions at the beginning. Only the outbound provider request is
adapted; native session history and response streams remain unchanged.
"""

import copy
import http.client
import http.server
import json
import select
import socket
import threading
from urllib.parse import urlsplit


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
    def __init__(self, endpoint, timeout_seconds, instruction_policy="leading", max_output_tokens=4096, temperature=0.1):
        upstream = urlsplit(endpoint)
        self._connections = set()
        self._lock = threading.Lock()
        owner = self

        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = False

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def setup(self):
                super().setup()
                self.connection.settimeout(min(30, timeout_seconds))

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
                    requested_cap = payload.get("max_output_tokens", max_output_tokens)
                    if isinstance(requested_cap, bool) or not isinstance(requested_cap, int) or requested_cap < 1:
                        raise ValueError("Invalid provider output token limit")
                    payload["max_output_tokens"] = min(requested_cap, max_output_tokens)
                    payload["temperature"] = temperature
                    body = json.dumps(payload, separators=(",", ":")).encode()
                except (ValueError, TypeError) as exc:
                    self.send_error(400, str(exc))
                    return
                connection_type = http.client.HTTPSConnection if upstream.scheme == "https" else http.client.HTTPConnection
                connection = connection_type(upstream.hostname, upstream.port, timeout=timeout_seconds)
                with owner._lock:
                    owner._connections.add(connection)
                done = threading.Event()

                def watch_client():
                    while not done.wait(0.1):
                        try:
                            readable, _, _ = select.select([self.connection], [], [], 0)
                            if readable and not self.connection.recv(1, socket.MSG_PEEK):
                                owner._disconnect(connection)
                                return
                        except OSError:
                            return

                threading.Thread(target=watch_client, daemon=True).start()
                headers_sent = False
                try:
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
                    # read1 forwards available bytes immediately, including SSE deltas.
                    while True:
                        chunk = response.read1(65536)
                        if not chunk:
                            break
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
        self._server.shutdown()
        with self._lock:
            connections = list(self._connections)
        for connection in connections:
            self._disconnect(connection)
        self._server.server_close()
        self._thread.join(timeout=1)
