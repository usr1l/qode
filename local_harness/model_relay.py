"""Coordinated fixed-upstream model forwarding for DeepSeek Harness."""

import os
import threading

from .coordination import model_access
from .http_relay import LocalHTTPRelay
from .inference_state import InferenceReservation
from .model_catalog import HarnessModelCatalog
from .models import ModelManager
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
                self.catalog = HarnessModelCatalog(config, self.models.inventory(config.model))
        except Exception:
            if self._owns_models:
                self.models.adapter.close()
            raise

        def ready(payload):
            identifier = payload.get("model")
            key = self.catalog.require_loaded(identifier)
            with self._readiness_lock:
                state = self.models.state(identifier, refresh=True)
            if not state.get("ready"):
                raise ValueError("Model is not ready. " + state.get("message", "Run qode load or select a loaded model.") +
                                 " Restart this interface after loading and select the loaded model.")
            if state.get("identifier") != identifier or state.get("key") != key:
                raise ValueError("The model instance changed. Restart this interface to refresh its catalog.")

        key = os.environ.get("QODE_MODEL_API_KEY")
        headers = {"Authorization": "Bearer " + key} if key else None
        super().__init__(config.endpoint, routes={
            ("POST", "/v1/responses"), ("POST", "/v1/chat/completions"),
            ("POST", "/v1/messages"), ("GET", "/v1/models")},
            transform=transform, before_request=ready, request_context=lambda payload: model_access(config.state_dir),
            reservation_factory=lambda payload: InferenceReservation(config.state_dir, config.endpoint, payload["model"]),
            upstream_headers=headers, models_response=self.catalog.openai_models)

    def close(self):
        try:
            super().close()
        finally:
            if self._owns_models:
                self.models.adapter.close()
