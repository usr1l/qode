"""Stop must prevent a schema compatibility retry from starting inference."""

import http.client
import http.server
import json
import threading
import unittest
from unittest.mock import patch
import urllib.request

from local_harness.relay import LocalResponsesAdapter


class RelayRetryCancellationTests(unittest.TestCase):
    def test_stop_before_or_during_retry_connection_prevents_second_post(self):
        for stage in ("schema_response", "retry_connected"):
            with self.subTest(stage=stage):
                self.exercise(stage)

    def exercise(self, stage):
        cancelled = threading.Event()
        requests = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                if len(requests) == 1:
                    if stage == "schema_response":
                        cancelled.set()
                    body = b'{"error":"Unsupported namespace tool type"}'
                    self.send_response(400)
                else:
                    body = b'{"output":[]}'
                    self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        relay = LocalResponsesAdapter(f"http://127.0.0.1:{server.server_port}/v1", cancel=cancelled)
        connect = http.client.HTTPConnection.connect
        upstream_connections = 0

        def connect_then_stop(connection):
            nonlocal upstream_connections
            connect(connection)
            if connection.port == server.server_port:
                upstream_connections += 1
                if stage == "retry_connected" and upstream_connections == 2:
                    cancelled.set()

        try:
            body = json.dumps({"input": [], "tools": [{"type": "namespace", "name": "mcp__qode_files",
                               "tools": [{"type": "function", "name": "read_file", "parameters": {}}]}]}).encode()
            request = urllib.request.Request(relay.endpoint + "/responses", data=body,
                                             headers={"Content-Type": "application/json"})
            with patch.object(http.client.HTTPConnection, "connect", connect_then_stop):
                with self.assertRaises(http.client.RemoteDisconnected):
                    urllib.request.urlopen(request, timeout=3)
            self.assertTrue(cancelled.is_set())
            self.assertEqual(len(requests), 1, "Cancelled retry must not submit a provider prediction")
            self.assertEqual(upstream_connections, 1 if stage == "schema_response" else 2)
        finally:
            relay.close()
            server.shutdown()
            server.server_close()
            thread.join(2)


if __name__ == "__main__":
    unittest.main()
