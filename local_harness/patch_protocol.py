"""Translate only Codex's native apply_patch tool at the provider boundary."""

import copy
import json

from .edit_policy import MAX_PATCH_CHARS


PATCH_NAME = "apply_patch"
MAX_PATCH_CHARACTERS = MAX_PATCH_CHARS
MAX_ARGUMENT_BYTES = 8 * 1024 * 1024
PATCH_PARAMETERS = {"type": "object", "properties": {"patch": {"type": "string"}},
                    "required": ["patch"], "additionalProperties": False}


def provider_patch_request(payload):
    """Keep native history intact and convert only this outbound request."""
    result = copy.deepcopy(payload)
    enabled = False
    for tool in result.get("tools", []):
        if tool.get("type") == "custom" and tool.get("name") == PATCH_NAME:
            tool.pop("format", None)
            tool.update(type="function", parameters=copy.deepcopy(PATCH_PARAMETERS))
            enabled = True
    items = result.get("input", [])
    calls = {item.get("call_id") for item in items if isinstance(item, dict)
             and item.get("type") == "custom_tool_call" and item.get("name") == PATCH_NAME}
    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "custom_tool_call" and item.get("name") == PATCH_NAME:
            value = item.pop("input", None)
            if not isinstance(value, str):
                raise ValueError("Native patch history input must be text.")
            item.update(type="function_call", arguments=json.dumps({"patch": value}, ensure_ascii=False))
        elif item.get("type") == "custom_tool_call_output" and item.get("call_id") in calls:
            item["type"] = "function_call_output"
    choice = result.get("tool_choice")
    if isinstance(choice, dict) and choice.get("type") == "custom" and choice.get("name") == PATCH_NAME:
        choice["type"] = "function"
    return result, enabled


