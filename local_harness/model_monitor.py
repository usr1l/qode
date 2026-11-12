"""Passive loaded-model updates for idle terminal interfaces."""

import threading

from .coordination import model_access
from .inference_state import reconcile_idle_inference
from .models import ModelManager
from .profile_store import refresh_profiles
from .shared_model import shared_model_state
from .state import prepare_state_directory


class ModelMonitor:
    def __init__(self, config, publish):
        self.config, self.publish = config, publish
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, name='qode-model-status', daemon=True)

    def start(self):
        prepare_state_directory(self.config.state_dir)
        self.thread.start()

    def _run(self):
        manager = ModelManager(self.config)
        try:
            while not self.stop.is_set():
                try:
                    config = refresh_profiles(self.config) if hasattr(self.config, '_source_path') else self.config
                    manager.config = config
                    reconcile_idle_inference(config, manager)
                    with model_access(config.state_dir):
                        state = shared_model_state(config, manager.inventory(config.model))
                except (OSError, ValueError, RuntimeError) as exc:
                    state = {'status': 'unavailable', 'model': None, 'models': [], 'message': str(exc)}
                if not self.stop.is_set():
                    self.publish(state)
                self.stop.wait(2)
        finally:
            manager.adapter.close()

    def close(self):
        self.stop.set()
        if self.thread.ident is not None:
            self.thread.join(timeout=5)
