"""Fixed-upstream HTTP streaming transport shared by local harness adapters."""

from contextlib import ExitStack
import http.client
import http.server
import json
import queue
import re
import select
import socket
import threading
from urllib.parse import parse_qs, urlsplit

from .model_observation import current_observer
from .request_metrics import diagnostic_context


CONNECT_TIMEOUT_SECONDS = 10
CLEANUP_TIMEOUT_SECONDS = 15
MAX_REQUEST_BYTES = 64 * 1024 * 1024
MAX_EVENT_BYTES = 8 * 1024 * 1024
PROTOCOL_HEADERS = ("Accept", "Anthropic-Version", "Anthropic-Beta")
RESPONSE_HEADERS = ("Content-Type", "Cache-Control", "Retry-After", "Request-Id", "X-Request-Id")
TERMINAL_EVENTS = {"response.completed", "response.failed", "response.incomplete", "message_stop"}


class _Observations:
    """Send numerical events to ordinary and explicitly scoped observers."""
    def __init__(self, observations):
        self.observations = observations

    def event(self, value):
        for observation in self.observations:
            observation.event(value)

    def finish(self, status, confirmed):
        for observation in self.observations:
            observation.finish(status, confirmed)


class _Completion:
    """Observe SSE completion without changing any forwarded bytes."""
    def __init__(self, observe=None, *, chat_choices=None):
        self.pending = b""
        self.complete = False
        self.observe = observe
        self.chat_choices = chat_choices
        self.finished_choices = set()
        self.cleanup_complete = False

    def feed(self, chunk):
        self.pending += chunk
        while match := re.search(br"\r?\n\r?\n", self.pending):
            event, self.pending = self.pending[:match.end()], self.pending[match.end():]
            lines = event.splitlines()
            names = [line[6:].strip() for line in lines if line.startswith(b"event:")]
            data = b"\n".join(line[5:].lstrip(b" ") for line in lines if line.startswith(b"data:"))
            if data.strip() == b"[DONE]" or any(name.decode("ascii", "ignore") in TERMINAL_EVENTS for name in names):
                self.complete = True
            if data:
                try:
                    value = json.loads(data)
                    if self.observe:
                        self.observe(value)
                    if isinstance(value, dict) and isinstance(value.get("type"), str) and value["type"] in TERMINAL_EVENTS:
                        self.complete = True
                    if self.chat_choices is not None and isinstance(value, dict):
                        for choice in value.get('choices', []) if isinstance(value.get('choices'), list) else []:
                            if (isinstance(choice, dict) and type(choice.get('index')) is int
                                    and 0 <= choice['index'] < self.chat_choices
                                    and isinstance(choice.get('finish_reason'), str) and choice['finish_reason']):
                                self.finished_choices.add(choice['index'])
                        if len(self.finished_choices) == self.chat_choices:
                            self.complete = True
                except (ValueError, UnicodeError):
                    pass
        if len(self.pending) > MAX_EVENT_BYTES:
            raise OSError("Provider event exceeded its limit")


