"""Codex Responses compatibility over the shared local HTTP transport."""

import copy

from .http_relay import LocalHTTPRelay

KEEPALIVE_SECONDS = 10
STREAM_IDLE_TIMEOUT_MS = 60000
KEEPALIVE = b'event: ping\ndata: {"type":"ping"}\n\n'


def leading_instructions(payload):
    """Preserve instruction order and content without mid-history system roles."""
    result = copy.deepcopy(payload)
    items = result.get("input")
    if not isinstance(items, list):
        return result
    instructions = result.get("instructions") or ""
    if not isinstance(instructions, str):
        raise ValueError("Provider instructions must be text")
    blocks = [instructions] if instructions else []
    remaining = []
    for item in items:
        if not isinstance(item, dict) or item.get("role") not in ("developer", "system"):
            remaining.append(item)
            continue
        content = item.get("content", [])
        if isinstance(content, str):
            blocks.append(content)
        elif isinstance(content, list):
            for part in content:
                if not isinstance(part, dict) or part.get("type") not in ("input_text", "output_text", "text") or not isinstance(part.get("text"), str):
                    raise ValueError("Non-text system instructions cannot be adapted safely")
                blocks.append(part["text"])
        else:
            raise ValueError("Unsupported system instruction content")
    result["input"] = remaining
    result["instructions"] = "\n\n".join(blocks)
    return result


class LocalResponsesAdapter(LocalHTTPRelay):
    """Apply the existing Qwen/Codex request policy, preserving native history."""
    def __init__(self, endpoint, instruction_policy="leading", max_output_tokens=4096, temperature=0.1,
                 reasoning_effort=None, before_request=None, request_context=None, reservation_factory=None):
        def transform(payload):
            if instruction_policy == "leading":
                payload = leading_instructions(payload)
            requested_cap = payload.get("max_output_tokens", max_output_tokens)
            if isinstance(requested_cap, bool) or not isinstance(requested_cap, int) or requested_cap < 1:
                raise ValueError("Invalid provider output token limit")
            payload["max_output_tokens"] = min(requested_cap, max_output_tokens)
            payload["temperature"] = temperature
            if reasoning_effort is not None:
                payload["reasoning"] = {**(payload.get("reasoning") or {}), "effort": reasoning_effort}
            return payload

        super().__init__(endpoint, routes={("POST", "/v1/responses")}, transform=transform,
                         before_request=before_request, request_context=request_context,
                         reservation_factory=reservation_factory,
                         keepalive=KEEPALIVE, keepalive_seconds=KEEPALIVE_SECONDS)
