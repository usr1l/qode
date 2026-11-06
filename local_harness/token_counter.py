"""Opt-in read-only token counting; no generation, model loading or session state."""
from contextlib import contextmanager
import hmac
import json
import queue
import secrets
import threading
import time

from .coordination import model_access
from .http_relay import LocalHTTPRelay
from .model_transport import ModelAdapter

MAX_COUNT_BYTES = 4 * 1024 * 1024 - 256  # Leave space for adapter request metadata.


class TokenCounterRelay(LocalHTTPRelay):
    def __init__(self, config, *, adapter=None, timeout=10):
        self.config = config
        self.token = secrets.token_urlsafe(32)
        self.adapter = adapter if adapter is not None else ModelAdapter(config)
        self._count_lock = threading.Lock()
        self.timeout = timeout
        super().__init__(config.endpoint, routes={("POST", "/v1/token-count")},
                         request_context=self.count_access)

    @contextmanager
    def count_access(self, _payload):
        if not self._count_lock.acquire(blocking=False):
            raise ValueError('Token counter is busy; try again.')
        try:
            with model_access(self.config.state_dir):
                yield
        finally:
            self._count_lock.release()

    def _handle(self, handler):
        supplied = handler.headers.get('X-Qode-Token-Count', '').encode('utf-8')
        if not hmac.compare_digest(supplied, self.token.encode('ascii')):
            handler.send_error(403, 'Token counter authentication required')
            handler.close_connection = True
            return
        try:
            sizes = handler.headers.get_all('Content-Length', [])
            if len(sizes) != 1 or not 0 < int(sizes[0]) <= MAX_COUNT_BYTES:
                raise ValueError()
        except (TypeError, ValueError):
            handler.send_error(413, 'Token count request too large or missing length')
            handler.close_connection = True
            return
        super()._handle(handler)

    def _forward(self, handler, payload, _body):
        # Base relay validates route, origin, framing and JSON before this hook.
        if set(payload) != {'wire'} or not isinstance(payload['wire'], dict) \
                or not isinstance(payload['wire'].get('model'), str):
            handler.send_error(400, 'Expected a final wire request')
            return
        deadline = time.monotonic() + self.timeout
        cancelled = False
        try:
            identifier, result = self.adapter.begin('token_count', wire=payload['wire'])
            while True:
                try:
                    value = result.get(timeout=.05)
                    result.put(value)
                    response = self.adapter.finish(identifier, result, .1)
                    break
                except queue.Empty:
                    if self._closed.is_set() or handler.client_disconnected() or time.monotonic() >= deadline:
                        cancelled = True
                        self.adapter.call('cancel', operation_id=identifier, timeout=2)
                        response = self.adapter.finish(identifier, result, 2)
                        break
        except (RuntimeError, OSError):
            # This dedicated adapter owns only read-only SDK clients. Closing it
            # cannot interrupt inference or an unrelated model operation.
            self.adapter.close()
            response = {'status': 'unavailable', 'reason': 'SDK_ERROR'}
        if cancelled or self._closed.is_set() or handler.client_disconnected():
            if not handler.client_disconnected() and not self._closed.is_set():
                response = {'status': 'unavailable', 'reason': 'COUNT_TIMEOUT'}
            else:
                return
        body = json.dumps(response, separators=(',', ':')).encode()
        handler.send_response(200)
        handler.send_header('Content-Type', 'application/json')
        handler.send_header('Content-Length', str(len(body)))
        handler.send_header('Cache-Control', 'no-store')
        handler.end_headers()
        handler.wfile.write(body)

    def close(self):
        try:
            super().close()
        finally:
            self.adapter.close()