class NativePatchResponse:
    """Buffer argument JSON and validate complete patches before native sees them.

    Validation belongs to the application policy. Its result may normalize paths.
    Repeated lifecycle copies of one call reuse that result, since native execution
    can change the filesystem before the final response envelope arrives.
    """

    def __init__(self, enabled, validator=None):
        self.enabled, self.validator = enabled, validator
        self.calls, self.items, self.indexes = {}, {}, {}
        self.argument_bytes = 0

    @staticmethod
    def _is_patch(item):
        return (isinstance(item, dict) and item.get("type") in ("function_call", "custom_tool_call")
                and item.get("name") == PATCH_NAME)

    def _state(self, item, index=None):
        if not self.enabled or self.validator is None:
            raise ValueError("Native patch execution is unavailable for this request.")
        if item.get("namespace"):
            raise ValueError("Namespaced patch calls are unsupported.")
        call_id = item.get("call_id")
        if not isinstance(call_id, str) or not call_id:
            raise ValueError("Patch call identity is missing.")
        if call_id not in self.calls:
            if len(self.calls) >= 256:
                raise ValueError("Too many patch calls in one provider response.")
            self.calls[call_id] = {"arguments": [], "input": [], "raw": None, "validated": None, "done": False}
        state = self.calls[call_id]
        if isinstance(item.get("id"), str):
            previous = self.items.setdefault(item["id"], state)
            if previous is not state:
                raise ValueError("Patch item identity changed.")
        if isinstance(index, int):
            previous = self.indexes.setdefault(index, state)
            if previous is not state:
                raise ValueError("Patch output index changed.")
        return state

    def _append(self, state, field, value):
        if not isinstance(value, str):
            raise ValueError("Patch stream content must be text.")
        self.argument_bytes += len(value.encode("utf-8"))
        if self.argument_bytes > MAX_ARGUMENT_BYTES:
            raise ValueError("Patch arguments exceeded the provider event limit.")
        state[field].append(value)

    @staticmethod
    def _decode(arguments):
        if not isinstance(arguments, str) or len(arguments.encode("utf-8")) > MAX_ARGUMENT_BYTES:
            raise ValueError("Invalid patch function arguments.")
        value = json.loads(arguments)
        if not isinstance(value, dict) or set(value) != {"patch"} or not isinstance(value["patch"], str):
            raise ValueError("Patch function arguments must contain exactly one patch string.")
        return value["patch"]

    def _validate(self, state, patch):
        if not isinstance(patch, str) or len(patch) > MAX_PATCH_CHARACTERS:
            raise ValueError("Patch input exceeds its text limit.")
        if state["raw"] is not None:
            if patch != state["raw"]:
                raise ValueError("Patch content changed for the same call identity.")
            return state["validated"]
        validated = self.validator(patch)
        if not isinstance(validated, str) or len(validated) > MAX_PATCH_CHARACTERS:
            raise ValueError("Validated patch exceeds its text limit.")
        state.update(raw=patch, validated=validated)
        return validated

    def _input(self, state, field, value):
        if value in (None, ""):
            if state["raw"] is not None:
                return state["validated"]
            value = "".join(state[field])
        patch = self._decode(value) if field == "arguments" else value
        return self._validate(state, patch)

    def _item(self, item, index=None, partial=False):
        if not self._is_patch(item):
            return copy.deepcopy(item)
        state = self._state(item, index)
        result = copy.deepcopy(item)
        field = "arguments" if item["type"] == "function_call" else "input"
        value = result.pop(field, None)
        if partial:
            # Added items can contain empty or incomplete arguments. Never expose
            # them as executable input before the completed value passes policy.
            if value:
                self._append(state, field, value)
            result["input"] = ""
        else:
            result["input"] = self._input(state, field, value)
        result["type"] = "custom_tool_call"
        return result

    def response(self, response):
        result = copy.deepcopy(response)
        if not self.enabled:
            return result  # Native's absent-tool registry owns unsupported-call rejection.
        if isinstance(result, dict) and isinstance(result.get("output"), list):
            result["output"] = [self._item(item, index, partial=result.get("status") == "in_progress")
                                for index, item in enumerate(result["output"])]
        return result

    def _event(self, event):
        result = copy.deepcopy(event)
        kind = result.get("type")
        item = result.get("item")
        if kind in ("response.output_item.added", "response.output_item.done") and self._is_patch(item):
            state = self._state(item, result.get("output_index"))
            if kind.endswith(".done") and state["done"]:
                self._item(item, result.get("output_index"))  # Reject inconsistent duplicate completion.
                return None
            result["item"] = self._item(item, result.get("output_index"), partial=kind.endswith(".added"))
            if kind.endswith(".done"):
                state["done"] = True
        elif kind in ("response.function_call_arguments.delta", "response.function_call_arguments.done",
                      "response.custom_tool_call_input.delta", "response.custom_tool_call_input.done"):
            state = self.items.get(result.get("item_id")) or self.indexes.get(result.get("output_index"))
            if state is not None:
                field = "arguments" if kind.startswith("response.function_call_arguments") else "input"
                if kind.endswith(".delta"):
                    self._append(state, field, result.get("delta"))
                    return None
                result["input"] = self._input(state, field, result.pop(field, None))
                result["type"] = "response.custom_tool_call_input.done"
        elif isinstance(result.get("response"), dict):
            result["response"] = self.response(result["response"])
        return result

    def event(self, raw):
        """Return one complete SSE event, or None while buffering patch JSON."""
        if not self.enabled:
            return raw
        lines = raw.decode("utf-8").splitlines()
        data = "\n".join(line[5:].lstrip(" ") for line in lines if line.startswith("data:"))
        if not data or data == "[DONE]":
            return raw
        value = json.loads(data)
        if not isinstance(value, dict):
            return raw
        mapped = self._event(value)
        if mapped is None:
            return None
        if mapped == value:
            return raw
        result = [line for line in lines if not line.startswith(("data:", "event:"))]
        result += ["event: " + mapped.get("type", "message"), "data: " + json.dumps(mapped, ensure_ascii=False)]
        return ("\n".join(result) + "\n\n").encode()
