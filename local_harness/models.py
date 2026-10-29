"""Explicit model lifecycle against the configured LM Studio server."""

import http.client
import json
from urllib.parse import urlsplit

from .runtime import HarnessError

MAX_RESPONSE = 2 * 1024 * 1024


class ModelError(HarnessError):
    pass


def reasoning_options(model):
    """Translate LM Studio's public capability values to Responses effort values."""
    reasoning = (model.get("capabilities") or {}).get("reasoning") or {}
    allowed = reasoning.get("allowed_options", [])
    labels = {"none": "Off", "low": "Low", "medium": "Medium", "high": "High", "xhigh": "Extra high"}
    graded = [value for value in ("low", "medium", "high", "xhigh") if value in allowed]
    values = (["none"] if "off" in allowed else []) + graded
    if "on" in allowed and not graded:
        values.append("medium")
        labels["medium"] = "On"
    default = {"off": "none", "on": "medium"}.get(reasoning.get("default"), reasoning.get("default"))
    return {"options": [{"value": value, "label": labels[value]} for value in values],
            "default": default if default in values else values[0] if values else None}


class LMStudioModels:
    """Native REST transport, without proxies, redirects, or remote fallback."""

    def __init__(self, endpoint):
        self.endpoint = urlsplit(endpoint)

    def request(self, path, body=None):
        if self.endpoint.path.rstrip("/") != "/v1":
            raise ModelError("Model switching requires an LM Studio /v1 endpoint.")
        connection_type = (http.client.HTTPSConnection if self.endpoint.scheme == "https"
                           else http.client.HTTPConnection)
        connection = connection_type(self.endpoint.hostname, self.endpoint.port,
                                     timeout=180 if path.endswith("/load") else 10)
        try:
            connection.request("GET" if body is None else "POST", "/api/v1/models" + path,
                               body=None if body is None else json.dumps(body),
                               headers={"Content-Type": "application/json"})
            response = connection.getresponse()
            raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise ModelError("LM Studio returned an oversized model response.")
            if response.status != 200:
                raise ModelError(f"LM Studio model request failed (HTTP {response.status}).")
            value = json.loads(raw)
            if not isinstance(value, dict):
                raise ValueError("Expected a JSON object")
            return value
        except (OSError, http.client.HTTPException, ValueError) as exc:
            raise ModelError("Cannot verify LM Studio model state. Check the local server and refresh the model list.") from exc
        finally:
            connection.close()


