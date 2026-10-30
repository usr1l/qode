"""Native patch compatibility uses local providers and never executes a patch."""

import copy
import http.server
import json
import threading
import unittest
from unittest.mock import patch
import urllib.request

from local_harness.patch_protocol import NativePatchResponse, provider_patch_request
from local_harness.relay import LocalResponsesAdapter


PATCH = '*** Begin Patch\n*** Add File: note.txt\n+Quoted "text" and 漢\n*** End Patch\n'
TOOL = {"type": "custom", "name": "apply_patch", "description": "Apply a patch.",
        "format": {"type": "grammar", "syntax": "lark", "definition": "native grammar"}}


def call(arguments=None, **extra):
    return {"type": "function_call", "id": "fc_patch", "call_id": "call_patch", "name": "apply_patch",
            "arguments": json.dumps({"patch": PATCH}) if arguments is None else arguments, **extra}


def sse(value):
    return ("event: " + value["type"] + "\ndata: " + json.dumps(value) + "\n\n").encode()


def decoded(raw):
    return json.loads("\n".join(line[5:].strip() for line in raw.decode().splitlines() if line.startswith("data:")))


class PatchProtocolTests(unittest.TestCase):
    def test_only_native_patch_tool_and_matching_history_are_mapped(self):
        request = {"model": "selected-instance", "tools": [TOOL, {"type": "custom", "name": "other"}],
                   "tool_choice": {"type": "custom", "name": "apply_patch"}, "input": [
                       {"type": "custom_tool_call", "call_id": "patch", "name": "apply_patch", "input": PATCH},
                       {"type": "custom_tool_call_output", "call_id": "patch", "output": "Applied"},
                       {"type": "custom_tool_call", "call_id": "other", "name": "other", "input": "untouched"},
                       {"type": "custom_tool_call_output", "call_id": "other", "output": "Other output"}]}
        before = copy.deepcopy(request)
        result, enabled = provider_patch_request(request)
        self.assertTrue(enabled)
        self.assertEqual(request, before)
        self.assertEqual(result["model"], request["model"])
        self.assertEqual(result["tools"][0], {"type": "function", "name": "apply_patch", "description": "Apply a patch.",
                          "parameters": {"type": "object", "properties": {"patch": {"type": "string"}},
                                         "required": ["patch"], "additionalProperties": False}})
        self.assertEqual(result["tools"][1], before["tools"][1])
        self.assertEqual(result["tool_choice"], {"type": "function", "name": "apply_patch"})
        self.assertEqual(json.loads(result["input"][0]["arguments"]), {"patch": PATCH})
        self.assertEqual(result["input"][1]["type"], "function_call_output")
        self.assertEqual(result["input"][2:], before["input"][2:])

    def test_json_calls_validate_once_and_reject_changed_identity_payload(self):
        validations = []
        normalized = PATCH.replace("note.txt", "/workspace/note.txt")
        mapper = NativePatchResponse(True, lambda value: validations.append(value) or normalized)
        response = {"status": "completed", "output": [call()]}
        for _ in range(2):
            item = mapper.response(response)["output"][0]
            self.assertEqual(item["type"], "custom_tool_call")
            self.assertEqual(item["input"], normalized)
            self.assertNotIn("arguments", item)
        self.assertEqual(validations, [PATCH])
        with self.assertRaisesRegex(ValueError, "changed"):
            mapper.response({"output": [call(json.dumps({"patch": PATCH + "changed"}))]})

    def test_invalid_disabled_oversized_and_native_calls_fail_closed(self):
        for arguments in ("not JSON", "{}", '{"patch":null}', '{"patch":"x","extra":true}',
                          json.dumps({"patch": "x" * 16001})):
            with self.subTest(arguments=arguments[:40]):
                with self.assertRaises(ValueError):
                    NativePatchResponse(True, lambda value: value).response({"output": [call(arguments)]})
        with self.assertRaisesRegex(ValueError, "unavailable"):
            NativePatchResponse(True).response({"output": [call()]})
        unregistered = {"output": [call()]}
        self.assertEqual(NativePatchResponse(False).response(unregistered), unregistered)
        unregistered_event = sse({"type": "response.output_item.done", "output_index": 0, "item": call()})
        self.assertEqual(NativePatchResponse(False).event(unregistered_event), unregistered_event)
        native = {"type": "custom_tool_call", "call_id": "native", "name": "apply_patch", "input": PATCH}
        def reject(value):
            raise ValueError("outside selected workspace")
        with self.assertRaisesRegex(ValueError, "outside selected workspace"):
            NativePatchResponse(True, reject).response({"output": [native]})
        with self.assertRaisesRegex(ValueError, "Namespaced"):
            NativePatchResponse(True, lambda value: value).response({"output": [{**native, "namespace": "unowned"}]})

    def test_stream_deltas_finish_as_validated_native_input_without_duplicates(self):
        validations = []
        mapper = NativePatchResponse(True, lambda value: validations.append(value) or value)
        added = mapper.event(sse({"type": "response.output_item.added", "output_index": 0, "item": call("")}))
        self.assertEqual(decoded(added)["item"]["input"], "")
        arguments = call()["arguments"]
        for start in range(0, len(arguments), 3):
            self.assertIsNone(mapper.event(sse({"type": "response.function_call_arguments.delta", "item_id": "fc_patch",
                                               "output_index": 0, "delta": arguments[start:start + 3]})))
        done = decoded(mapper.event(sse({"type": "response.function_call_arguments.done", "item_id": "fc_patch",
                                        "output_index": 0, "arguments": arguments})))
        self.assertEqual(done["type"], "response.custom_tool_call_input.done")
        self.assertEqual(done["input"], PATCH)
        event = sse({"type": "response.output_item.done", "output_index": 0, "item": call()})
        self.assertEqual(decoded(mapper.event(event))["item"]["input"], PATCH)
        self.assertIsNone(mapper.event(event))
        completed = decoded(mapper.event(sse({"type": "response.completed", "response": {"output": [call()]}})))
        self.assertEqual(completed["response"]["output"][0]["input"], PATCH)
        self.assertEqual(validations, [PATCH])

    def test_stream_can_finish_from_buffer_and_guards_direct_native_input(self):
        for native in (False, True):
            with self.subTest(native=native):
                validations = []
                mapper = NativePatchResponse(True, lambda value: validations.append(value) or value)
                item = ({"type": "custom_tool_call", "id": "fc_patch", "call_id": "call_patch",
                         "name": "apply_patch", "input": ""} if native else call(""))
                mapper.event(sse({"type": "response.output_item.added", "output_index": 0, "item": item}))
                prefix = "response.custom_tool_call_input" if native else "response.function_call_arguments"
                mapper.event(sse({"type": prefix + ".delta", "item_id": "fc_patch", "delta": PATCH if native else call()["arguments"]}))
                done = decoded(mapper.event(sse({"type": prefix + ".done", "item_id": "fc_patch"})))
                self.assertEqual(done["input"], PATCH)
                final = decoded(mapper.event(sse({"type": "response.output_item.done", "output_index": 0, "item": item})))
                self.assertEqual(final["item"]["input"], PATCH)
                self.assertEqual(validations, [PATCH])

    def test_other_tools_and_bounded_buffers(self):
        mapper = NativePatchResponse(True, lambda value: value)
        other = {"type": "response.output_item.done", "output_index": 0,
                 "item": {"type": "custom_tool_call", "name": "other", "input": "unchanged"}}
        self.assertEqual(mapper.event(sse(other)), sse(other))
        mapper.event(sse({"type": "response.output_item.added", "output_index": 1, "item": call("")}))
        with patch("local_harness.patch_protocol.MAX_ARGUMENT_BYTES", 8):
            with self.assertRaisesRegex(ValueError, "event limit"):
                mapper.event(sse({"type": "response.function_call_arguments.delta", "item_id": "fc_patch", "delta": "x" * 9}))

    def test_http_relay_maps_json_and_streams_with_namespace_fallback(self):
        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                self.exercise_http(streaming)

    def exercise_http(self, streaming):
        requests, validations = [], []

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append(request)
                if streaming and len(requests) == 1:
                    body, status, mime = b'{"error":"Unsupported namespace"}', 400, "application/json"
                elif streaming:
                    arguments = call()["arguments"]
                    body = b"".join(sse(value) for value in [
                        {"type": "response.output_item.added", "output_index": 0, "item": call("")},
                        {"type": "response.function_call_arguments.delta", "item_id": "fc_patch", "delta": arguments},
                        {"type": "response.function_call_arguments.done", "item_id": "fc_patch", "arguments": arguments},
                        {"type": "response.output_item.done", "output_index": 0, "item": call()},
                        {"type": "response.completed", "response": {"output": [call()]}},
                    ])
                    status, mime = 200, "text/event-stream"
                else:
                    body, status, mime = json.dumps({"output": [call()]}).encode(), 200, "application/json"
                self.send_response(status)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        relay = LocalResponsesAdapter(f"http://127.0.0.1:{server.server_port}/v1",
                                      edit_validator=lambda value: validations.append(value) or value)
        try:
            payload = {"model": "selected", "stream": streaming, "input": [], "tools": [TOOL,
                       {"type": "namespace", "name": "mcp__qode_files",
                        "tools": [{"type": "function", "name": "read_file", "parameters": {}}]}]}
            request = urllib.request.Request(relay.endpoint + "/responses", data=json.dumps(payload).encode(),
                                             headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=3) as response:
                raw = response.read()
            for request in requests:
                self.assertEqual(request["model"], "selected")
                self.assertEqual(request["tools"][0]["type"], "function")
                self.assertNotIn("format", request["tools"][0])
            if streaming:
                self.assertEqual(len(requests), 2)
                self.assertEqual(requests[-1]["tools"][1]["name"], "mcp__qode_files__read_file")
                events = [decoded(event) for event in raw.split(b"\n\n") if event.strip()]
                finals = [event for event in events if event["type"] == "response.output_item.done"]
                self.assertEqual(len(finals), 1)
                self.assertEqual(finals[0]["item"]["input"], PATCH)
                self.assertFalse(any(event["type"].startswith("response.function_call_arguments") for event in events))
            else:
                self.assertEqual(json.loads(raw)["output"][0]["input"], PATCH)
            self.assertEqual(validations, [PATCH])
        finally:
            relay.close()
            server.shutdown()
            server.server_close()
            thread.join(2)


if __name__ == "__main__":
    unittest.main()
