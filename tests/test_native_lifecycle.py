"""Exercise transport waits, partial interruption, and resume with real Codex."""

import http.server
import json
import os
from pathlib import Path
import select
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from local_harness import Runtime, RuntimeConfig
from local_harness.runtime import CancelledError


@unittest.skipUnless(os.environ.get("CODEX_NATIVE_TEST_EXECUTABLE"), "Requires native Codex")
class NativeLifecycleTests(unittest.TestCase):
    def test_native_reports_configured_256k_local_context(self):
        requests = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                item = {"id": "msg_fixture", "type": "message", "role": "assistant", "status": "completed",
                        "content": [{"type": "output_text", "text": "READY", "annotations": []}]}
                response = {"id": "resp_fixture", "object": "response", "status": "completed", "output": [item],
                            "usage": {"input_tokens": 200000, "output_tokens": 1, "total_tokens": 200001}}
                events = [{"type": "response.output_item.done", "output_index": 0, "item": item},
                          {"type": "response.completed", "response": response}]
                body = "".join("event: " + event["type"] + "\ndata: " + json.dumps(event) + "\n\n"
                               for event in events).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with tempfile.TemporaryDirectory() as directory:
                runtime = Runtime(RuntimeConfig(executable=os.environ["CODEX_NATIVE_TEST_EXECUTABLE"],
                    state_dir=directory, endpoint=f"http://127.0.0.1:{server.server_port}/v1",
                    context_tokens=262144, max_output_tokens=256))
                try:
                    result = runtime.chat("Return READY.")
                    self.assertEqual(result["text"], "READY")
                    self.assertEqual(result["usage"]["modelContextWindow"], 249036)
                    self.assertEqual(result["usage"]["total"]["inputTokens"], 200000)
                    self.assertEqual(len(requests), 1)
                finally:
                    runtime.close()
        finally:
            server.shutdown()
            server.server_close()
            worker.join(2)

    def test_native_compacts_at_the_output_reserved_threshold(self):
        requests = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                item = {"id": "msg_fixture", "type": "message", "role": "assistant", "status": "completed",
                        "content": [{"type": "output_text", "text": "ALDER-471", "annotations": []}]}
                # Above the 24,985 reserved-output threshold, below 31,129 usable tokens.
                count = 25000 if len(requests) == 1 else 50
                response = {"id": "resp_fixture", "object": "response", "status": "completed", "output": [item],
                            "usage": {"input_tokens": count, "output_tokens": 10, "total_tokens": count + 10}}
                events = [
                    {"type": "response.created", "response": dict(response, status="in_progress", output=[])},
                    {"type": "response.output_item.added", "output_index": 0, "item": item},
                    {"type": "response.output_item.done", "output_index": 0, "item": item},
                    {"type": "response.completed", "response": response},
                ]
                body = "".join("event: " + e["type"] + "\ndata: " + json.dumps(e) + "\n\n" for e in events).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with tempfile.TemporaryDirectory() as directory:
                runtime = Runtime(RuntimeConfig(executable=os.environ["CODEX_NATIVE_TEST_EXECUTABLE"],
                                                state_dir=directory, endpoint=f"http://127.0.0.1:{server.server_port}/v1"))
                first = runtime.chat("Remember ALDER-471.")
                second = runtime.chat("Continue.", session_id=first["session_id"])
                self.assertEqual(second["session_id"], first["session_id"])
                self.assertEqual(second["text"], "ALDER-471")
                self.assertEqual(len(requests), 3)
                self.assertIn("CONTEXT CHECKPOINT COMPACTION", json.dumps(requests[1]["input"][-1]))
                self.assertIn("ALDER-471", json.dumps(requests[2]["input"]))
                self.assertTrue(all(r["max_output_tokens"] == runtime.config.max_output_tokens for r in requests))
        finally:
            server.shutdown()
            server.server_close()
            worker.join(2)

    def test_silent_prefill_interruption_and_resume_with_output_budget(self):
        requests, errors = [], []
        received, disconnected = threading.Event(), threading.Event()

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append(request)
                # Slow headers must outlive the bounded connection establishment wait.
                time.sleep(0.2)
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.flush()

                def event(kind, **values):
                    body = ("event: " + kind + "\ndata: " + json.dumps({"type": kind, **values}) + "\n\n").encode()
                    # Split an event across delayed writes. Keepalives must never corrupt it.
                    self.wfile.write(body[:12])
                    self.wfile.flush()
                    time.sleep(0.1)
                    self.wfile.write(body[12:])
                    self.wfile.flush()

                response = {"id": "resp_fixture", "object": "response", "status": "in_progress", "output": []}
                event("response.created", response=response)
                # Native idle timer is 150 ms in this test. Provider stays silent longer.
                time.sleep(0.4)
                item = {"id": "msg_fixture", "type": "message", "role": "assistant", "status": "in_progress", "content": []}
                event("response.output_item.added", output_index=0, item=item)
                event("response.content_part.added", item_id=item["id"], output_index=0, content_index=0,
                      part={"type": "output_text", "text": "", "annotations": []})
                text = "Partial streamed text" if len(requests) == 1 else "CONTINUED"
                event("response.output_text.delta", item_id=item["id"], output_index=0, content_index=0, delta=text)
                if len(requests) == 1:
                    received.set()
                    deadline = time.monotonic() + 10
                    while time.monotonic() < deadline:
                        readable, _, _ = select.select([self.connection], [], [], 0.05)
                        if readable and not self.connection.recv(1, socket.MSG_PEEK):
                            disconnected.set()
                            return
                    return
                item.update(status="completed", content=[{"type": "output_text", "text": text, "annotations": []}])
                event("response.output_item.done", output_index=0, item=item)
                response.update(status="completed", output=[item], usage={"input_tokens": 100, "output_tokens": 10, "total_tokens": 110})
                event("response.completed", response=response)

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        serving = threading.Thread(target=server.serve_forever, daemon=True)
        serving.start()
        with tempfile.TemporaryDirectory() as directory, \
                patch("local_harness.http_relay.CONNECT_TIMEOUT_SECONDS", 0.1), \
                patch("local_harness.relay.KEEPALIVE_SECONDS", 0.025), \
                patch("local_harness.runtime.STREAM_IDLE_TIMEOUT_MS", 150):
            runtime = Runtime(RuntimeConfig(executable=os.environ["CODEX_NATIVE_TEST_EXECUTABLE"],
                                            state_dir=directory, endpoint=f"http://127.0.0.1:{server.server_port}/v1"))

            def turn():
                try:
                    runtime.chat("Remember LARCH-913 and write a long explanation")
                except Exception as exc:
                    errors.append(exc)

            worker = threading.Thread(target=turn, daemon=True)
            try:
                worker.start()
                self.assertTrue(received.wait(8), errors)
                time.sleep(0.15)  # Allow the native delta notification to reach the app.
                self.assertTrue(runtime.status()["busy"], errors)
                runtime.cancel()
                worker.join(4)
                self.assertFalse(worker.is_alive())
                self.assertIsInstance(errors[0], CancelledError)
                self.assertEqual(errors[0].interruption, "native")
                self.assertEqual(errors[0].partial_text, "Partial streamed text")
                self.assertTrue(disconnected.wait(2))
                from local_harness.coordination import model_access
                from local_harness.inference_state import reconcile_inference
                # The controlled provider confirms its request ended. A socket
                # close alone would require checking LM Studio before recovery.
                with model_access(directory, exclusive=True, inference_recovery=True):
                    self.assertTrue(reconcile_inference(directory))
                    reconcile_inference(directory, confirm_stopped=True)
                result = runtime.chat("continue", session_id=errors[0].session_id)
                self.assertEqual(result["text"], "CONTINUED")
                self.assertEqual(result["session_id"], errors[0].session_id)
                from local_harness.runtime import codex_context
                self.assertEqual(result["usage"]["modelContextWindow"], codex_context(runtime.config)[0])
                history = json.dumps(requests[1]["input"])
                self.assertIn("LARCH-913", history)
                self.assertIn("turn_aborted", history)
                # Native Codex retains the user turn, but not an unfinished message.
                self.assertNotIn("Partial streamed text", history)
                self.assertEqual(len(requests), 2)
                self.assertTrue(all(r["max_output_tokens"] == runtime.config.max_output_tokens for r in requests))
                self.assertIn("model_auto_compact_token_limit=24985", runtime._native_arguments())
                self.assertFalse((Path(directory) / "codex/config.toml").exists())
            finally:
                runtime.cancel()
                worker.join(6)
                server.shutdown()
                server.server_close()
                serving.join(2)