class LocalHTTPRelay:
    """Own a loopback listener and all request workers until cleanup finishes.

    Generic callers preserve payload/event bytes. Callers may supply a payload
    transform and complete-event keepalive. No cloud credentials pass through.
    """
    def __init__(self, endpoint, *, routes, transform=None, before_request=None,
                 request_context=None, reservation_factory=None, upstream_headers=None,
                 keepalive=None, keepalive_seconds=10, models_response=None, prepare_request=None,
                 diagnostics=None):
        self.upstream = urlsplit(endpoint)
        if (self.upstream.scheme not in {"http", "https"} or not self.upstream.hostname
                or self.upstream.username or self.upstream.password or self.upstream.query
                or self.upstream.fragment or self.upstream.path.rstrip("/") != "/v1"):
            raise ValueError("The local relay requires a configured /v1 HTTP(S) endpoint")
        self.routes = set(routes)
        self.transform = transform
        self.prepare_request = prepare_request
        self.before_request = before_request
        self.request_context = request_context
        self.reservation_factory = reservation_factory
        self.models_response = models_response
        self.observer = current_observer()
        self.diagnostics = diagnostics
        self.upstream_headers = dict(upstream_headers or {})
        if any(key.lower() not in {"authorization", "x-api-key"} for key in self.upstream_headers):
            raise ValueError("Only explicit local-server authentication headers are configurable")
        self.keepalive, self.keepalive_seconds = keepalive, keepalive_seconds
        self._closed = threading.Event()
        self._lock = threading.RLock()
        self._condition = threading.Condition(self._lock)
        self._connections, self._clients, self._handlers = set(), set(), set()
        owner = self

        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = False

            def process_request(self, request, address):
                def run():
                    try:
                        self.finish_request(request, address)
                    except (OSError, http.client.HTTPException):
                        pass
                    finally:
                        self.shutdown_request(request)
                        with owner._condition:
                            owner._clients.discard(request)
                            owner._handlers.discard(threading.current_thread())
                            owner._condition.notify_all()
                worker = threading.Thread(target=run, daemon=True)
                with owner._lock:
                    owner._clients.add(request)
                    owner._handlers.add(worker)
                worker.start()

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def setup(self):
                super().setup()
                self.connection.settimeout(30)  # Local upload/write wait, not generation.

            def log_message(self, *args):
                pass

            def client_disconnected(self):
                try:
                    readable, _, _ = select.select([self.connection], [], [], 0)
                    return bool(readable and not self.connection.recv(1, socket.MSG_PEEK))
                except OSError:
                    return True

            def do_GET(self):
                owner._handle(self)

            def do_POST(self):
                owner._handle(self)

        self._server = Server(("127.0.0.1", 0), Handler)
        self.endpoint = f"http://127.0.0.1:{self._server.server_port}/v1"
        self._thread = threading.Thread(target=lambda: self._server.serve_forever(poll_interval=0.05), daemon=True)
        self._thread.start()

    def _handle(self, handler):
        handler.close_connection = True
        target = urlsplit(handler.path)
        if (target.scheme or target.netloc or target.fragment
                or (handler.command, target.path) not in self.routes):
            handler.send_error(404, "Unsupported local model API route")
            return
        if (handler.headers.get("Host") != f"127.0.0.1:{self._server.server_port}"
                or handler.headers.get("Origin") is not None):
            handler.send_error(403, "Only local harness requests are accepted")
            return
        if handler.headers.get("Transfer-Encoding") is not None:
            handler.send_error(400, "Request transfer encoding is unsupported")
            return
        if handler.command == 'GET' and target.path == '/v1/qode-diagnostics' and self.diagnostics is not None:
            try:
                query = parse_qs(target.query, strict_parsing=True)
                identity = diagnostic_context({'version': 1, 'session_id': query['session_id'][0],
                    'turn_id': query['turn_id'][0], 'request_id': 'inspection', 'purpose': 'agent'})
                result = self.diagnostics.summary(identity['session_id'], identity['turn_id'])
            except (KeyError, ValueError, IndexError):
                handler.send_error(400, 'Choose a diagnostics session and turn')
                return
            encoded = json.dumps(result, allow_nan=False, separators=(',', ':')).encode()
            handler.send_response(200)
            handler.send_header('Content-Type', 'application/json')
            handler.send_header('Cache-Control', 'no-store')
            handler.send_header('Content-Length', str(len(encoded)))
            handler.end_headers()
            handler.wfile.write(encoded)
            return
        body, payload = None, None
        identity = None
        if handler.command == "POST":
            if handler.headers.get_content_type() != "application/json":
                handler.send_error(415, "application/json is required")
                return
            try:
                lengths = handler.headers.get_all("Content-Length", [])
                if len(lengths) != 1:
                    raise ValueError("Exactly one Content-Length is required")
                size = int(lengths[0])
                if not 0 < size <= MAX_REQUEST_BYTES:
                    raise ValueError("Provider request size is invalid")
                body = handler.rfile.read(size)
                if len(body) != size:
                    raise ValueError("Provider request body ended early")
                payload = json.loads(body)
                if not isinstance(payload, dict):
                    raise ValueError("Provider request must be an object")
                if self.diagnostics is not None:
                    metadata_present = '_qode_diagnostics' in payload
                    identity = diagnostic_context(payload.pop('_qode_diagnostics', None))
                    # Transport metadata is private to this relay. It must never
                    # reach a model, be retained in history, or change tools.
                    if metadata_present and self.transform is None and self.prepare_request is None:
                        body = json.dumps(payload, separators=(',', ':')).encode()
                if self.transform:
                    payload = self.transform(payload)
                    if self.prepare_request is None:
                        body = json.dumps(payload, separators=(",", ":")).encode()
            except (ValueError, TypeError, UnicodeError) as exc:
                handler.send_error(400, str(exc))
                return
        with ExitStack() as scope:
            try:
                if self.request_context:
                    scope.enter_context(self.request_context(payload or {}))
                if payload is not None and self.prepare_request:
                    payload = self.prepare_request(payload)
                    body = json.dumps(payload, separators=(",", ":")).encode()
                if payload is not None and self.before_request:
                    self.before_request(payload)
                model_catalog = (self.models_response() if handler.command == 'GET'
                                 and target.path == '/v1/models' and self.models_response else None)
            except (ValueError, RuntimeError) as exc:
                handler.send_error(getattr(exc, "status_code", 400), str(exc))
                return
            if self._closed.is_set() or handler.client_disconnected():
                return
            if handler.command == "GET" and target.path == "/v1/models" and self.models_response:
                body = json.dumps(model_catalog).encode()
                handler.send_response(200)
                handler.send_header("Content-Type", "application/json")
                handler.send_header("Content-Length", str(len(body)))
                handler.end_headers()
                handler.wfile.write(body)
                return
            self._forward(handler, payload, body, identity)

    def _forward(self, handler, payload, body, identity=None):
        connection_class = http.client.HTTPSConnection if self.upstream.scheme == "https" else http.client.HTTPConnection
        connection = connection_class(self.upstream.hostname, self.upstream.port, timeout=CONNECT_TIMEOUT_SECONDS)
        with self._lock:
            self._connections.add(connection)
        done, aborted = threading.Event(), threading.Event()

        def watch():
            while not done.wait(0.05):
                if self._closed.is_set() or handler.client_disconnected():
                    aborted.set()
                    self._disconnect(connection)
                    return

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        reservation = None
        observation = None
        status = None
        confirmed, headers_sent, submitted = False, False, False
        reader_owns_connection = False
        choices = payload.get('n', 1) if payload and urlsplit(handler.path).path == '/v1/chat/completions' else None
        completion = _Completion(observation.event if observation is not None else None,
                                 chat_choices=choices if type(choices) is int and 0 < choices <= 128 else None)
        try:
            if payload is not None and (self.observer is not None or self.diagnostics is not None):
                observations = []
                if self.observer is not None:
                    observations.append(self.observer.start(payload))
                if self.diagnostics is not None:
                    observations.append(self.diagnostics.start(payload, context=identity))
                observation = _Observations(observations)
                completion.observe = observation.event
            connection.connect()
            connection._local_harness_socket = connection.sock
            if self._closed.is_set() or aborted.is_set():
                return
            connection.sock.settimeout(None)  # No total generation or prefill deadline.
            headers = {name: handler.headers[name] for name in PROTOCOL_HEADERS if handler.headers.get(name)}
            if body is not None:
                headers["Content-Type"] = "application/json"
            headers.update(self.upstream_headers)
            if payload is not None and self.reservation_factory:
                reservation = self.reservation_factory(payload).begin()
            submitted = True
            connection.request(handler.command, handler.path, body=body, headers=headers)
            response = connection.getresponse()
            status = response.status
            if 300 <= response.status < 400:
                confirmed = True  # A redirect response is a rejected local request.
                handler.send_error(502, "Local model redirects are disabled")
                return
            handler.send_response(response.status)
            for name in RESPONSE_HEADERS:
                if response.getheader(name) is not None:
                    handler.send_header(name, response.getheader(name))
            handler.send_header("Connection", "close")
            handler.end_headers()
            headers_sent = True
            is_sse = response.getheader("Content-Type", "").split(";", 1)[0] == "text/event-stream"
            reader_owns_connection = True
            completed = self._stream(handler, response, connection, done, is_sse, observation, completion)
            confirmed = completed or (not is_sse and response.status >= 400)
        except (OSError, http.client.HTTPException, ValueError) as exc:
            if not headers_sent and not aborted.is_set() and not self._closed.is_set():
                try:
                    handler.send_error(502, "Local model endpoint unavailable: " + str(exc)[:160])
                except OSError:
                    pass
        finally:
            done.set()
            self._disconnect(connection)
            watcher.join(timeout=1)
            if not reader_owns_connection:
                connection.close()
            with self._lock:
                self._connections.discard(connection)
            if reservation:
                # A downstream disconnect cannot undo an upstream terminal event.
                if confirmed or completion.complete and completion.cleanup_complete:
                    reservation.complete()
                else:
                    reservation.unknown("The model request ended without a confirmed final response. Check LM Studio before recovery.")
            if observation is not None:
                observation.finish(status, confirmed or completion.complete and completion.cleanup_complete or not submitted)

    def _stream(self, handler, response, connection, done, is_sse, observation=None, completion=None):
        events = queue.Queue(maxsize=1)
        completion = completion or _Completion(observation.event if observation is not None else None)
        total = 0
        json_parts = []

        def put(value):
            while not done.is_set():
                try:
                    events.put(value, timeout=0.1)
                    return
                except queue.Full:
                    pass

        def read():
            pending = b""
            try:
                while not done.is_set():
                    chunk = response.read1(65536)
                    if not chunk:
                        if pending:
                            put(pending)
                        break
                    if is_sse and self.keepalive is not None:
                        # Keepalives can only be inserted between complete events.
                        pending += chunk
                        while match := re.search(br"\r?\n\r?\n", pending):
                            put(pending[:match.end()])
                            pending = pending[match.end():]
                        if len(pending) > MAX_EVENT_BYTES:
                            raise OSError("Provider event exceeded its limit")
                    else:
                        put(chunk)
            except (OSError, http.client.HTTPException) as exc:
                put(exc)
            finally:
                # HTTPResponse owns a buffered reader. Only its reading thread
                # may close it; another thread closing it can corrupt chunk cleanup.
                connection.close()
                put(None)

        reader = threading.Thread(target=read, daemon=True)
        try:
            reader.start()
        except RuntimeError:
            connection.close()
            raise
        try:
            while not done.is_set():
                try:
                    chunk = events.get(timeout=self.keepalive_seconds if self.keepalive is not None and is_sse else 0.1)
                except queue.Empty:
                    if self._closed.is_set():
                        break
                    if self.keepalive is not None and is_sse:
                        handler.wfile.write(self.keepalive)
                        handler.wfile.flush()
                    continue
                if chunk is None:
                    break
                if isinstance(chunk, Exception):
                    raise chunk
                total += len(chunk)
                if is_sse:
                    completion.feed(chunk)
                elif total <= MAX_REQUEST_BYTES:
                    json_parts.append(chunk)
                else:
                    raise OSError("Provider response exceeded its limit")
                handler.wfile.write(chunk)
                handler.wfile.flush()
            if is_sse:
                return completion.complete
            length = response.getheader("Content-Length")
            if length is not None and total != int(length):
                return False
            try:
                value = json.loads(b"".join(json_parts))
            except (ValueError, UnicodeError):
                return False
            if observation is not None:
                observation.event(value)
            return True
        finally:
            done.set()
            self._disconnect(connection)
            reader.join(timeout=5)
            if reader.is_alive():
                raise OSError("Provider reader did not finish cleanup")
            completion.cleanup_complete = True

    @staticmethod
    def _disconnect(connection):
        # Shutdown interrupts blocking reads without closing HTTPResponse.fp.
        # The request owner (or its reader) performs the final close.
        active_socket = connection.sock or getattr(connection, "_local_harness_socket", None)
        if active_socket:
            try:
                active_socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def close(self):
        self._closed.set()
        self._server.shutdown()
        with self._lock:
            connections, clients = list(self._connections), list(self._clients)
        for connection in connections:
            self._disconnect(connection)
        for client in clients:
            try:
                client.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self._server.server_close()
        self._thread.join(timeout=1)
        with self._condition:
            if not self._condition.wait_for(lambda: not self._handlers, timeout=CLEANUP_TIMEOUT_SECONDS):
                raise OSError("Local relay request cleanup is still pending")
