"""Test-only coordinated transport fixture."""

import os

from local_harness.coordination import model_access
from local_harness.http_relay import LocalHTTPRelay
from local_harness.inference_state import InferenceReservation
from local_harness.models import ModelManager
from local_harness.state import prepare_state_directory


class ExternalModelRelay(LocalHTTPRelay):
    def __init__(self, config, *, models=None, transform=None):
        prepare_state_directory(config.state_dir)
        self.config = config
        self.models = models if models is not None else ModelManager(config)
        self._owns_models = models is None

        def ready(payload):
            if payload.get("model") != config.model:
                raise ValueError("This terminal is configured for a different model. Restart it with the selected model.")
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
