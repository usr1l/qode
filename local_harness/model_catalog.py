"""Per-launch harness catalog from the shared, read-only LM Studio inventory."""

from hashlib import sha256
import re
import shlex

from .models import ModelError, validate_model_key
from .model_display import inventory_label, ordered_models
from .model_profiles import settings_for_model
from .shared_model import provider_reasoning, reasoning_capabilities


# This exact Qwen template excludes tool-response envelopes from its latest
# user-query boundary. Other templates retain native clock messages as-is.
_CLOCK_CONTEXT_TEMPLATE_SHA256 = 'a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715'
MANAGED_INSTANCE_ID = re.compile(r'qode-load-[0-9a-f]{32}')


class HarnessModelCatalog:
    """Keep friendly picker metadata separate from exact inference instance IDs.

    Capture bindings once per launch. Reloading a download must never silently
    redirect an existing session to a different instance or settings.
    """

    def __init__(self, config, inventory):
        self.entries = []
        self.bindings = {}
        self.selected = config.model
        self.config = config
        self.clock_context_model = None
        for row in ordered_models(inventory["models"]):
            name = inventory_label(row).name
            instances = row["instances"]
            if instances:
                for number, instance in enumerate(instances, 1):
                    label = name + " [loaded]"
                    if len(instances) > 1:
                        label += " " + instance["identifier"]
                    self._add(instance["identifier"], label, instance["model_key"],
                              instance["context_tokens"], instance["input_modalities"], loaded=True,
                              reasoning=instance.get('reasoning', row.get('reasoning')),
                              choice_name=name + (f' ({number})' if len(instances) > 1 else ''))
                if row["selected"] and config.model not in self.bindings:
                    self.selected = instances[0]["identifier"]
            else:
                self._add(row["key"], name + " [not loaded]", row["key"],
                          row["max_context_tokens"], row["input_modalities"], loaded=False, choice_name=name,
                          reasoning=row.get('reasoning'))
        # Preserve an unavailable/stale explicit selection, never pick a fallback.
        if self.selected not in self.bindings:
            self._add(self.selected, self.selected + " [unavailable]", None,
                      config.context_tokens, ["text"], loaded=False)

    def bind_clock_context(self, snapshots):
        """Bind clock projection to a verified, generation-unique loaded route."""
        if not isinstance(snapshots, list) or len(snapshots) != 1 or not isinstance(snapshots[0], dict):
            return
        info = snapshots[0].get('info')
        config = snapshots[0].get('config')
        if not isinstance(info, dict) or not isinstance(config, dict):
            return
        identifier = info.get('identifier')
        if identifier != self.selected or not MANAGED_INSTANCE_ID.fullmatch(identifier):
            return
        binding = self.bindings[identifier]
        key = info.get('modelKey') or info.get('path')
        if not binding['loaded'] or not isinstance(key, str) or self.config.model_aliases.get(key, key) != binding['key']:
            return
        prompt = config.get('promptTemplate')
        if not isinstance(prompt, dict) or prompt.get('type') != 'jinja':
            return
        jinja = prompt.get('jinjaPromptTemplate')
        template = jinja.get('template') if isinstance(jinja, dict) else None
        if isinstance(template, str) and sha256(template.encode()).hexdigest() == _CLOCK_CONTEXT_TEMPLATE_SHA256:
            self.clock_context_model = identifier

    def _add(self, identifier, name, key, context, modalities, *, loaded, choice_name=None, reasoning=None):
        validate_model_key(identifier)
        if identifier in self.bindings:
            raise ModelError("Ambiguous model identifier in LM Studio inventory: " + identifier)
        settings = settings_for_model(self.config, key)
        if type(context) is not int or context <= 0:
            context = settings["context_tokens"]
        context = min(context, settings["context_tokens"])
        capabilities = reasoning_capabilities(reasoning)
        self.entries.append({"id": identifier, "name": name, "contextWindow": context,
                             "maxTokens": min(settings["max_output_tokens"], context),
                             "input": modalities, **provider_reasoning(capabilities)})
        self.bindings[identifier] = {"key": key, "loaded": loaded, "name": choice_name or name,
                                    "settings": settings, "reasoning": capabilities}

    def require_loaded(self, identifier):
        if not isinstance(identifier, str) or identifier not in self.bindings:
            raise ValueError("Choose a model from this client's installed-model catalog; restart Qode to refresh it.")
        binding = self.bindings[identifier]
        if not binding["loaded"]:
            command = "qode load " + shlex.quote(binding["key"]) if binding["key"] else "qode load"
            raise ValueError("Model is not loaded or no longer available. Run " + command +
                             ", then restart this interface and select the loaded model. Nothing was loaded automatically.")
        return binding["key"]

    def openai_models(self):
        return {"object": "list", "data": [
            {"id": row["id"], "object": "model", "owned_by": "lmstudio", "name": row["name"]}
            for row in self.entries]}
