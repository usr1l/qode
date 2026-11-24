"""One-launch authentication for native maintenance output reservations."""
import hashlib
import hmac
import json
import os
import secrets
from contextlib import contextmanager
from threading import Lock


class CompactionRelay:
    def __init__(self):
        self.key = secrets.token_bytes(32)
        self._used = set()
        self._lock = Lock()

    @contextmanager
    def channel(self):
        read_fd, write_fd = os.pipe()
        try:
            with os.fdopen(write_fd, 'wb') as sender:
                sender.write(self.key)
            yield read_fd
        finally:
            os.close(read_fd)

    def take(self, payload, physical_context):
        if '_qode_compaction' not in payload:
            return None
        record = payload.pop('_qode_compaction')
        if not isinstance(record, dict):
            raise ValueError('Invalid native compaction reservation')
        window, inputs = (record.get(k) for k in ('context_tokens', 'estimated_input_tokens'))
        nonce, proof, request = (record.get(k) for k in ('nonce', 'proof', 'request'))
        reservation = payload.get('max_tokens')
        if (type(window) is not int or type(inputs) is not int or not 0 < inputs < window <= physical_context
                or type(reservation) is not int or reservation != window - inputs
                or not isinstance(nonce, str) or len(nonce) != 32 or not isinstance(proof, str)
                or len(proof) != 64 or not proof.isascii() or not isinstance(request, str)):
            raise ValueError('Invalid native compaction reservation')
        text = '\n'.join(map(str, (payload.get('model'), window, inputs, nonce, request)))
        expected = hmac.new(self.key, text.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(proof, expected):
            raise ValueError('Unauthenticated native compaction reservation')
        body = json.loads(request)
        if (not isinstance(body, dict) or body.get('model') != payload.get('model')
                or body.get('max_tokens') != reservation or body.get('stream') is not True
                or not isinstance(body.get('messages'), list) or '_qode_compaction' in body):
            raise ValueError('Native compaction request does not match its reservation')
        with self._lock:
            if nonce in self._used:
                raise ValueError('Native compaction reservation already used')
            self._used.add(nonce)
        payload.clear()
        payload.update(body)
        return reservation
