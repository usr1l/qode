"""Coordinated fixed-upstream model forwarding for DeepSeek Harness."""

import os
import threading
from dataclasses import replace

from .coordination import model_access
from .http_relay import LocalHTTPRelay
from .inference_state import InferenceReservation
from .model_catalog import HarnessModelCatalog
from .models import ModelManager
from .model_profiles import apply_request_settings
from .profile_store import refresh_profiles
from .shared_model import shared_model_state, provider_models
from .state import prepare_state_directory


class ModelRelay(LocalHTTPRelay):
    def __init__(self, config, *, models=None, transform=None):
        prepare_state_directory(config.state_dir)
        self.config = config
        self._readiness_lock = threading.Lock()
        self.models = models if models is not None else ModelManager(config)
        self._owns_models = models is None
        try:
            with model_access(config.state_dir):
                inventory = self.models.inventory(config.model)
                current = shared_model_state(config, inventory)['model']
                selected = replace(config, model=current['id']) if current else config
                self.catalog = HarnessModelCatalog(selected, inventory)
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
                state = self.models.state(identifier, refresh=True)
            if not state.get("ready"):
                raise ValueError("Model is not ready. " + state.get("message", "Run qode load or select a loaded model."))
            verified_key = self.models.config.model_aliases.get(state.get('key'), state.get('key'))
            if state.get("identifier") != identifier or verified_key != current['key']:
                raise ValueError('The shared model changed before this request. Send the message again.')
            return apply_request_settings(payload, current['settings'])

        key = os.environ.get("QODE_MODEL_API_KEY")
        headers = {"Authorization": "Bearer " + key} if key else None
        super().__init__(config.endpoint, routes={
            ("POST", "/v1/responses"), ("POST", "/v1/chat/completions"),
            ("POST", "/v1/messages"), ("GET", "/v1/models")},
            transform=transform, prepare_request=prepare, request_context=lambda payload: model_access(config.state_dir),
            reservation_factory=lambda payload: InferenceReservation(config.state_dir, config.endpoint, payload["model"]),
            upstream_headers=headers, models_response=self.live_models)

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
