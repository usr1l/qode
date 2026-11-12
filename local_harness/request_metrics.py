"""Bounded, in-memory relay measurements. Never retain model content.

Use ``with observe_requests(metrics):`` before constructing the relay. Nothing
enables this detailed observer during ordinary launches and it never writes files.
ModelRelay also keeps a bounded numerical observer with byte-size scans disabled. Times
use the caller's monotonic clock: relay start is after model admission, not user
submission or server prefill. Token counts are provider-reported, never inferred
from serialized byte counts. Native purpose and tool execution need native hooks.
"""

from copy import deepcopy
from collections import OrderedDict
import json
import re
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
    return value if type(value) is int and 0 <= value <= 2 ** 53 - 1 else None


def diagnostic_context(value):
    """Only trusted adapter scopes supply correlation, never message content."""
    if value is None:
        return None
    if not isinstance(value, dict) or type(value.get('version')) is not int or value['version'] != 1:
        raise ValueError('Invalid diagnostics request identity')
    result = {'version': 1}
    for key in ('session_id', 'turn_id', 'request_id'):
        item = value.get(key)
        if not isinstance(item, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,250}', item):
            raise ValueError('Invalid diagnostics request identity')
        result[key] = item
    if value.get('purpose') not in ('agent', 'compaction', 'session-title'):
        raise ValueError('Invalid diagnostics request purpose')
    result['purpose'] = value['purpose']
    return result


def interval_union(intervals):
    """Elapsed union of overlapping request intervals, in one monotonic clock."""
    end = None
    total = 0
    for start, stop in sorted(intervals):
        if end is None or start > end:
            total += max(0, stop - start)
        elif stop > end:
            total += stop - end
        end = max(stop, end) if end is not None else stop
    return total


class RequestMetrics:
    """Bounded observer compatible with LocalHTTPRelay and HarnessProbe's API."""

    def __init__(self, *, clock=time.perf_counter, max_requests=1024, collect_sizes=True):
        if type(max_requests) is not int or max_requests < 1:
            raise ValueError("max_requests must be a positive integer")
        self.clock = clock
        self.origin = clock()
        self.max_requests = max_requests
        self.collect_sizes = bool(collect_sizes)
        self._lock = threading.RLock()
        self._rows = []
        self._contexts = []
        self._evicted_contexts = OrderedDict()
        self._dropped = 0

    def start(self, payload, *, context=None):
        context = diagnostic_context(context)
        now = self.clock()
        message_value = payload.get("messages", payload.get("input", []))
        messages = _list(message_value)
        tools = _list(payload.get("tools"))
        effort = payload.get("reasoning_effort")
        row = {
            "started_ms": (now - self.origin) * 1000,
            "tool_count": len(tools), "tool_schema_utf8_bytes": _bytes(tools) if self.collect_sizes else None,
            "message_count": len(messages) if not isinstance(message_value, str) else 1,
            "messages_utf8_bytes": _bytes(message_value) if self.collect_sizes else None,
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
            "cached_input_tokens": None, "cache_write_tokens": None, "total_tokens": None,
            "dropped_tool_indexes": 0,
        }
        with self._lock:
            if len(self._rows) >= self.max_requests:
                self._dropped += 1
                self._rows.pop(0)
                previous = self._contexts.pop(0)
                if previous:
                    key = (previous['session_id'], previous['turn_id'])
                    self._evicted_contexts[key] = min(2 ** 53 - 1, self._evicted_contexts.get(key, 0) + 1)
                    self._evicted_contexts.move_to_end(key)
                    if len(self._evicted_contexts) > 128:
                        self._evicted_contexts.popitem(last=False)
            self._rows.append(row)
            self._contexts.append(context)
        return _Request(self, row, payload.get("n", 1))

    def snapshot(self):
        with self._lock:
            return {"clock": "client-monotonic", "tokens": "provider-reported",
                    "requests": deepcopy(self._rows), "dropped_requests": self._dropped}

    def summary(self, session_id, turn_id):
        """Filter explicit native identity; row arrival never pairs observations."""
        with self._lock:
            rows = [row for row, context in zip(self._rows, self._contexts)
                    if context and context['session_id'] == session_id and context['turn_id'] == turn_id]
            now = (self.clock() - self.origin) * 1000
            fields = ('input_tokens', 'output_tokens', 'cached_input_tokens',
                      'cache_write_tokens', 'reasoning_tokens', 'total_tokens')
            tokens = {key: min(2 ** 53 - 1, sum(row[key] for row in rows if row[key] is not None))
                      if any(row[key] is not None for row in rows) else None for key in fields}
            tokens['reported_requests'] = sum(any(row[key] is not None for key in fields) for row in rows)
            return {'model_requests': len(rows), 'tokens': tokens,
                    'model_busy_ms': interval_union((row['started_ms'], row['finished_ms']
                                                     if row['finished_ms'] is not None else now) for row in rows),
                    'dropped_requests': self._evicted_contexts.get((session_id, turn_id), 0),
                    'dropped_tool_indexes': sum(row['dropped_tool_indexes'] for row in rows)}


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
                                                usage.get("prompt_tokens_details"))).get("cached_tokens", usage.get('cache_read_input_tokens')),
                 "cache_write_tokens": usage.get('cache_creation_input_tokens'),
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
                    self._call((0, index))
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
                        self._call((choice_index, index))
                if choice.get("finish_reason"):
                    index = choice.get("index", 0)
                    if self.choices is not None and type(index) is int and 0 <= index < self.choices:
                        self.finished_choices.add(index)
                        if len(self.finished_choices) == self.choices:
                            self._complete(choice["finish_reason"], now)
            self.row["tool_calls"] = len(self.calls)
            self._usage(value.get("usage", response.get("usage")))

    def _call(self, identity):
        if identity in self.calls:
            return
        if len(self.calls) < 1024:
            self.calls.add(identity)
        else:
            self.row['dropped_tool_indexes'] += 1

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
