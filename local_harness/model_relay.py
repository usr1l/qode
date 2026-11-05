"""Coordinated fixed-upstream model forwarding for DeepSeek Harness."""

import os
import threading

from .coordination import model_access
from .http_relay import LocalHTTPRelay
from .inference_state import InferenceReservation
from .models import ModelManager
from .state import prepare_state_directory


class ModelRelay(LocalHTTPRelay):
    def __init__(self, config, *, models=None, transform=None):
        prepare_state_directory(config.state_dir)
        self.config = config
        self._readiness_lock = threading.Lock()
        self.models = models if models is not None else ModelManager(config)
        self._owns_models = models is None

        def ready(payload):
            if payload.get("model") != config.model:
                raise ValueError("This client is configured for a different model. Restart it with the selected model.")
            with self._readiness_lock:
                state = self.models.state(config.model, refresh=True)
            if not state.get("ready"):
                raise ValueError("Model is not ready. " + state.get("message", "Run qode load or select a loaded model."))

        key = os.environ.get("QODE_MODEL_API_KEY")
        headers = {"Authorization": "Bearer " + key} if key else None
        super().__init__(config.endpoint, routes={
            ("POST", "/v1/responses"), ("POST", "/v1/chat/completions"),
            ("POST", "/v1/messages"), ("GET", "/v1/models")},
            transform=transform, before_request=ready, request_context=lambda payload: model_access(config.state_dir),
            reservation_factory=lambda payload: InferenceReservation(config.state_dir, config.endpoint, config.model),
            upstream_headers=headers)

    def close(self):
        try:
            super().close()
        finally:
            if self._owns_models:
                self.models.adapter.close()
