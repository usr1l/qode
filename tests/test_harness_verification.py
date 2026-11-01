"""Verification probes and private evidence using controlled local model traffic."""

from contextlib import redirect_stdout
from dataclasses import replace
import http.client
import http.server
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

from local_harness.config import RuntimeConfig
from local_harness.harness_evidence import identity, read_evidence, save_evidence, verification_status
from local_harness.harness_probe import HarnessProbe
from local_harness.harness_verification import verify_harness
from local_harness.http_relay import LocalHTTPRelay, _Completion
from local_harness.model_observation import observe_requests


class HarnessProbeTests(unittest.TestCase):
    def test_fragmented_streams_across_all_three_protocols(self):
        for protocol in ("responses", "chat", "anthropic"):
            with self.subTest(protocol=protocol):
                probe = HarnessProbe()
                observation = probe.start({"input": probe.prompt})
                if protocol == "responses":
                    events = [{"type": "response.output_text.delta", "delta": probe.marker[:11]},
                              {"type": "response.output_text.delta", "delta": probe.marker[11:]},
                              {"type": "response.completed", "response": {"status": "completed", "output": []}}]
                elif protocol == "chat":
                    events = [{"choices": [{"delta": {"content": part}}]} for part in (probe.marker[:11], probe.marker[11:])]
                else:
                    events = [{"type": "content_block_delta", "delta": {"type": "text_delta", "text": part}}
                              for part in (probe.marker[:11], probe.marker[11:])]
                    events.append({"type": "message_stop"})
                body = b"".join(b"data: " + json.dumps(event).encode() + b"\n\n" for event in events)
                if protocol == "chat":
                    body += b"data: [DONE]\n\n"
                stream = _Completion(observation.event)
                for position in range(0, len(body), 7):
                    stream.feed(body[position:position + 7])
                observation.finish(200, stream.complete)
                self.assertEqual(probe.results()["capabilities"]["generation"], "passed")

    def test_generation_requires_confirmed_assistant_output_and_successful_exit(self):
        for status, complete, code, event in ((200, False, 0, None), (500, True, 0, None),
                                            (200, True, 1, None), (200, True, 0, "response.failed")):
            probe = HarnessProbe()
            observation = probe.start({"input": probe.prompt})
            observation.event({"type": "response.output_text.delta", "delta": probe.marker})
            if event:
                observation.event({"type": event})
            observation.finish(status, complete)
            self.assertEqual(probe.results(code)["status"], "failed")
        probe = HarnessProbe()
        observation = probe.start({"input": probe.prompt})
        observation.event({"output": [{"type": "function_call", "arguments": probe.marker}]})
        observation.finish(200, True)
        self.assertEqual(probe.results()["status"], "failed", "Echoes in tool arguments are not assistant replies")

    def test_tools_require_hidden_file_value_in_tool_result_and_assistant_reply(self):
        with tempfile.TemporaryDirectory() as directory:
            for protocol in ("responses", "chat", "anthropic"):
                probe = HarnessProbe(Path(directory) / "file.txt")
                self.assertNotIn(probe.secret, probe.prompt)
                if protocol == "responses":
                    payload = {"input": [{"type": "function_call_output", "output": probe.secret}]}
                elif protocol == "chat":
                    payload = {"messages": [{"role": "tool", "content": probe.secret}]}
                else:
                    payload = {"messages": [{"role": "user", "content": [{"type": "tool_result", "content": probe.secret}]}]}
                observation = probe.start(payload)
                observation.event({"choices": [{"message": {"content": probe.marker + " " + probe.secret}}]})
                observation.finish(200, True)
                self.assertEqual(probe.results()["capabilities"]["tools"], "passed")
            probe = HarnessProbe(Path(directory) / "file.txt")
            observation = probe.start({"input": probe.prompt})
            observation.text(probe.marker + probe.secret)
            observation.finish(200, True)
            self.assertEqual(probe.results()["capabilities"]["tools"], "failed", "Assistant-only echoes do not prove a tool round trip")

    def test_unknown_protocol_shapes_are_ignored_and_observation_is_scoped(self):
        probe = HarnessProbe()
        self.assertIsNone(probe.start({"messages": None, "input": "unrelated title"}))
        observation = probe.start({"input": probe.prompt})
        for event in ({"type": {}}, {"response": {"status": []}}, {"choices": None},
                      {"choices": [None]}, {"choices": [{"delta": "unexpected"}]},
                      {"output": None}, {"type": "content_block_delta", "delta": []}):
            observation.event(event)
        observation.finish(200, True)
        self.assertEqual(probe.results()["status"], "failed")


