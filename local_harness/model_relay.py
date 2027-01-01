"""Coordinated fixed-upstream model forwarding for DeepSeek Harness."""

import hashlib
import json
import math
import os
import re
import threading
from dataclasses import replace

from .compaction_relay import CompactionRelay
from .coordination import ModelAccessBusy, model_access
from .http_relay import LocalHTTPRelay
from .inference_state import InferenceReservation, reconcile_idle_inference
from .model_catalog import HarnessModelCatalog, MANAGED_INSTANCE_ID
from .model_transport import AdapterError
from .models import ModelError, ModelManager, switch_identity
from .config import MAX_OUTPUT_TOKENS
from .profile_store import refresh_profiles
from .request_metrics import RequestMetrics
from .shared_model import shared_model_state, provider_models
from .state import prepare_state_directory


MODEL_CHANGED = 'The shared model changed before this request. Send the message again.'


def model_binding(*, canonical_key, model_key, identifier, instance_reference, context):
    """Opaque comparison value for a local model snapshot. It grants no permissions."""
    parts = (canonical_key, model_key, identifier, instance_reference)
    if not all(isinstance(part, str) and part for part in parts) or type(context) is not int or context < 2:
        raise ValueError('Incomplete loaded model identity.')
    return hashlib.sha256(json.dumps([*parts, context], separators=(',', ':')).encode()).hexdigest()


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
            submitted = payload.pop('_qode_model_binding', None)
            if not isinstance(submitted, str) or not re.fullmatch(r'[0-9a-f]{64}', submitted):
                raise ValueError('Missing or invalid local model identity. Refresh before sending again.')
            identifier = payload.get("model")
            with self._readiness_lock:
                shared, binding = self._verified_state()
                current = shared['model']
                if current is None:
                    raise ModelAccessBusy(shared['message'])
                if submitted != binding or identifier != current['id']:
                    raise ModelAccessBusy(MODEL_CHANGED)
            context = current['contextWindow']
            reserved = self.compaction.take(payload, context)
            if transform:
                payload = transform(payload)
                if payload.get('model') != identifier or '_qode_model_binding' in payload:
                    raise ValueError(MODEL_CHANGED)
            return _request_settings(payload, current['settings'], context, reasoning=current['reasoning'],
                                     compaction_maximum=reserved)

        key = os.environ.get("QODE_MODEL_API_KEY")
        headers = {"Authorization": "Bearer " + key} if key else None
        super().__init__(config.endpoint, routes={
            ("POST", "/v1/responses"), ("POST", "/v1/chat/completions"),
            ("POST", "/v1/messages"), ("GET", "/v1/models"), ("GET", "/v1/qode-diagnostics")},
            prepare_request=prepare, request_context=self.request_access,
            reservation_factory=lambda payload: InferenceReservation(config.state_dir, config.endpoint, payload["model"]),
            upstream_headers=headers, models_response=self.live_models,
            diagnostics=RequestMetrics(max_requests=1024, collect_sizes=False))

    def request_access(self, payload):
        reconcile_idle_inference(self.config, self.models)
        return model_access(self.config.state_dir)

    def _verified_state(self):
        # Directly constructed test/operator configs have no saved-settings source.
        config = refresh_profiles(self.config) if hasattr(self.config, '_source_path') else self.config
        self.models.config = config
        inventory = self.models.inventory(config.model)
        state = shared_model_state(config, inventory)
        current = state['model']
        if current is None:
            return state, None
        # The public key may group native presets. Require the exact REST
        # member and the SDK's local reference from the same settings read.
        instance = next(item for row in inventory['models'] for item in row['instances'])
        try:
            snapshots = self.models.adapter.call('snapshot')
            if not isinstance(snapshots, list) or len(snapshots) != 1 or not isinstance(snapshots[0], dict):
                raise ModelAccessBusy(MODEL_CHANGED)
            identity = switch_identity(snapshots[0].get('info'))
        except (AdapterError, ModelError) as exc:
            raise ModelAccessBusy('Cannot verify the loaded model. Refresh LM Studio state.') from exc
        actual = snapshots[0].get('config')
        context = actual.get('contextLength') if isinstance(actual, dict) else None
        if (identity['identifier'] != current['id'] or identity['modelKey'] != instance['model_key']
                or type(context) is not int or context != current['contextWindow']):
            raise ModelAccessBusy(MODEL_CHANGED)
        binding = model_binding(canonical_key=current['key'], model_key=identity['modelKey'],
                                identifier=current['id'], instance_reference=identity['instanceReference'], context=context)
        return state, binding

    def live_models(self):
        with self._readiness_lock:
            state, binding = self._verified_state()
        result = {'object': 'list', 'data': provider_models(state), 'qode': state}
        if binding:
            result['_qode_model_binding'] = binding
        return result

    def close(self):
        try:
            super().close()
        finally:
            if self._owns_models:
                self.models.adapter.close()
