"""Pinned native MCP lifecycle against local fixture providers, never LM Studio."""

import http.server
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest

from local_harness import Runtime, RuntimeConfig


def objects(value):
    if isinstance(value, dict):
        yield value
        for nested in value.values():
            yield from objects(nested)
    elif isinstance(value, list):
        for nested in value:
            yield from objects(nested)
    elif isinstance(value, str):
        try:
            nested = json.loads(value)
        except ValueError:
            return
        if nested != value:
            yield from objects(nested)


@unittest.skipUnless(os.environ.get("CODEX_NATIVE_TEST_EXECUTABLE"), "Requires pinned native Codex")
class NativeFileTests(unittest.TestCase):
    def test_existing_history_gains_file_tools_and_pending_collection(self):
        self.exercise(False)

    def test_rejected_namespace_maps_owned_calls_history_and_streams(self):
        self.exercise(True)

    def exercise(self, reject_namespace):
        requests, failures = [], []
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture = root / "workspace"
            fixture.mkdir()
            (fixture / "evidence.txt").write_text("First line\nUNICODE evidence 漢\n")
            owner = self
            class Handler(http.server.BaseHTTPRequestHandler):
                def log_message(self, *args):
                    pass

                def do_POST(self):
                    try:
                        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                        requests.append(request)
                        namespace = next((t for t in request.get("tools", []) if t.get("name") == "mcp__qode_files"), None)
                        if reject_namespace and namespace and len(requests) > 1:
                            body = b'{"error":"Unsupported namespace tool type"}'
                            self.send_response(400)
                            self.send_header("Content-Type", "application/json")
                            self.send_header("Content-Length", str(len(body)))
                            self.end_headers()
                            self.wfile.write(body)
                            return
                        # First native thread predates tools, as existing sessions do.
                        if len(requests) == 1:
                            item = message("PREVIOUS HISTORY")
                        else:
                            outputs = [o for o in request["input"] if o.get("type") == "function_call_output"]
                            decoded = list(objects(outputs[-1])) if outputs else []
                            completed = next((o for o in decoded if o.get("status") == "completed" and o.get("result")), None)
                            pending = next((o for o in decoded if o.get("status") == "pending" and o.get("handle")), None)
                            if completed:
                                owner.assertEqual(completed["result"]["records"][1]["locator"], {"line": 2})
                                owner.assertIn("漢", completed["result"]["records"][1]["text"])
                                item = message("FILE VERIFIED")
                            else:
                                name = "collect_file_result" if pending else "read_file"
                                args = {"handle": pending["handle"]} if pending else {"path": "evidence.txt"}
                                call = len(requests)
                                item = {"id": "fc_" + str(call), "type": "function_call", "call_id": "call_" + str(call),
                                        "name": name if namespace else "mcp__qode_files__" + name, "arguments": json.dumps(args)}
                                if namespace:
                                    item["namespace"] = "mcp__qode_files"
                        response = {"id": "resp_" + str(len(requests)), "object": "response", "status": "completed",
                                    "output": [item], "usage": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120}}
                        events = [{"type": "response.created", "response": {**response, "status": "in_progress", "output": []}},
                                  {"type": "response.output_item.added", "output_index": 0, "item": item},
                                  {"type": "response.output_item.done", "output_index": 0, "item": item},
                                  {"type": "response.completed", "response": response}]
                        body = "".join("event: " + e["type"] + "\ndata: " + json.dumps(e) + "\n\n" for e in events).encode()
                        self.send_response(200)
                        self.send_header("Content-Type", "text/event-stream")
                        self.send_header("Content-Length", str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)
                    except Exception as exc:
                        failures.append(exc)
                        self.send_error(500)

            def message(text):
                return {"id": "msg_" + str(len(requests)), "type": "message", "role": "assistant", "status": "completed",
                        "content": [{"type": "output_text", "text": text, "annotations": []}]}

            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            runtime = Runtime(RuntimeConfig(executable=os.environ["CODEX_NATIVE_TEST_EXECUTABLE"],
                                           state_dir=str(root / "state"), endpoint=f"http://127.0.0.1:{server.server_port}/v1"))
            try:
                settings = runtime._settings
                def legacy(endpoint=None):
                    return {**settings(endpoint), "mcp_servers": {}}
                runtime._settings = legacy
                first = runtime.chat("Remember previous history.")
                runtime._settings = settings
                self.assertIsNone(runtime.workspaces.get(first["session_id"])["path"])
                runtime.workspaces.select(str(fixture), first["session_id"])
                second = runtime.chat("Read evidence.txt using tools.", session_id=first["session_id"])
                self.assertFalse(failures, failures)
                self.assertEqual(second["text"], "FILE VERIFIED")
                self.assertEqual(first["session_id"], second["session_id"])
                self.assertIn("PREVIOUS HISTORY", json.dumps(requests[1]["input"]))
                self.assertTrue(second["file_activity"])
                restored = runtime.read_thread(first["session_id"])
                self.assertTrue(restored["file_activity"], restored)
                self.assertEqual(restored["workspace"]["path"], str(fixture))
                self.assertIn("FILE VERIFIED", json.dumps(restored["messages"]))
                if reject_namespace:
                    mapped = [r for r in requests if any(t.get("name") == "mcp__qode_files__read_file" for t in r.get("tools", []))]
                    self.assertTrue(mapped)
                    calls = [i for r in mapped for i in r["input"] if i.get("type") == "function_call"]
                    self.assertTrue(calls)
                    self.assertTrue(all("namespace" not in c and c["name"].startswith("mcp__qode_files__") for c in calls))
            finally:
                runtime.close()
                server.shutdown()
                server.server_close()
                thread.join(2)


if __name__ == "__main__":
    unittest.main()
