"""Private read-only route authorization, size, cleanup and admission checks."""
import http.client
import json
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import time
import unittest
from local_harness.config import RuntimeConfig
from local_harness.coordination import model_access, ModelAccessBusy
from local_harness.token_counter import TokenCounterRelay, MAX_COUNT_BYTES

ROOT = Path(__file__).resolve().parents[1]


class CounterAdapter:
    def __init__(self):
        self.wires, self.results = [], []
        self.pending = queue.Queue()
        self.waiting = False
        self.began = threading.Event()
        self.closed = False
        self.cancelled = False

    def begin(self, action, **args):
        assert action == 'token_count'
        self.wires.append(json.loads(json.dumps(args['wire'])))
        self.began.set()
        if not self.waiting:
            result = self.results.pop(0) if self.results else {'status': 'counted', 'input_tokens': 100,
                'model': args['wire']['model'], 'context_tokens': 32768, 'template_sha256': 'a' * 64}
            self.pending.put({'result': result(args['wire']) if callable(result) else result})
        return 'count-1', self.pending

    def finish(self, _identifier, result, timeout):
        return result.get(timeout=timeout)['result']

    def call(self, action, **_args):
        assert action == 'cancel'
        self.cancelled = True
        self.pending.put({'result': {'status': 'cancelled'}})
        return {'requested': True}

    def close(self):
        self.closed = True


class TokenCounterTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.config = RuntimeConfig(state_dir=directory.name, endpoint='http://127.0.0.1:1234/v1')
        self.adapter = CounterAdapter()
        self.relay = TokenCounterRelay(self.config, adapter=self.adapter, timeout=.2)
        self.addCleanup(self.relay.close)

    def request(self, value=None, token=True, origin=None, raw=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.relay._server.server_port, timeout=3)
        body = raw if raw is not None else json.dumps(value or {'wire': {'model': 'loaded', 'messages': []}})
        headers = {'Content-Type': 'application/json'}
        if token: headers['X-Qode-Token-Count'] = self.relay.token if token is True else token
        if origin: headers['Origin'] = origin
        connection.request('POST', '/v1/token-count', body, headers)
        result = connection.getresponse(); data = result.read(); connection.close()
        return result.status, data

    def test_authorized_wire_and_released_lease(self):
        value = {'wire': {'model': 'loaded', 'messages': [{'role': 'user', 'content': 'private text'}]}}
        status, data = self.request(value)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data)['input_tokens'], 100)
        self.assertEqual(self.adapter.wires, [value['wire']])
        self.assertNotIn(b'private text', data)
        with model_access(self.config.state_dir, exclusive=True): pass

    def test_auth_origin_malformed_and_size_do_not_call_sdk(self):
        self.assertEqual(self.request(token=False)[0], 403)
        self.assertEqual(self.request(token='invalid-\u00e9')[0], 403)
        self.assertEqual(self.request(origin='https://elsewhere.test')[0], 403)
        self.assertEqual(self.request(raw='not json')[0], 400)
        self.assertEqual(self.request({'wire': [], 'extra': 1})[0], 400)
        connection = http.client.HTTPConnection('127.0.0.1', self.relay._server.server_port, timeout=3)
        connection.putrequest('POST', '/v1/token-count')
        connection.putheader('Content-Type', 'application/json')
        connection.putheader('Content-Length', str(MAX_COUNT_BYTES + 1))
        connection.putheader('X-Qode-Token-Count', self.relay.token)
        connection.endheaders()
        response = connection.getresponse()
        self.assertEqual(response.status, 413)
        response.read(); connection.close()
        self.assertEqual(self.adapter.wires, [])

    def test_cancelled_count_drains_before_releasing_lease(self):
        self.adapter.waiting = True
        response = []
        worker = threading.Thread(target=lambda: response.append(self.request()))
        worker.start()
        self.assertTrue(self.adapter.began.wait(1))
        with self.assertRaises(ModelAccessBusy):
            with model_access(self.config.state_dir, exclusive=True): pass
        worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertTrue(self.adapter.cancelled)
        self.assertEqual(json.loads(response[0][1])['reason'], 'COUNT_TIMEOUT')
        with model_access(self.config.state_dir, exclusive=True): pass

    def test_sdk_failure_has_explicit_fallback(self):
        self.adapter.results = [{'status': 'unavailable', 'reason': 'SDK_ERROR'}]
        self.assertEqual(json.loads(self.request()[1]), {'status': 'unavailable', 'reason': 'SDK_ERROR'})

    def test_count_and_guard_policy(self):
        subprocess.run(['node', str(ROOT / 'tests/test_token_count.mjs')], check=True, capture_output=True, timeout=10)

    def test_sdk_operation_cancellation_and_drain(self):
        subprocess.run(['node', str(ROOT / 'tests/test_token_count_service.mjs')],
                       check=True, capture_output=True, timeout=15)


if __name__ == '__main__': unittest.main()
