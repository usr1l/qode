"""Operational loader tests never import the SDK or contact a model service."""

from contextlib import contextmanager
import copy
import importlib.util
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/load_model.py"
spec = importlib.util.spec_from_file_location("model_loader", SCRIPT)
loader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(loader)


class FakeBackend:
    def __init__(self, settings, model_key, loaded=False):
        self.alias = settings.model
        self.model = object()
        self.info = {"identifier": self.alias, "modelKey": model_key}
        self.config = loader.profile(settings, 0.22)
        self.extra = dict(loader.EXTRA_FIELDS)
        self.loaded = [(self.model, self.info)] if loaded else []
        self.calls = []
        self.host = None

    @contextmanager
    def factory(self, host):
        self.host = host
        yield self

    def list_loaded(self):
        return self.loaded

    def snapshot(self, model):
        return self.info, self.config, self.extra

    def load(self, model_key, alias, config, ttl):
        self.calls.append((model_key, alias, config, ttl))
        self.loaded = [(self.model, self.info)]
        return self.model


class ModelLoaderTests(unittest.TestCase):
    def setUp(self):
        self.settings = RuntimeConfig(endpoint="http://172.17.240.1:1234/v1", model="test-alias")
        self.model_key = "publisher/test-medium"
        self.messages = []

    def emit(self, message, **kwargs):
        self.messages.append(message)

    def run_loader(self, backend, **kwargs):
        return loader.load_model(self.settings, self.model_key, backend_factory=backend.factory, emit=self.emit, **kwargs)

    def test_load_uses_profile_then_reuses_without_second_load(self):
        backend = FakeBackend(self.settings, self.model_key)
        first = self.run_loader(backend)
        second = self.run_loader(backend)
        self.assertEqual(first["status"], "loaded")
        self.assertEqual(second["status"], "reused")
        self.assertFalse(second["ttl_applied"])
        self.assertEqual(backend.host, "172.17.240.1:1234")
        self.assertEqual(len(backend.calls), 1)
        key, alias, config, ttl = backend.calls[0]
        self.assertEqual((key, alias, ttl), (self.model_key, "test-alias", None))
        self.assertIsNone(first["ttl_seconds"])
        self.assertFalse(first["idle_unload_enabled"])
        self.assertTrue(any("idle unloading disabled" in message for message in self.messages))
        self.assertEqual(config, {
            "contextLength": 32768, "gpu": {"ratio": 0.22}, "flashAttention": True,
            "evalBatchSize": 2048, "offloadKVCacheToGpu": True,
            "llamaKCacheQuantizationType": "q8_0", "llamaVCacheQuantizationType": "q8_0",
        })
        self.assertTrue(self.messages[0].startswith("Loading "))

    def test_explicit_idle_timer_and_zero_disable_are_forwarded_correctly(self):
        for requested, expected in ((0, None), (120, 120), (3600, 3600)):
            with self.subTest(ttl=requested):
                backend = FakeBackend(self.settings, self.model_key)
                result = self.run_loader(backend, ttl=requested)
                self.assertEqual(backend.calls[0][3], expected)
                self.assertEqual(result["ttl_seconds"], expected)
                self.assertEqual(result["idle_unload_enabled"], expected is not None)
                # Reuse must never claim it has changed the running instance's timer.
                reused = self.run_loader(backend, ttl=0)
                self.assertFalse(reused["ttl_applied"])
                self.assertEqual(len(backend.calls), 1)

    def test_sdk_receives_explicit_none_instead_of_its_one_hour_default(self):
        from unittest.mock import Mock
        client = Mock()
        backend = loader.SdkBackend(client, None, None)
        with patch.object(loader, "extra_load_fields"):
            backend.load(self.model_key, "test-alias", {}, None)
        client.llm.load_new_instance.assert_called_once_with(self.model_key, "test-alias", config={}, ttl=None)

    def test_conflicting_alias_model_or_configuration_never_loads(self):
        for change in ("model", "context", "gpu", "cache", "parallel", "speculation", "unverifiable"):
            with self.subTest(change=change):
                backend = FakeBackend(self.settings, self.model_key, loaded=True)
                if change == "model":
                    backend.info["modelKey"] = "different/model"
                elif change == "context":
                    backend.config["contextLength"] = 131072
                elif change == "gpu":
                    backend.config["gpu"] = {"ratio": 1.0}
                elif change == "cache":
                    backend.config["llamaKCacheQuantizationType"] = "f16"
                elif change == "parallel":
                    backend.extra["llm.load.numParallelSessions"] = 4
                elif change == "speculation":
                    backend.extra["llm.load.llama.speculativeDecoding.draftMtp"] = True
                else:
                    backend.extra.clear()
                with self.assertRaisesRegex(loader.LoaderError, "No model was unloaded"):
                    self.run_loader(backend)
                self.assertEqual(backend.calls, [])

    def test_other_loaded_model_blocks_new_copy(self):
        backend = FakeBackend(self.settings, self.model_key, loaded=True)
        backend.info["identifier"] = "another-alias"
        with self.assertRaisesRegex(loader.LoaderError, "will not add another copy"):
            self.run_loader(backend)
        self.assertEqual(backend.calls, [])

    def test_post_load_mismatch_is_reported_without_automatic_unload(self):
        backend = FakeBackend(self.settings, self.model_key)
        backend.extra.clear()
        with self.assertRaisesRegex(loader.LoaderError, "cannot be verified"):
            self.run_loader(backend)
        self.assertEqual(len(backend.calls), 1)
        self.assertEqual(len(backend.loaded), 1)

    def test_invalid_transport_and_options_fail_before_connection(self):
        backend = FakeBackend(self.settings, self.model_key)
        for endpoint in ("https://127.0.0.1:1234/v1", "http://127.0.0.1:1234/custom/v1"):
            settings = RuntimeConfig(endpoint=endpoint)
            with self.subTest(endpoint=endpoint), self.assertRaises(loader.LoaderError):
                loader.load_model(settings, self.model_key, backend_factory=backend.factory)
        for kwargs in ({"gpu_ratio": float("nan")}, {"gpu_ratio": 1.1}, {"ttl": -1},
                       {"ttl": True}, {"ttl": 1.5}, {"ttl": 604801}):
            with self.subTest(kwargs=kwargs), self.assertRaises(loader.LoaderError):
                self.run_loader(backend, **kwargs)
        self.assertIsNone(backend.host)

    def test_private_patch_is_restored_after_failure(self):
        class Stack:
            def __init__(self, data):
                self.data = data

            def to_dict(self):
                return copy.deepcopy(self.data)

            @classmethod
            def _from_any_dict(cls, data):
                return cls(data)

        def original(config, config_type):
            return Stack({"layers": [{"config": {"fields": [
                {"key": "llm.load.contextLength", "value": 32768},
                {"key": "llm.load.numParallelSessions", "value": 4},
            ]}}]})
        api = SimpleNamespace(load_config_to_kv_config_stack=original)
        with self.assertRaisesRegex(RuntimeError, "simulated load failure"):
            with loader.extra_load_fields(api, Stack):
                fields = api.load_config_to_kv_config_stack({}, None).to_dict()["layers"][-1]["config"]["fields"]
                self.assertEqual(len(fields), 4)
                values = {field["key"]: field["value"] for field in fields}
                self.assertEqual(values["llm.load.numParallelSessions"], 1)
                self.assertIs(values["llm.load.llama.speculativeDecoding.draftMtp"], False)
                self.assertIs(values["llm.load.llama.speculativeDecoding.draftSimple"], False)
                raise RuntimeError("simulated load failure")
        self.assertIs(api.load_config_to_kv_config_stack, original)

    def test_help_requires_no_sdk_or_configuration(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--model-key", result.stdout)
        self.assertIn("--config", result.stdout)
        self.assertIn("default 0 disables idle unloading", " ".join(result.stdout.split()))

    def test_sdk_version_mismatch_is_actionable_without_connection(self):
        with patch.object(loader.metadata, "version", return_value="99.0.0"):
            with self.assertRaisesRegex(loader.LoaderError, "requires lmstudio==1.5.0"):
                with loader.connect_sdk("127.0.0.1:1234"):
                    self.fail("must not connect")


if __name__ == "__main__":
    unittest.main()