class ModelManager:
    def __init__(self, config, backend=None):
        self.config = config
        self.backend = backend or LMStudioModels(config.endpoint)
        self._unverified_key = None

    def _catalog(self):
        models = self.backend.request("").get("models")
        if not isinstance(models, list) or any(not isinstance(m, dict) for m in models):
            raise ModelError("Invalid LM Studio model inventory.")
        return models

    @staticmethod
    def _instances(model):
        instances = model.get("loaded_instances", [])
        if (not isinstance(instances, list) or any(
                not isinstance(i, dict) or not isinstance(i.get("id"), str) or not i["id"]
                or not isinstance(i.get("config", {}), dict) for i in instances)):
            raise ModelError("Invalid LM Studio loaded-instance inventory.")
        return instances

    def _groups(self, models):
        groups = {}
        for model in models:
            if model.get("type") == "llm":
                key = self.config.model_aliases.get(model["key"], model["key"])
                groups.setdefault(key, []).append(model)
        return groups

    @staticmethod
    def _preferred(members):
        # Explicit aliases share weights; prefer the descriptor exposing effort levels.
        return max(members, key=lambda m: len(reasoning_options(m)["options"]))

    def _selected_member(self, members, selected):
        return next((m for m in members if selected == m["key"] or
                     any(i["id"] == selected for i in self._instances(m))), None)

    def inventory(self, selected):
        result = []
        for key, members in self._groups(self._catalog()).items():
            model = next((m for m in members if m["key"] == key), members[0])
            active = self._selected_member(members, selected)
            preferred = active or self._preferred(members)
            instances = [i for m in members for i in self._instances(m)]
            maximum = model.get("max_context_length", 0)
            result.append({"key": key, "name": model.get("display_name") or key,
                           "quantization": (model.get("quantization") or {}).get("name", ""),
                           "size_bytes": model.get("size_bytes", 0),
                           "loaded": bool(instances), "selected": active is not None,
                           "reasoning": reasoning_options(preferred),
                           "available": isinstance(maximum, int) and maximum >= self.config.context_tokens,
                           "max_context_tokens": maximum})
        return {"models": result, "selected": selected, "context_tokens": self.config.context_tokens}

    def validate_effort(self, effort, selected):
        row = next((m for m in self.inventory(selected)["models"] if m["selected"]), None)
        if row is None:
            raise ValueError("Select a model before changing reasoning effort.")
        if not isinstance(effort, str) or effort not in [o["value"] for o in row["reasoning"]["options"]]:
            raise ValueError("Choose a reasoning effort supported by the selected model.")
        return effort

    def select(self, key, selected):
        if not isinstance(key, str) or not key or len(key) > 256 or any(c in key for c in "\r\n\x00"):
            raise ValueError("Specify a valid downloaded model key.")
        models = self._catalog()
        groups = self._groups(models)
        canonical = self.config.model_aliases.get(key, key)
        members = groups.get(canonical)
        if not members:
            raise ValueError("Choose a downloaded language model from the model list.")
        target = (next((m for m in members if m["key"] == key), None) if key in self.config.model_aliases
                  else self._preferred(members))
        if target is None:
            raise ValueError("The selected descriptor is no longer available in LM Studio.")
        target_key = target["key"]
        maximum = target.get("max_context_length", 0)
        if not isinstance(maximum, int) or maximum < self.config.context_tokens:
            raise ValueError("This model cannot support the configured context window. No model was unloaded.")
        instances = self._instances(target)
        compatible = [i for i in instances if isinstance(i.get("config", {}).get("context_length"), int)
                      and i["config"]["context_length"] >= self.config.context_tokens]
        if compatible:
            instance = next((i for i in compatible if i.get("id") == selected), compatible[0])
            if self._unverified_key == target_key:
                self._unverified_key = None
            return {"model": instance["id"], "reasoning": reasoning_options(target)}
        if self._unverified_key is not None:
            raise ModelError("The previous load has not been verified. Check LM Studio before retrying. "
                             "Refresh and select that model once it finishes loading; restart Qode after resolving a failed load.")

        # Only the selected instance and the explicitly chosen target may be replaced.
        # Never evict an unrelated model or load another large model alongside it.
        unload = []
        for model in models:
            if model.get("type") != "llm":
                continue
            for instance in self._instances(model):
                identifier = instance.get("id")
                if model in members or identifier == selected:
                    unload.append(identifier)
                else:
                    raise ModelError("Another model is loaded in LM Studio. Unload it there before loading this model.")
        for identifier in unload:
            self.backend.request("/unload", {"instance_id": identifier})
        if any(self._instances(m) for m in self._catalog() if m.get("type") == "llm"):
            raise ModelError("LM Studio still has a language model loaded. Refresh before switching.")

        try:
            self._unverified_key = target_key
            loaded = self.backend.request("/load", {
                "model": target_key, "context_length": self.config.context_tokens,
                "flash_attention": True, "offload_kv_cache_to_gpu": True,
                "echo_load_config": True,
            })
            identifier = loaded.get("instance_id")
            # Confirm actual server state, rather than trusting a load acknowledgement.
            refreshed = next((m for m in self._catalog() if m.get("key") == target_key), {})
            confirmed = next((i for i in self._instances(refreshed) if i.get("id") == identifier), {})
            if (not isinstance(identifier, str) or not identifier
                    or confirmed.get("config", {}).get("context_length", 0) < self.config.context_tokens):
                raise ModelError("The loaded instance did not confirm the required context window.")
            self._unverified_key = None
            return {"model": identifier, "reasoning": reasoning_options(refreshed)}
        except (ModelError, TypeError) as exc:
            raise ModelError("Model loading did not finish with a verified instance. The previous selection is unchanged, "
                             "but its instance may have been unloaded. Check LM Studio and refresh before retrying.") from exc
