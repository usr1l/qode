"""Explicit model lifecycle against the configured LM Studio server."""

import http.client
import json
from urllib.parse import urlsplit

from .errors import HarnessError
from .model_transport import ModelAdapter, host_memory
from .model_profile import profile_mismatches
from .model_profiles import settings_for_model, validate_settings
import time

MAX_RESPONSE = 2 * 1024 * 1024
SWITCH_CHANGED = "Loaded models changed or could not be verified. Refresh the model list and request the switch again."


class ModelError(HarnessError):
    pass


def switch_identity(info):
    """Keep native preset identity and the backend reference even when names are reused."""
    if not isinstance(info, dict) or "deviceIdentifier" not in info or info["deviceIdentifier"] is not None:
        raise ModelError(SWITCH_CHANGED)
    identity = {"modelKey": info.get("modelKey") or info.get("path"), "identifier": info.get("identifier"),
                "instanceReference": info.get("instanceReference")}
    if not all(isinstance(value, str) and value for value in identity.values()):
        raise ModelError(SWITCH_CHANGED)
    return identity


def validate_model_key(key):
    if not isinstance(key, str) or not key or len(key) > 256 or any(c in key for c in "\r\n\x00"):
        raise ValueError("Specify a valid downloaded model key.")


def reasoning_options(model, *, instance_config=None, legacy=False):
    """Keep LM Studio's binary switch distinct from native graded effort."""
    reasoning = (model.get("capabilities") or {}).get("reasoning") or {}
    allowed = reasoning.get("allowed_options", [])
    if not isinstance(allowed, list):
        allowed = []
    labels = {"off": "Off", "on": "On", "minimal": "Minimal", "low": "Low",
              "medium": "Medium", "high": "High", "xhigh": "Extra high", "max": "Max"}
    graded = [value for value in ("minimal", "low", "medium", "high", "xhigh", "max") if value in allowed]
    values = (["off"] if "off" in allowed else []) + graded
    if "on" in allowed and not graded:
        values.append("on")
    default = reasoning.get("default")
    if legacy:
        # The active-model journal uses the previous Responses vocabulary.
        aliases = {"off": "none", "on": "medium"}
        values = [value for value in values if value != "max"]
        default = default if default in values else values[0] if values else None
        return {"options": [{"value": aliases.get(value, value), "label": labels[value]} for value in values],
                "default": aliases.get(default, default)}
    # The LM Studio llama.cpp runtime exposes this load setting when it can
    # close a reasoning section on budget exhaustion. Qode sends the budget
    # with the verified medium wire value (binary On or graded Medium).
    budget = (model.get("architecture") == "qwen35" and model.get("format") == "gguf"
              and ("on" in values or "medium" in values)
              and isinstance((instance_config or {}).get("reasoning_budget_message"), str))
    return {"options": [{"value": value, "label": labels[value]} for value in values],
            "default": default if default in values or default == "on" and "on" in allowed else None,
            "budget": budget}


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
    def __init__(self, config, backend=None, adapter=None, probe=None):
        self.config = config
        self.backend = backend or LMStudioModels(config.endpoint)
        self.adapter = adapter or ModelAdapter(config)
        self.probe = probe or (lambda: host_memory(config))
        self._state_cache = None

    def _catalog(self):
        models = self.backend.request("").get("models")
        if not isinstance(models, list) or any(not isinstance(m, dict) for m in models):
            raise ModelError("Invalid LM Studio model inventory.")
        return models

    def settings(self, model_key):
        return settings_for_model(self.config, model_key)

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

    def _load_member(self, key, canonical, members):
        preset = self.config.model_load_presets.get(canonical) if key == canonical else None
        target = next((model for model in members if model["key"] == (preset or key)), None)
        return self._preferred(members) if target is None and key == canonical and not preset else target

    def inventory(self, selected):
        result = []
        for key, members in self._groups(self._catalog()).items():
            model = next((m for m in members if m["key"] == key), members[0])
            active = self._selected_member(members, selected)
            preferred = active or next((m for m in members if m["key"] == self.config.model_load_presets.get(key)), None) or self._preferred(members)
            instances = [(member, i) for member in members for i in self._instances(member)]
            if len(instances) == 1:
                reasoning_model, reasoning_instance = instances[0]
            else:
                # Unloaded profile choices describe the descriptor a normal
                # load of this canonical key will actually use.
                reasoning_model = self._load_member(key, key, members) or {}
                reasoning_instance = {}
            maximum = model.get("max_context_length", 0)
            result.append({"key": key, "name": model.get("display_name") or key,
                           "quantization": (model.get("quantization") or {}).get("name", ""),
                           "size_bytes": model.get("size_bytes", 0),
                           "loaded": bool(instances), "selected": active is not None,
                           "input_modalities": ["text", "image"] if (preferred.get("capabilities") or {}).get("vision") is True else ["text"],
                           "instances": [{"identifier": i["id"], "model_key": m["key"],
                                          "context_tokens": i.get("config", {}).get("context_length"),
                                          "config": dict(i.get("config", {})),
                                          "reasoning": reasoning_options(m, instance_config=i.get("config")),
                                          "input_modalities": ["text", "image"] if (m.get("capabilities") or {}).get("vision") is True else ["text"]}
                                         for m, i in instances],
                           "reasoning": reasoning_options(reasoning_model, instance_config=reasoning_instance.get("config")),
                           "available": isinstance(maximum, int) and maximum >= self.settings(key)["context_tokens"],
                           "settings": self.settings(key),
                           "max_context_tokens": maximum})
        return {"models": result, "selected": selected, "context_tokens": self.config.context_tokens}

    def validate_effort(self, effort, selected):
        row = next((m for m in self.inventory(selected)["models"] if m["selected"]), None)
        if row is None:
            raise ValueError("Select a model before changing reasoning effort.")
        if not isinstance(effort, str) or effort not in [o["value"] for o in row["reasoning"]["options"]]:
            raise ValueError("Choose a reasoning effort supported by the selected model.")
        return effort

    def resolve(self, key):
        validate_model_key(key)
        models = self._catalog()
        canonical = self.config.model_aliases.get(key, key)
        members = self._groups(models).get(canonical)
        if not members:
            raise ValueError("Choose a downloaded language model from the model list.")
        target = self._load_member(key, canonical, members)
        if target is None:
            raise ValueError("The configured native preset is unavailable in LM Studio.")
        maximum = target.get("max_context_length", 0)
        if not isinstance(maximum, int) or maximum < self.settings(canonical)["context_tokens"]:
            raise ValueError("This model cannot support Qode's configured context window.")
        return {"key": canonical, "target": target, "members": members, "models": models}

    def switch_instance(self, models):
        """Bind the single REST instance to a local SDK reference, or verify both are empty."""
        loaded = [(model["key"], instance["id"]) for model in models if model.get("type") == "llm"
                  for instance in self._instances(model)]
        if len(loaded) > 1:
            raise ModelError("Multiple models are loaded. Unload the extra models in LM Studio before loading or reusing one.")
        snapshots = self.adapter.call("snapshot")
        if not isinstance(snapshots, list) or len(snapshots) != len(loaded):
            raise ModelError(SWITCH_CHANGED)
        if not loaded:
            return None
        info = snapshots[0].get("info") if isinstance(snapshots[0], dict) else None
        identity = switch_identity(info)
        if (identity["modelKey"], identity["identifier"]) != loaded[0]:
            raise ModelError(SWITCH_CHANGED)
        return identity

    def verify_instance(self, identifier, model_key=None, *, settings=None, expected=None):
        snapshots = self.adapter.call("snapshot")
        if expected is not None:
            if (not isinstance(snapshots, list) or len(snapshots) != 1 or not isinstance(snapshots[0], dict)
                    or switch_identity(snapshots[0].get("info")) != expected or not isinstance(snapshots[0].get("config"), dict)):
                raise ModelError(SWITCH_CHANGED)
        snapshot = next((s for s in snapshots if s["info"].get("identifier") == identifier), None)
        if snapshot is None:
            raise ModelError("The selected instance is not loaded in LM Studio.")
        info, config = snapshot["info"], snapshot["config"]
        actual_key = info.get("modelKey") or info.get("path")
        if model_key is not None and actual_key != model_key:
            raise ModelError("Loaded instance does not match the requested native preset.")
        context = config.get("contextLength")
        mismatches = []
        settings = self.settings(model_key or actual_key) if settings is None else validate_settings(self.config, settings)
        overrides = settings["model_load_options"]
        if not isinstance(context, int) or context < settings["context_tokens"]:
            mismatches.append("contextLength")
        if (model_key or actual_key) in self.config.model_load_presets.values():
            legacy = profile_mismatches(config, settings["context_tokens"])
            mismatches.extend(key for key in legacy if key not in overrides
                              and not (key == "gpu.ratio" and "ratio" in (overrides.get("gpu") or {})))
        for key, value in overrides.items():
            if key == "gpu":
                if not isinstance(value, dict):
                    raise ModelError("model_load_options.gpu must be an object.")
                def normalized(name, setting):
                    # SDK 2.0 accepts these aliases for both offload ratios;
                    # getLoadConfig may preserve an alias instead of a number.
                    if name in ("ratio", "numCpuExpertLayersRatio") and isinstance(setting, str):
                        return {"off": 0, "max": 1}.get(setting, setting)
                    return setting
                actual = config.get("gpu") or {}
                if any(normalized(k, actual.get(k)) != normalized(k, v) for k, v in value.items()):
                    mismatches.append("gpu")
            elif config.get(key) != value:
                mismatches.append(key)
        return {"identifier": identifier, "config": config, "mismatches": sorted(set(mismatches))}

    def load_config(self, target, *, settings=None):
        """Portable explicit settings; legacy descriptor profiles remain opt-in."""
        settings = self.settings(target) if settings is None else validate_settings(self.config, settings)
        options = settings["model_load_options"]
        if "gpu" in options and not isinstance(options["gpu"], dict):
            raise ModelError("model_load_options.gpu must be an object.")
        if target in self.config.model_load_presets.values() and not options:
            return {}
        return {**options, "contextLength": settings["context_tokens"]}

    def state(self, selected, *, refresh=False):
        if not refresh and self._state_cache and self._state_cache[0] == selected and time.monotonic() - self._state_cache[1] < 2:
            return dict(self._state_cache[2])
        result = {"configured": selected, "connected": False, "loaded": False, "ready": False,
                  "verified": False, "checked_at": time.time(), "context_tokens": None}
        try:
            models = self._catalog()
            result["connected"] = True
            model = next((m for m in models if m.get("type") == "llm" and
                          (m.get("key") == selected or any(i["id"] == selected for i in self._instances(m)))), None)
            if model:
                instance = next((i for i in self._instances(model) if i["id"] == selected), None)
                if instance is None and model["key"] == selected:
                    instance = next(iter(self._instances(model)), None)
                result["name"] = model.get("display_name") or model["key"]
                result["key"] = model["key"]
                if instance:
                    result.update(loaded=True, identifier=instance["id"])
                    verified = self.verify_instance(instance["id"], model["key"])
                    result.update(verified=True, context_tokens=verified["config"].get("contextLength"),
                                  ready=not verified["mismatches"], mismatches=verified["mismatches"])
            if not result["loaded"]:
                result["message"] = "Select a model to load it or use an existing instance."
            elif not result["ready"]:
                result["message"] = "Loaded settings do not match Qode: " + ", ".join(result.get("mismatches", []))
        except Exception as exc:
            result["message"] = str(exc)[:1000]
        self._state_cache = (selected, time.monotonic(), result)
        return dict(result)
