"""Explicit, in-memory relay measurements. Never retain model content.

Use ``with observe_requests(metrics):`` before constructing the relay. Nothing
enables this observer during ordinary launches and it never writes files. Times
use the caller's monotonic clock: relay start is after model admission, not user
submission or server prefill. Token counts are provider-reported, never inferred
from serialized byte counts. Native purpose and tool execution need native hooks.
"""

from copy import deepcopy
import json
import threading
import time


def _list(value):
    return value if isinstance(value, list) else []


def _dict(value):
    return value if isinstance(value, dict) else {}


def _bytes(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _chars(value):
    if isinstance(value, str):
        return len(value)
    return sum(len(part["text"]) for part in _list(value)
               if isinstance(part, dict) and isinstance(part.get("text"), str))


def _number(value):
    return value if type(value) is int and value >= 0 else None


class RequestMetrics:
    """Bounded observer compatible with LocalHTTPRelay and HarnessProbe's API."""

    def __init__(self, *, clock=time.perf_counter, max_requests=1024):
        if type(max_requests) is not int or max_requests < 1:
            raise ValueError("max_requests must be a positive integer")
        self.clock = clock
        self.origin = clock()
        self.max_requests = max_requests
        self._lock = threading.RLock()
        self._rows = []
        self._dropped = 0

    def start(self, payload):
        now = self.clock()
        message_value = payload.get("messages", payload.get("input", []))
        messages = _list(message_value)
        tools = _list(payload.get("tools"))
        effort = payload.get("reasoning_effort")
        row = {
            "started_ms": (now - self.origin) * 1000,
            "tool_count": len(tools), "tool_schema_utf8_bytes": _bytes(tools),
            "message_count": len(messages) if not isinstance(message_value, str) else 1,
            "messages_utf8_bytes": _bytes(message_value),
            "system_chars": sum(_chars(m.get("content")) for m in messages
                                if isinstance(m, dict) and m.get("role") in ("system", "developer")),
            "instructions_chars": _chars(payload.get("instructions")),
            "max_output_tokens": _number(payload.get("max_completion_tokens",
                                        payload.get("max_output_tokens", payload.get("max_tokens")))),
            "reasoning_effort": effort if effort in ("none", "minimal", "low", "medium", "high", "xhigh", "max") else None,
            "reasoning_budget_tokens": _number(payload.get("thinking_budget_tokens")),
            "reasoning_budget_reached": None,
            "events": 0, "first_event_ms": None, "first_text_ms": None,
            "first_reasoning_ms": None, "last_reasoning_ms": None, "protocol_complete_ms": None,
            "finished_ms": None, "duration_ms": None, "cleanup_ms": None,
            "text_chars": 0, "reasoning_chars": 0, "tool_calls": 0,
            "finish_reason": None, "status": None, "confirmed": None,
            "input_tokens": None, "output_tokens": None, "reasoning_tokens": None,
            "cached_input_tokens": None, "total_tokens": None,
        }
        with self._lock:
            if len(self._rows) < self.max_requests:
                self._rows.append(row)
            else:
                self._dropped += 1
                row = None
        return _Request(self, row, payload.get("n", 1))

    def snapshot(self):
        with self._lock:
            return {"clock": "client-monotonic", "tokens": "provider-reported",
                    "requests": deepcopy(self._rows), "dropped_requests": self._dropped}


class _Request:
    def __init__(self, owner, row, choices):
        self.owner, self.row = owner, row
        self.choices = choices if type(choices) is int and 0 < choices <= 128 else None
        self.finished_choices = set()
        # Only numeric stream indexes are retained. Provider IDs and names can
        # contain user data and are unnecessary for counting tool calls.
        self.calls = set()

    def _text(self, value, reasoning, now):
        size = _chars(value)
        if not size:
            return
        key = "reasoning" if reasoning else "text"
        self.row[key + "_chars"] += size
        if self.row["first_" + key + "_ms"] is None:
            self.row["first_" + key + "_ms"] = now
        if reasoning:
            self.row["last_reasoning_ms"] = now

    def _usage(self, value):
        usage = _dict(value)
        pairs = {"input_tokens": usage.get("input_tokens", usage.get("prompt_tokens")),
                 "output_tokens": usage.get("output_tokens", usage.get("completion_tokens")),
                 "total_tokens": usage.get("total_tokens"),
                 "cached_input_tokens": _dict(usage.get("input_tokens_details",
                                                usage.get("prompt_tokens_details"))).get("cached_tokens"),
                 "reasoning_tokens": _dict(usage.get("output_tokens_details",
                                             usage.get("completion_tokens_details"))).get("reasoning_tokens")}
        for key, value in pairs.items():
            if _number(value) is not None:
                self.row[key] = value
        budget, used = self.row["reasoning_budget_tokens"], self.row["reasoning_tokens"]
        if budget is not None and used is not None:
            self.row["reasoning_budget_reached"] = used >= budget

    def _complete(self, reason, now):
        # Avoid persisting provider error bodies or arbitrary status strings.
        self.row["finish_reason"] = reason if isinstance(reason, str) and reason in {
            "stop", "tool_calls", "function_call", "length", "content_filter", "completed",
            "incomplete", "failed", "max_output_tokens", "error"} else "other"
        if self.row["protocol_complete_ms"] is None:
            self.row["protocol_complete_ms"] = now

    def event(self, value):
        if self.row is None or not isinstance(value, dict):
            return
        with self.owner._lock:
            if self.row["finished_ms"] is not None:
                return
            now = (self.owner.clock() - self.owner.origin) * 1000
            self.row["events"] += 1
            if self.row["first_event_ms"] is None:
                self.row["first_event_ms"] = now
            kind = value.get("type")
            if kind == "response.output_text.delta":
                self._text(value.get("delta"), False, now)
            elif kind in ("response.reasoning_text.delta", "response.reasoning_summary_text.delta"):
                self._text(value.get("delta"), True, now)
            elif kind == "response.output_item.added" and _dict(value.get("item")).get("type") in (
                    "function_call", "custom_tool_call"):
                index = value.get("output_index")
                if _number(index) is not None:
                    self.calls.add((0, index))
            response = _dict(value.get("response"))
            if kind in ("response.completed", "response.incomplete", "response.failed", "error"):
                reason = _dict(response.get("incomplete_details")).get("reason", str(kind).split(".")[-1])
                self._complete(reason, now)
            for choice in _list(value.get("choices")):
                if not isinstance(choice, dict):
                    continue
                delta = _dict(choice.get("delta", choice.get("message")))
                self._text(delta.get("content"), False, now)
                self._text(delta.get("reasoning_content", delta.get("reasoning")), True, now)
                for call in _list(delta.get("tool_calls")):
                    index = _dict(call).get("index")
                    choice_index = choice.get("index", 0)
                    if _number(index) is not None and _number(choice_index) is not None:
                        self.calls.add((choice_index, index))
                if choice.get("finish_reason"):
                    index = choice.get("index", 0)
                    if self.choices is not None and type(index) is int and 0 <= index < self.choices:
                        self.finished_choices.add(index)
                        if len(self.finished_choices) == self.choices:
                            self._complete(choice["finish_reason"], now)
            self.row["tool_calls"] = len(self.calls)
            self._usage(value.get("usage", response.get("usage")))

    def finish(self, status, confirmed):
        if self.row is None:
            return
        with self.owner._lock:
            if self.row["finished_ms"] is not None:
                return
            now = (self.owner.clock() - self.owner.origin) * 1000
            self.row.update(status=status if type(status) is int else None, confirmed=bool(confirmed),
                            finished_ms=now, duration_ms=now - self.row["started_ms"])
            if self.row["protocol_complete_ms"] is not None:
                self.row["cleanup_ms"] = now - self.row["protocol_complete_ms"]
