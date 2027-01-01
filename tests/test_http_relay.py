"""Exercise real HTTP forwarding, stream framing, and uncertain cleanup."""

from contextlib import closing
import http.client
import hashlib
import hmac
import http.server
import json
from dataclasses import replace
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from urllib.parse import urlsplit
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.model_operations import ModelOperations
from local_harness.models import ModelManager
from test_models import Backend, FakeAdapter, healthy_host, instance, model
from local_harness.coordination import ModelAccessBusy, model_access
from local_harness.model_relay import ModelRelay as ExternalModelRelay
from local_harness.inference_state import InferenceUnresolved, reconcile_inference

INFERENCE_ROUTES = ('/v1/responses', '/v1/chat/completions', '/v1/messages')


class ExternalRelayTests(unittest.TestCase):
    def setUp(self):
        self.received = []
        self.release = threading.Event()
        self.entered = threading.Event()
        self.mode = "success"
        owner = self
        class Provider(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self, *args):
                pass
            def do_GET(self):
                self.do_POST()
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                owner.received.append((self.path, body, dict(self.headers)))
                owner.entered.set()
                if owner.mode == "prefill":
                    owner.release.wait(5)
                self.close_connection = True
                if owner.mode == "error":
                    self.send_response(429)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Retry-After", "12")
                    self.end_headers()
                    self.wfile.write(b'{"error":{"type":"capacity","message":"busy"}}')
                    return
                if self.command == "GET":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(b'{"data":[{"id":"instance"}]}')
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                if owner.mode == 'chunked-hang':
                    self.send_header('Transfer-Encoding', 'chunked')
                self.end_headers()
                if owner.mode == 'finish-reason':
                    data = b'data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\n'
                    self.wfile.write(data); self.wfile.flush()
                    owner.release.wait(5)
                    return
                if owner.mode == 'chunked-hang':
                    data = b'data: {"delta":"partial"}\n\n'
                    self.wfile.write(f'{len(data):x}\r\n'.encode() + data + b'\r\n')
                    self.wfile.flush()
                    owner.release.wait(5)
                    return  # Deliberately omit the final chunk.
                if owner.mode == "hang":
                    self.wfile.write(b'data: {"delta":"partial"}\n\n')
                    self.wfile.flush()
                    owner.release.wait(5)
                    return
                endings = {"/v1/messages": b'event: message_stop\r\ndata: {"type":"message_stop"}\r\n\r\n',
                           "/v1/chat/completions": b'data: [DONE]\n\n',
                           "/v1/responses": b'data: {"type":"response.completed"}\n\n'}
                data = b': vendor heartbeat\r\n\r\ndata: {"content":"split"}\n\n' + endings[urlsplit(self.path).path]
                for index in range(0, len(data), 3):
                    try:
                        self.wfile.write(data[index:index + 3])
                        self.wfile.flush()
                    except OSError:
                        break
        self.provider = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Provider)
        self.thread = threading.Thread(target=self.provider.serve_forever, daemon=True)
        self.thread.start()
        self.temporary = tempfile.TemporaryDirectory()
        self.config = RuntimeConfig(state_dir=self.temporary.name, model="instance",
                                    endpoint=f"http://127.0.0.1:{self.provider.server_port}/v1")
        self.backend = Backend([model("download", loaded_instances=[instance("instance")]),
                                model("second"),
                                model("unloaded"), model("embedding", type="embedding")])
        self.adapter = FakeAdapter(self.backend)
        self.models = ModelManager(self.config, self.backend, self.adapter)
        self.relay = ExternalModelRelay(self.config, models=self.models)

    def tearDown(self):
        self.release.set()
        self.relay.close()
        self.provider.shutdown()
        self.provider.server_close()
        self.thread.join(2)
        self.temporary.cleanup()

    def request(self, path, body=None, headers=None):
        port = int(self.relay.endpoint.split(":")[2].split("/")[0])
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        connection.request("GET" if body is None else "POST", path, body=body,
                           headers={"Content-Type": "application/json", **(headers or {})})
        response = connection.getresponse()
        result = response.status, response.read(), dict(response.getheaders())
        connection.close()
        return result

    def bound_body(self, **payload):
        """Capture the current binding when assembling a turn, before dispatch."""
        binding = self.relay.live_models()['_qode_model_binding']
        return json.dumps({'model': 'instance', **payload, '_qode_model_binding': binding}).encode()

    def test_messages_query_is_preserved_and_cannot_change_upstream(self):
        body = self.bound_body(messages=[])
        status, data, _ = self.request("/v1/messages?beta=true", body)
        self.assertEqual(status, 200)
        self.assertIn(b'message_stop', data)
        self.assertEqual(self.received[0][0], '/v1/messages?beta=true')
        self.assertEqual(json.loads(self.received[0][1]), {'model': 'instance', 'messages': [],
            'max_tokens': self.config.max_output_tokens, 'temperature': self.config.temperature})
        for path in ("http://example.invalid/v1/messages?beta=true", "/other?route=/v1/messages",
                     "/v1/messages#fragment"):
            self.assertEqual(self.request(path, body)[0], 404)
        self.assertEqual(len(self.received), 1)

    def test_protocol_payloads_headers_streams_and_errors_are_preserved(self):
        for path in INFERENCE_ROUTES:
            with self.subTest(path=path):
                payload = {'model': 'instance', 'messages': [{'role': 'user', 'content': 'hi'}], 'stream': True,
                           'vendor_field': 42, 'tools': [{'type': 'function', 'function': {'name': 'fixture'}}]}
                body = self.bound_body(**payload)
                status, stream, _ = self.request(path, body, {"Authorization": "Bearer cloud-secret", "X-Api-Key": "cloud-key",
                    "Anthropic-Version": "2023-06-01", "Anthropic-Beta": "test-beta"})
                self.assertEqual(status, 200)
                forwarded = self.received[-1]
                self.assertEqual(forwarded[0], path)
                self.assertEqual(json.loads(forwarded[1]), {**payload,
                    'max_tokens': self.config.max_output_tokens, 'temperature': self.config.temperature})
                self.assertNotIn("Authorization", forwarded[2])
                self.assertNotIn("X-Api-Key", forwarded[2])
                self.assertEqual(forwarded[2]["Anthropic-Version"], "2023-06-01")
                self.assertEqual(forwarded[2]["Anthropic-Beta"], "test-beta")
                self.assertTrue(stream.startswith(b': vendor heartbeat\r\n\r\ndata: {"content":"split"}\n\n'))
        catalog = json.loads(self.request("/v1/models")[1])
        self.assertEqual([m["id"] for m in catalog["data"]], ["instance"])
        self.assertEqual(len(catalog['qode']['models']), 3)
        self.assertTrue(all(m["name"] for m in catalog["data"]))
        self.mode = "error"
        status, body, headers = self.request("/v1/messages", self.bound_body())
        self.assertEqual(status, 429)
        self.assertIn(b'"capacity"', body)
        self.assertEqual(headers["Retry-After"], "12")
        self.assertEqual(list((Path(self.config.state_dir) / "inference-requests").glob("*.json")), [])

    def test_silent_prefill_holds_access_and_idle_listener_holds_none(self):
        connect_timeout = patch("local_harness.http_relay.CONNECT_TIMEOUT_SECONDS", .05)
        connect_timeout.start()
        self.addCleanup(connect_timeout.stop)
        with model_access(self.config.state_dir, exclusive=True):
            pass
        self.mode = "prefill"
        results = []
        body = self.bound_body()
        client = threading.Thread(target=lambda: results.append(self.request("/v1/responses", body)))
        client.start()
        try:
            self.assertTrue(self.entered.wait(2))
            with self.assertRaises(ModelAccessBusy):
                with model_access(self.config.state_dir, exclusive=True):
                    pass
            time.sleep(.15)
            self.assertTrue(client.is_alive())
            self.release.set()
            client.join(3)
            self.assertEqual(results[0][0], 200)
            deadline = time.monotonic() + 2
            while self.relay._handlers and time.monotonic() < deadline:
                time.sleep(.01)
            with model_access(self.config.state_dir, exclusive=True):
                pass
        finally:
            self.release.set()
            client.join(5)

    def test_disconnect_and_shutdown_keep_unknown_reservation_and_finish_workers(self):
        self.mode = "hang"
        port = int(self.relay.endpoint.split(":")[2].split("/")[0])
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        connection.request("POST", "/v1/chat/completions", body=self.bound_body(stream=True),
                           headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        self.assertTrue(self.entered.wait(2))
        response.close()
        connection.close()
        self.relay.close()
        self.assertEqual(self.relay._handlers, set())
        with self.assertRaises(InferenceUnresolved):
            with model_access(self.config.state_dir, exclusive=True):
                pass
        with model_access(self.config.state_dir, exclusive=True, inference_recovery=True):
            records = reconcile_inference(self.config.state_dir)
            self.assertEqual(records[0]["phase"], "unknown")
            reconcile_inference(self.config.state_dir, confirm_stopped=True)

    def test_client_exit_after_finish_reason_does_not_leave_unresolved_record(self):
        self.mode = 'finish-reason'
        port = int(self.relay.endpoint.split(':')[2].split('/')[0])
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
        connection.request('POST', '/v1/chat/completions', self.bound_body(stream=True),
                           {'Content-Type':'application/json'})
        response = connection.getresponse()
        self.assertIn(b'finish_reason', response.fp.readline())
        response.close(); connection.close()
        self.relay.close()
        self.assertEqual(list((Path(self.config.state_dir)/'inference-requests').glob('*.json')), [])

    def test_completion_survives_downstream_write_failure(self):
        import socketserver
        from local_harness.http_relay import _Completion
        original, feed = socketserver._SocketWriter.write, _Completion.feed
        terminal = threading.Event()
        def observed(observer, chunk):
            feed(observer, chunk)
            if observer.complete: terminal.set()
        def write(writer, value):
            if terminal.is_set():
                raise BrokenPipeError('Fixture client already closed')
            return original(writer, value)
        with patch('socketserver._SocketWriter.write', write), patch.object(_Completion, 'feed', observed):
            self.request('/v1/responses', self.bound_body())
            self.relay.close()
        self.assertEqual(list((Path(self.config.state_dir)/'inference-requests').glob('*.json')), [])

    def test_chunked_cancel_closes_response_only_after_its_reader_stops(self):
        self.mode = 'chunked-hang'
        reading, hold_reader = threading.Event(), threading.Event()
        errors, wrong_closes = [], []
        read1, close = http.client.HTTPResponse.read1, http.client.HTTPResponse.close
        reader_threads = {}

        def tracked_read(response, size):
            if not response.chunked:
                return read1(response, size)
            reader_threads[response] = threading.get_ident()
            try:
                value = read1(response, size)
                if not value:
                    reading.set()
                    hold_reader.wait(2)
                return value
            except (OSError, http.client.HTTPException):
                reading.set()
                hold_reader.wait(2)
                raise
            finally:
                reader_threads.pop(response, None)

        def tracked_close(response):
            if response in reader_threads and reader_threads[response] != threading.get_ident():
                wrong_closes.append(threading.current_thread().name)
            return close(response)

        port = urlsplit(self.relay.endpoint).port
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        with patch.object(http.client.HTTPResponse, 'read1', tracked_read), patch.object(
                http.client.HTTPResponse, 'close', tracked_close), patch.object(threading, 'excepthook', errors.append):
            connection.request('POST', '/v1/chat/completions', body=self.bound_body(stream=True),
                               headers={'Content-Type': 'application/json'})
            response = connection.getresponse()
            self.assertIn(b'partial', response.read1(65536))
            # Relay shutdown interrupts a read of the missing final HTTP chunk.
            cleanup = threading.Thread(target=self.relay.close)
            cleanup.start()
            try:
                self.assertTrue(reading.wait(3))
            finally:
                hold_reader.set()
                cleanup.join(5)
                response.close()
                connection.close()
            self.assertFalse(cleanup.is_alive())
            self.assertEqual(errors, [])
            self.assertEqual(wrong_closes, [])
            self.assertEqual(self.relay._handlers, set())
        with model_access(self.config.state_dir, exclusive=True, inference_recovery=True):
            self.assertEqual(reconcile_inference(self.config.state_dir)[0]['phase'], 'unknown')

    def test_changed_shared_model_routes_exactly_and_reserves_its_own_identity(self):
        self.backend.models[0]['loaded_instances'] = []
        self.backend.models[1]['loaded_instances'] = [instance('second-instance')]
        self.mode = "hang"
        results = []
        body = self.bound_body(model='second-instance', stream=True)
        client = threading.Thread(target=lambda: results.append(self.request("/v1/chat/completions", body)))
        client.start()
        try:
            self.assertTrue(self.entered.wait(2))
            from local_harness.inference_state import _records
            self.assertEqual(_records(self.config.state_dir)[0]["model"], "second-instance")
            self.assertEqual(json.loads(self.received[0][1])["model"], "second-instance")
        finally:
            self.release.set()
            client.join(5)

    def test_existing_relay_blocks_unverified_load_until_recovery(self):
        self.models.probe = healthy_host
        self.adapter.loaded_context = 8192
        operations = ModelOperations(self.models)
        self.addCleanup(operations.close)
        operations.start('second')
        operations._thread.join(3)
        self.assertFalse(operations._thread.is_alive())
        job = operations.snapshot()
        self.assertEqual(job['phase'], 'failed', job)
        self.assertTrue(job['owned_loaded'])

        body = json.dumps({'model': job['identifier'], 'max_tokens': 128}).encode()
        self.assertEqual(self.request('/v1/chat/completions', body)[0], 409)
        loaded = self.backend.models[1]['loaded_instances'][0]
        loaded['config']['context_length'] = self.config.context_tokens
        self.assertEqual(self.request('/v1/chat/completions', body)[0], 409)
        self.assertEqual(self.received, [])
        self.assertEqual(list((Path(self.config.state_dir) / 'inference-requests').glob('*.json')), [])

        self.assertEqual(operations.reconcile(job['id'])['phase'], 'succeeded')
        body = self.bound_body(model=job['identifier'], max_tokens=128)
        self.assertEqual(self.request('/v1/chat/completions', body)[0], 200)
        self.assertEqual(len(self.received), 1)
        self.assertEqual(json.loads(self.received[0][1])['model'], job['identifier'])

    def test_unloaded_or_multiple_instances_never_reach_provider(self):
        body = self.bound_body()
        self.assertEqual(self.request("/v1/messages", self.bound_body(model="unloaded"))[0], 409)
        # Multiple externally loaded instances never choose an arbitrary target.
        self.backend.models[2]["loaded_instances"] = [instance("new-instance")]
        self.assertEqual(self.request("/v1/messages", body)[0], 409)
        self.backend.models[0]["loaded_instances"] = []
        self.backend.models[2]["loaded_instances"] = []
        self.assertEqual(self.request("/v1/messages", body)[0], 409)
        self.assertEqual(self.received, [])
        self.assertTrue(all(action == 'snapshot' for action, _ in self.adapter.calls))

    def assert_rejected_on_all_routes(self, body, expected):
        with patch.object(self.relay, 'reservation_factory', wraps=self.relay.reservation_factory) as reserve:
            for path in INFERENCE_ROUTES:
                with self.subTest(path=path):
                    self.assertEqual(self.request(path, body)[0], expected)
            reserve.assert_not_called()
        self.assertEqual(self.relay.diagnostics.snapshot()['requests'], [])
        self.assertEqual(self.received, [])

    def test_missing_or_malformed_binding_never_reaches_inference(self):
        self.assert_rejected_on_all_routes(b'{"model":"instance"}', 400)
        for binding in (None, True, {}, '', 'a' * 63, 'X' * 64, 'a' * 65):
            with self.subTest(binding=binding):
                body = json.dumps({'model': 'instance', '_qode_model_binding': binding}).encode()
                self.assert_rejected_on_all_routes(body, 400)

    def test_reassigned_name_with_one_loaded_model_rejects_old_turn_on_every_route(self):
        for aliases in ({}, {'second': 'download'}):
            with self.subTest(aliases=aliases):
                self.relay.config = replace(self.config, model_aliases=aliases)
                self.backend.models[0]['loaded_instances'] = [instance('instance')]
                self.backend.models[1]['loaded_instances'] = []
                body = self.bound_body(messages=[])
                # Only the native key changes. The alias can even preserve the canonical key.
                self.backend.models[0]['loaded_instances'] = []
                self.backend.models[1]['loaded_instances'] = [instance('instance')]
                self.assert_rejected_on_all_routes(body, 409)

    def test_same_key_and_name_with_new_reference_or_context_rejects_old_turn(self):
        loaded = self.backend.models[0]['loaded_instances'][0]
        body = self.bound_body()
        loaded['reference'] = 'reloaded'
        self.assert_rejected_on_all_routes(body, 409)
        body = self.bound_body()
        loaded['config']['context_length'] = 8192
        self.assert_rejected_on_all_routes(body, 409)

    def test_overlapping_turns_keep_their_own_binding_after_a_model_refresh(self):
        stale = self.bound_body(messages=[{'role': 'user', 'content': 'old turn'}])
        self.backend.models[0]['loaded_instances'][0]['reference'] = 'reloaded'
        current = json.loads(self.request('/v1/models')[1])
        fresh = json.dumps({'model': current['qode']['model']['id'], 'messages': [],
                            '_qode_model_binding': current['_qode_model_binding']}).encode()
        self.mode = 'prefill'
        results = []
        client = threading.Thread(target=lambda: results.append(self.request('/v1/chat/completions', fresh)))
        client.start()
        try:
            self.assertTrue(self.entered.wait(2))
            with patch.object(self.relay, 'reservation_factory', wraps=self.relay.reservation_factory) as reserve:
                self.assertEqual(self.request('/v1/chat/completions', stale)[0], 409)
                reserve.assert_not_called()
            self.assertEqual(len(self.relay.diagnostics.snapshot()['requests']), 1)
            self.assertEqual(len(self.received), 1)
            self.assertEqual(json.loads(self.received[0][1])['messages'], [])
        finally:
            self.release.set()
            client.join(5)
        self.assertEqual(results[0][0], 200)

    def test_wrong_model_and_browser_origin_never_reach_provider(self):
        self.assertEqual(self.request("/v1/messages", self.bound_body(model="other"))[0], 409)
        body = self.bound_body()
        self.assertEqual(self.request("/v1/messages", body, {"Origin": "https://foreign.example"})[0], 403)
        self.assertEqual(self.request("/v1/unknown", body)[0], 404)
        self.assertEqual(self.received, [])

    def test_reassigned_alias_between_inventory_and_readiness_is_rejected(self):
        body = self.bound_body()
        original = self.adapter.call
        def reassigned(action, **kwargs):
            self.backend.models[0]['loaded_instances'] = []
            self.backend.models[1]['loaded_instances'] = [instance('instance')]
            return original(action, **kwargs)
        with patch.object(self.adapter, 'call', side_effect=reassigned):
            status, error, _ = self.request('/v1/messages', body)
        self.assertEqual(status, 409)
        self.assertIn(b'shared model changed', error)
        self.assertEqual(self.received, [])

    def test_explicit_thread_sampling_and_output_are_preserved_across_default_changes(self):
        self.relay.config = replace(self.config, context_tokens=131072, max_output_tokens=512,
                                    temperature=.2, model_load_options={'gpu': {'ratio': .9}})
        for temperature, maximum in ((.8, 8192), (.1, 1024)):
            body = {'model': 'instance', 'temperature': temperature, 'max_tokens': maximum}
            self.assertEqual(self.request('/v1/chat/completions', self.bound_body(**body))[0], 200)
            self.assertEqual(json.loads(self.received[-1][1]), body)
        self.assertEqual(json.loads(self.request('/v1/models')[1])['data'][0]['contextWindow'], 32768)
        for field in ('max_output_tokens', 'max_completion_tokens'):
            body = {'model': 'instance', field: 256, 'temperature': .4}
            self.assertEqual(self.request('/v1/responses', self.bound_body(**body))[0], 200)
            self.assertEqual(json.loads(self.received[-1][1]), body)

    def test_invalid_thread_sampling_output_and_capacity_fail_before_inference(self):
        for settings in ({'temperature': float('nan')}, {'temperature': float('inf')}, {'temperature': True},
                         {'temperature': 3}, {'max_tokens': True}, {'max_tokens': 0}, {'max_tokens': 16385},
                         {'max_output_tokens': -1}, {'max_tokens': 1, 'max_output_tokens': 2}):
            with self.subTest(settings=settings):
                self.assertEqual(self.request('/v1/chat/completions', self.bound_body(**settings))[0], 400)
        self.backend.models[0]['loaded_instances'][0]['config']['context_length'] = 4096
        self.assertEqual(self.request('/v1/chat/completions', self.bound_body(max_tokens=4096))[0], 400)
        self.assertEqual(self.received, [])
        self.assertEqual(list((Path(self.config.state_dir) / 'inference-requests').glob('*.json')), [])

    def test_large_compaction_reservation_is_authenticated_scoped_and_one_use(self):
        maximum, window, inputs = 20000, 32768, 12768
        def signed(window=window, inputs=inputs, nonce='1' * 32):
            request = json.dumps({'model': 'instance', 'max_tokens': maximum, 'stream': True,
                                  'messages': [{'role': 'user', 'content': 'Native summary fixture'}]})
            msg = '\n'.join(map(str, ('instance', window, inputs, nonce, request)))
            proof = hmac.new(self.relay.compaction.key, msg.encode(), hashlib.sha256).hexdigest()
            return dict(context_tokens=window, estimated_input_tokens=inputs, nonce=nonce, request=request, proof=proof)
        def post(**extras):
            body = dict(model='instance', max_tokens=maximum, temperature=.1)
            body.update(extras)
            return self.request('/v1/chat/completions', self.bound_body(**body))[0]
        valid = signed()
        for invalid in ({}, {**valid, 'proof': '0' * 64}, {**valid, 'estimated_input_tokens': 3},
                        {**valid, 'request': valid['request'].replace('Native summary fixture', 'other prompt')},
                        signed(window=65536, inputs=45536), signed(inputs=12767)):
            with self.subTest(invalid=invalid):
                self.assertEqual(post(_qode_compaction=invalid), 400)
        self.assertEqual(post(), 400)
        self.assertEqual(self.received, [])
        self.assertEqual(post(_qode_compaction=valid), 200)
        forwarded = json.loads(self.received[-1][1])
        self.assertEqual(forwarded['max_tokens'], maximum)
        self.assertNotIn('_qode_compaction', forwarded)
        self.assertEqual(post(_qode_compaction=valid), 400)
        self.assertEqual(len(self.received), 1)

    def test_thinking_budget_rechecks_live_capability_and_room_for_answer(self):
        config = self.backend.models[0]['loaded_instances'][0]['config']
        body = {'model': 'instance', 'reasoning_effort': 'medium', 'max_tokens': 128,
                'thinking_budget_tokens': 64}

        def send(payload):
            return self.request('/v1/chat/completions', self.bound_body(**payload))[0]

        self.assertEqual(send(body), 400)
        config['reasoning_budget_message'] = ''
        for changes in ({'reasoning_effort': 'none'}, {'thinking_budget_tokens': 128},
                        {'thinking_budget_tokens': True}):
            self.assertEqual(send({**body, **changes}), 400)
        self.assertEqual(self.received, [])
        self.assertEqual(send(body), 200)
        self.assertEqual(json.loads(self.received[0][1])['thinking_budget_tokens'], 64)


if __name__ == "__main__":
    unittest.main()
