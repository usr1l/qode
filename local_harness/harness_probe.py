"""Observe explicit generation and file-read probes without retaining messages."""

import json
import threading
import uuid


def _items(value):
    return value if isinstance(value, list) else []


def _content_text(content):
    if isinstance(content, str):
        yield content
    elif isinstance(content, list):
        for part in content:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                yield part["text"]


def _tool_outputs(payload):
    for item in payload.get("input", []) if isinstance(payload.get("input"), list) else []:
        if isinstance(item, dict) and item.get("type") in ("function_call_output", "custom_tool_call_output"):
            yield from _content_text(item.get("output"))
    for message in _items(payload.get("messages")):
        if not isinstance(message, dict):
            continue
        if message.get("role") == "tool":
            yield from _content_text(message.get("content"))
        content = message.get("content")
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "tool_result":
                    yield from _content_text(part.get("content"))


class HarnessProbe:
    def __init__(self, fixture=None):
        self.marker = "QODE_VERIFY_" + uuid.uuid4().hex
        self.secret = "QODE_FILE_" + uuid.uuid4().hex if fixture is not None else None
        self.prompt = "Reply with exactly this verification marker: " + self.marker + "."
        if fixture is not None:
            fixture.write_text(self.secret, encoding="utf-8")
            self.prompt = ("Use your own file-reading or command tool to read only " + json.dumps(str(fixture))
                           + ". Follow your normal permissions and approvals. Do not edit files or install anything. "
                           + "Reply with " + self.marker + " followed by the file's exact contents.")
        self._lock = threading.Lock()
        self.requests = self.unresolved = self.errors = 0
        self.generation = self.tools = False

    def start(self, payload):
        tool_result = self.secret is not None and any(self.secret in text for text in _tool_outputs(payload))
        if self.marker not in json.dumps(payload) and not tool_result:
            return None
        with self._lock:
            self.requests += 1
        return _ResponseProbe(self, tool_result)

    def sdk_result(self, result):
        with self._lock:
            self.requests += 1
            if result.get("status") == "unknown":
                self.unresolved += 1
            elif result.get("status") != "complete":
                self.errors += 1
            else:
                self.generation = self.marker in result.get("content", "")

    def results(self, exit_code=0):
        with self._lock:
            clean = not self.unresolved and not self.errors and exit_code == 0
            return {
                "status": "passed" if clean and self.generation and (self.secret is None or self.tools) else "failed",
                "capabilities": {"generation": "passed" if clean and self.generation else "failed",
                                 "tools": "not-tested" if self.secret is None else "passed" if clean and self.tools else "failed",
                                 "images": "not-tested", "resume": "not-tested", "interruption": "not-tested"},
                "requests": self.requests, "unresolved": self.unresolved,
            }


class _ResponseProbe:
    def __init__(self, owner, tool_result):
        self.owner, self.tool_result = owner, tool_result
        self.tail = ""
        self.marker = self.secret = self.failed = False

    def text(self, value):
        if not isinstance(value, str):
            return
        combined = self.tail + value
        self.marker |= self.owner.marker in combined
        self.secret |= self.owner.secret is not None and self.owner.secret in combined
        self.tail = combined[-128:]

    def event(self, value):
        if not isinstance(value, dict):
            return
        kind = value.get("type")
        if kind in ("error", "response.failed", "response.incomplete") or value.get("error"):
            self.failed = True
        if kind == "response.output_text.delta":
            self.text(value.get("delta"))
        if kind == "content_block_delta":
            delta = value.get("delta")
            if isinstance(delta, dict):
                self.text(delta.get("text"))
        for choice in _items(value.get("choices")):
            if isinstance(choice, dict):
                message = choice.get("delta") or choice.get("message")
                if isinstance(message, dict):
                    for text in _content_text(message.get("content")):
                        self.text(text)
        for text in _content_text(value.get("content")):
            self.text(text)
        response = value.get("response", value)
        if isinstance(response, dict):
            if response.get("status") in ("failed", "incomplete"):
                self.failed = True
            for item in _items(response.get("output")):
                if isinstance(item, dict) and item.get("type") == "message":
                    for text in _content_text(item.get("content")):
                        self.text(text)

    def finish(self, status, confirmed):
        with self.owner._lock:
            if not confirmed:
                self.owner.unresolved += 1
            elif status is None or not 200 <= status < 300 or self.failed:
                self.owner.errors += 1
            else:
                self.owner.generation |= self.marker
                self.owner.tools |= self.marker and self.secret and self.tool_result
