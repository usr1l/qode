"""Coordinated fixed-upstream model forwarding for DeepSeek Harness."""

import os
import math
import threading
from dataclasses import replace

from .compaction_relay import CompactionRelay
from .coordination import model_access
from .http_relay import LocalHTTPRelay
from .inference_state import InferenceReservation, reconcile_idle_inference
from .model_catalog import HarnessModelCatalog, MANAGED_INSTANCE_ID
from .models import ModelManager
from .config import MAX_OUTPUT_TOKENS
from .profile_store import refresh_profiles
from .request_metrics import RequestMetrics
from .shared_model import shared_model_state, provider_models
from .state import prepare_state_directory


def _request_settings(payload, defaults, context, *, reasoning=None, compaction_maximum=None):
    """Respect explicit per-thread values; defaults serve callers that omit them."""
    caps = ('max_tokens', 'max_completion_tokens', 'max_output_tokens')
    present = [key for key in caps if key in payload]
    if len(present) > 1:
        raise ValueError('Use only one output-token limit')
    if not present:
        payload['max_tokens'] = min(defaults['max_output_tokens'], context - 1)
        present = ['max_tokens']
    for key in present:
        maximum = payload[key]
        if type(maximum) is not int or not 1 <= maximum <= (compaction_maximum or MAX_OUTPUT_TOKENS) or maximum >= context:
            raise ValueError('Output tokens must be a positive integer below loaded context capacity and at most 16384')
    if 'thinking_budget_tokens' in payload:
        budget = payload['thinking_budget_tokens']
        if not (reasoning or {}).get('budget') or payload.get('reasoning_effort') != 'medium':
            raise ValueError('This loaded model and reasoning setting do not support a thinking budget.')
        if type(budget) is not int or not 0 < budget < maximum:
            raise ValueError('The thinking budget must be a positive integer below the total output limit.')
    temperature = payload.setdefault('temperature', defaults['temperature'])
    if type(temperature) not in (int, float) or not math.isfinite(temperature) or not 0 <= temperature <= 2:
        raise ValueError('temperature must be a finite number from 0 through 2')
    return payload


class ModelRelay(LocalHTTPRelay):
    def __init__(self, config, *, models=None, transform=None):
        prepare_state_directory(config.state_dir)
        self.config = config
        self.compaction = CompactionRelay()
        self._readiness_lock = threading.Lock()
        self.models = models if models is not None else ModelManager(config)
        self._owns_models = models is None
        try:
            reconcile_idle_inference(config, self.models)
            with model_access(config.state_dir):
                inventory = self.models.inventory(config.model)
                current = shared_model_state(config, inventory)['model']
                selected = replace(config, model=current['id']) if current else config
                self.catalog = HarnessModelCatalog(selected, inventory)
                if current and MANAGED_INSTANCE_ID.fullmatch(current['id']):
                    try:
                        snapshots = self.models.adapter.call('snapshot')
                    except (OSError, RuntimeError, ValueError):
                        snapshots = None
                    self.catalog.bind_clock_context(snapshots)
        except Exception:
            if self._owns_models:
                self.models.adapter.close()
            raise

        def prepare(payload):
            identifier = payload.get("model")
            with self._readiness_lock:
                shared = self._shared_state()
                current = shared['model']
                if current is None:
                    raise ValueError(shared['message'])
                if identifier != current['id']:
                    raise ValueError('The shared model changed before this request. Send the message again.')
                snapshots = self.models.adapter.call('snapshot')
                if len(snapshots) != 1:
                    raise ValueError('The shared model changed before this request. Send the message again.')
                info, actual = snapshots[0]['info'], snapshots[0]['config']
                actual_key = info.get('modelKey') or info.get('path')
                verified_key = self.models.config.model_aliases.get(actual_key, actual_key)
                if info.get('identifier') != identifier or verified_key != current['key']:
                    raise ValueError('The shared model changed before this request. Send the message again.')
                context = actual.get('contextLength')
                if type(context) is not int or context != current['contextWindow']:
                    raise ValueError('Loaded model context capacity changed. Refresh before sending again.')
            reserved = self.compaction.take(payload, context)
            return _request_settings(payload, current['settings'], context, reasoning=current['reasoning'],
                                     compaction_maximum=reserved)

        key = os.environ.get("QODE_MODEL_API_KEY")
        headers = {"Authorization": "Bearer " + key} if key else None
        super().__init__(config.endpoint, routes={
            ("POST", "/v1/responses"), ("POST", "/v1/chat/completions"),
            ("POST", "/v1/messages"), ("GET", "/v1/models"), ("GET", "/v1/qode-diagnostics")},
            transform=transform, prepare_request=prepare, request_context=self.request_access,
            reservation_factory=lambda payload: InferenceReservation(config.state_dir, config.endpoint, payload["model"]),
            upstream_headers=headers, models_response=self.live_models,
            diagnostics=RequestMetrics(max_requests=1024, collect_sizes=False))

    def request_access(self, payload):
        reconcile_idle_inference(self.config, self.models)
        return model_access(self.config.state_dir)

    def _shared_state(self):
        # Directly constructed test/operator configs have no saved-settings source.
        config = refresh_profiles(self.config) if hasattr(self.config, '_source_path') else self.config
        self.models.config = config
        return shared_model_state(config, self.models.inventory(config.model))

    def live_models(self):
        with self._readiness_lock:
            state = self._shared_state()
        return {'object': 'list', 'data': provider_models(state), 'qode': state}

    def close(self):
        try:
            super().close()
        finally:
            if self._owns_models:
                self.models.adapter.close()