class EvidenceTests(unittest.TestCase):
    def test_evidence_is_private_atomic_and_invalidates_on_profile_model_version_or_adapter_change(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=str(Path(directory) / "state"), harnesses={"agent": {
                "executable": sys.executable, "env": {"PRIVATE_TOKEN": "do-not-persist"}}})
            row = {"name": "agent", "version": "v1", "executable": sys.executable}
            record = {"identity": identity(config, row), "status": "passed", "capabilities": {
                "generation": "passed", "tools": "not-tested", "images": "not-tested",
                "resume": "not-tested", "interruption": "not-tested"}}
            save_evidence(config, record)
            path = Path(config.state_dir) / "harness-verifications/agent.json"
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertNotIn("do-not-persist", path.read_text())
            self.assertIn("live probe passed", verification_status(config, row))
            for changed, other in ((replace(config, model="other"), row), (config, {**row, "version": "v2"}),
                                   (replace(config, harnesses={"agent": {"executable": sys.executable, "args": ["new"]}}), row)):
                self.assertIn("not tested for", verification_status(changed, other))
            with patch("local_harness.harness_evidence.ADAPTER_SOURCES", {"external": ("state.py",)}):
                self.assertIn("not tested for", verification_status(config, row))
            original = path.read_bytes()
            with patch("local_harness.state.os.replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    save_evidence(config, {**record, "status": "failed"})
            self.assertEqual(path.read_bytes(), original)
            path.write_text("broken")
            self.assertEqual(verification_status(config, row), "verification record unreadable")
            self.assertEqual(path.read_text(), "broken")


class VerificationCommandTests(unittest.TestCase):
    def test_external_probe_observes_real_relay_bytes_without_changing_them(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=str(Path(directory) / "state"), model="local",
                                   harnesses={"agent": {"executable": sys.executable}})

            def launch(selected, *, harness, prompt):
                marker = prompt.split(": ")[-1].rstrip(".")
                payload = {"model": selected.model, "input": prompt,
                           "tools": [{"type": "function", "name": "third_party_tool"}]}
                response = json.dumps({"output": [{"type": "message", "content": [{"type": "output_text", "text": marker}]}]}).encode()
                owner = self

                class Handler(http.server.BaseHTTPRequestHandler):
                    def log_message(self, *args):
                        pass

                    def do_POST(self):
                        body = self.rfile.read(int(self.headers["Content-Length"]))
                        owner.assertEqual(json.loads(body), payload)
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json")
                        self.send_header("Content-Length", str(len(response)))
                        self.end_headers()
                        self.wfile.write(response)

                server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                relay = LocalHTTPRelay(f"http://127.0.0.1:{server.server_port}/v1", routes={("POST", "/v1/responses")})
                try:
                    url = urlsplit(relay.endpoint)
                    client = http.client.HTTPConnection(url.hostname, url.port, timeout=5)
                    client.request("POST", "/v1/responses", json.dumps(payload), {"Content-Type": "application/json"})
                    result = client.getresponse()
                    self.assertEqual(result.read(), response)
                    client.close()
                finally:
                    relay.close()
                    server.shutdown()
                    server.server_close()
                    thread.join(2)
                return 0

            with redirect_stdout(io.StringIO()), patch("sys.stdin.isatty", return_value=True), \
                    patch("sys.stdout.isatty", return_value=True), \
                    patch("local_harness.harnesses.launch_selected", side_effect=launch):
                self.assertEqual(verify_harness(config, "agent"), 0)
            evidence = read_evidence(config, "agent")
            self.assertEqual(evidence["capabilities"]["generation"], "passed")
            self.assertEqual(evidence["capabilities"]["tools"], "not-tested")
            self.assertNotIn("QODE_VERIFY_", json.dumps(evidence))
            self.assertNotIn("third_party_tool", json.dumps(evidence))
            self.assertEqual(list(Path(config.state_dir).glob("*model*.json")), [])

    def test_exit_without_request_is_failed_and_builtin_tools_are_explicitly_unsupported(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=directory, harnesses={"agent": {"executable": sys.executable}})
            with redirect_stdout(io.StringIO()), patch("sys.stdin.isatty", return_value=True), \
                    patch("sys.stdout.isatty", return_value=True), \
                    patch("local_harness.harnesses.launch_selected", return_value=0):
                self.assertEqual(verify_harness(config, "agent"), 1)
            self.assertEqual(read_evidence(config, "agent")["status"], "failed")
            with self.assertRaisesRegex(ValueError, "no agent tools"):
                verify_harness(config, "qode", tools=True)

    def test_builtin_probe_uses_existing_chat_and_records_only_confirmed_completion(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=directory)
            def reply(prompt, **kwargs):
                return {"status": "complete", "content": prompt.split(": ")[-1].rstrip(".")}
            with patch("local_harness.basic_chat.BasicChat") as chat, redirect_stdout(io.StringIO()):
                chat.return_value.turn.side_effect = reply
                self.assertEqual(verify_harness(config, "qode"), 0)
                chat.return_value.close.assert_called_once()
            self.assertEqual(read_evidence(config, "qode")["capabilities"]["tools"], "not-tested")

    def test_interruption_and_startup_failure_are_recorded_without_sensitive_error_text(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=directory, harnesses={"agent": {"executable": sys.executable}})
            for failure, status in ((KeyboardInterrupt(), 130), (SystemExit(143), 143), (ValueError("private secret"), 1)):
                with redirect_stdout(io.StringIO()), patch("sys.stdin.isatty", return_value=True), \
                        patch("sys.stdout.isatty", return_value=True), \
                        patch("local_harness.harnesses.launch_selected", side_effect=failure):
                    self.assertEqual(verify_harness(config, "agent"), status)
                record = read_evidence(config, "agent")
                self.assertEqual(record["status"], "failed")
                self.assertNotIn("private secret", json.dumps(record))

    def test_adapter_transform_keeps_model_coordination_and_preserves_tools(self):
        from local_harness.external_relay import ExternalModelRelay
        with tempfile.TemporaryDirectory() as directory:
            models = Mock()
            models.state.return_value = {"ready": True}
            observed = []
            body = b'{"output": []}'
            class Handler(http.server.BaseHTTPRequestHandler):
                def log_message(self, *args):
                    pass

                def do_POST(self):
                    observed.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            config = RuntimeConfig(state_dir=directory, endpoint=f"http://127.0.0.1:{server.server_port}/v1")
            transform = lambda payload: {**payload, "adapter_option": True}
            with observe_requests(HarnessProbe()):
                relay = ExternalModelRelay(config, models=models, transform=transform)
            try:
                tools = [{"type": "function", "name": "user_tool"}]
                url = urlsplit(relay.endpoint)
                client = http.client.HTTPConnection(url.hostname, url.port, timeout=5)
                client.request("POST", "/v1/responses", json.dumps({"model": config.model, "tools": tools}),
                               {"Content-Type": "application/json"})
                response = client.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.read(), body)
                client.close()
                self.assertEqual(observed, [{"model": config.model, "tools": tools, "adapter_option": True}])
                models.state.assert_called_once_with(config.model, refresh=True)
                client = http.client.HTTPConnection(url.hostname, url.port, timeout=5)
                client.request("POST", "/v1/responses", json.dumps({"model": "other"}), {"Content-Type": "application/json"})
                response = client.getresponse()
                self.assertEqual(response.status, 400)
                response.read()
                client.close()
                self.assertEqual(len(observed), 1)
            finally:
                relay.close()
                server.shutdown()
                server.server_close()
                thread.join(2)
            other = LocalHTTPRelay(config.endpoint, routes=set())
            try:
                self.assertIsNone(other.observer, "An explicit verification must not observe later clients")
            finally:
                other.close()


if __name__ == "__main__":
    unittest.main()
