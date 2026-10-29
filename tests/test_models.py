import copy
import http.server
import json
import threading
import unittest

from local_harness.config import RuntimeConfig
from local_harness.models import LMStudioModels, ModelError, ModelManager


def model(key, quantization="Q4_K_M", **extra):
    return {"key": key, "display_name": key, "type": "llm", "format": "gguf",
            "quantization": {"name": quantization}, "max_context_length": 131072,
            "loaded_instances": [], "capabilities": {"reasoning": {"allowed_options": ["off", "on"], "default": "on"}}, **extra}


def instance(identifier, context=32768):
    return {"id": identifier, "config": {"context_length": context}}


class Backend:
    def __init__(self, models):
        self.models = models
        self.calls = []
        self.fail_load = False
        self.loaded_context = 32768

    def request(self, path, body=None):
        self.calls.append((path, body))
        if not path:
            return {"models": copy.deepcopy(self.models)}
        if path == "/unload":
            for entry in self.models:
                entry["loaded_instances"] = [i for i in entry["loaded_instances"] if i["id"] != body["instance_id"]]
            return {"instance_id": body["instance_id"]}
        if self.fail_load:
            raise ModelError("Fixture load failure")
        entry = next(m for m in self.models if m["key"] == body["model"])
        entry["loaded_instances"] = [instance("chosen-instance", self.loaded_context)]
        return {"instance_id": "chosen-instance"}


class ModelTests(unittest.TestCase):
    def manager(self, models):
        backend = Backend(models)
        return ModelManager(RuntimeConfig(), backend), backend

    def test_backend_accepts_language_models_regardless_of_quantization(self):
        manager, backend = self.manager([model("q4"), model("q8", "Q8_0", loaded_instances=[instance("existing-q8")]),
                                        model("embed", type="embedding")])
        self.assertEqual([m["key"] for m in manager.inventory("qwen")["models"]], ["q4", "q8"])
        self.assertEqual(manager.select("q8", "qwen")["model"], "existing-q8")
        for key in ("embed", "missing", "../model.gguf", [], "q4\n"):
            with self.assertRaises(ValueError):
                manager.select(key, "qwen")
        self.assertFalse(any(path for path, _ in backend.calls))

    def test_verified_aliases_share_one_row_and_keep_descriptor_effort_controls(self):
        base = model('base', display_name='Model Q4', loaded_instances=[instance('old-base', 8192)])
        preset = model('preset-medium', display_name='Model Medium', capabilities={
            'reasoning': {'allowed_options': ['off', 'low', 'medium', 'xhigh', 'on'], 'default': 'medium'}})
        backend = Backend([base, preset, model('other-model')])
        manager = ModelManager(RuntimeConfig(model_aliases={'preset-medium': 'base'}), backend)
        rows = manager.inventory('old-base')['models']
        self.assertEqual([m['key'] for m in rows], ['base', 'other-model'])
        self.assertEqual(rows[0]['name'], 'Model Q4')
        self.assertTrue(rows[0]['loaded'])
        self.assertEqual([o['label'] for o in rows[0]['reasoning']['options']], ['Off', 'On'])
        selected = manager.select('base', 'old-base')
        self.assertEqual(selected['model'], 'chosen-instance')
        self.assertEqual([o['value'] for o in selected['reasoning']['options']], ['none', 'low', 'medium', 'xhigh'])
        self.assertEqual(next(body['model'] for path, body in backend.calls if path == '/load'), 'preset-medium')
        self.assertEqual(manager.validate_effort('xhigh', 'chosen-instance'), 'xhigh')
        self.assertEqual(manager.inventory('chosen-instance')['models'][0]['name'], 'Model Q4')

    def test_unknown_aliases_and_invalid_alias_configuration_do_not_merge_models(self):
        manager, _ = self.manager([model('one'), model('another', display_name='one')])
        self.assertEqual(len(manager.inventory('one')['models']), 2)
        for aliases in ([], {'one': 'one'}, {'one': 'two', 'two': 'three'}, {'one': []}):
            with self.assertRaises(ValueError):
                RuntimeConfig(model_aliases=aliases)
        with self.assertRaisesRegex(ValueError, 'Select a model'):
            manager.validate_effort('medium', 'unknown-instance')

    def test_compatible_instance_is_reused_without_lifecycle_mutation(self):
        manager, backend = self.manager([model("q4", loaded_instances=[instance("qode")])])
        self.assertTrue(manager.inventory("qode")["models"][0]["selected"])
        self.assertEqual(manager.select("q4", "qode")["model"], "qode")
        self.assertFalse(any(path for path, _ in backend.calls))

    def test_replaces_selected_instance_before_loading_and_verifies_context(self):
        manager, backend = self.manager([model("old", loaded_instances=[instance("qode")]), model("new")])
        self.assertEqual(manager.select("new", "qode")["model"], "chosen-instance")
        changes = [(path, body) for path, body in backend.calls if path]
        self.assertEqual(changes[0], ("/unload", {"instance_id": "qode"}))
        self.assertEqual(changes[1][0], "/load")
        self.assertEqual(changes[1][1]["context_length"], 32768)
        self.assertEqual(manager.inventory("chosen-instance")["models"][1]["selected"], True)

    def test_target_with_insufficient_loaded_context_is_reloaded(self):
        manager, backend = self.manager([model("q4", loaded_instances=[instance("existing", 8192)])])
        self.assertEqual(manager.select("q4", "qode")["model"], "chosen-instance")
        self.assertEqual(backend.calls[1], ("/unload", {"instance_id": "existing"}))

    def test_small_context_and_unrelated_loaded_instances_have_no_side_effects(self):
        for models in ([model("small", max_context_length=8192)],
                       [model("q4"), model("other", loaded_instances=[instance("external")])]):
            manager, backend = self.manager(models)
            with self.assertRaises((ValueError, ModelError)):
                manager.select(models[0]["key"], "qode")
            self.assertFalse(any(path for path, _ in backend.calls))

    def test_failed_load_or_wrong_actual_context_is_not_success(self):
        for fail in (True, False):
            manager, backend = self.manager([model("old", loaded_instances=[instance("qode")]), model("new")])
            backend.fail_load = fail
            backend.loaded_context = 8192
            with self.assertRaisesRegex(ModelError, "previous selection is unchanged"):
                manager.select("new", "qode")
            self.assertEqual(backend.models[0]["loaded_instances"], [])
            self.assertEqual(len([p for p, _ in backend.calls if p == "/load"]), 1)
            with self.assertRaisesRegex(ModelError, "previous load has not been verified"):
                manager.select("new", "qode")
            self.assertEqual(len([p for p, _ in backend.calls if p == "/load"]), 1)
            backend.models[1]["loaded_instances"] = [instance("late-loaded")]
            self.assertEqual(manager.select("new", "qode")["model"], "late-loaded")

    def test_native_rest_transport_and_redirect_rejection(self):
        received = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                received.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"models": []}')

            def do_POST(self):
                received.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                self.send_response(302)
                self.send_header("Location", "https://untrusted.example")
                self.end_headers()

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            backend = LMStudioModels(f"http://127.0.0.1:{server.server_port}/v1")
            self.assertEqual(backend.request(""), {"models": []})
            with self.assertRaisesRegex(ModelError, "HTTP 302"):
                backend.request("/load", {"model": "q4"})
            self.assertEqual(received, ["/api/v1/models", ("/api/v1/models/load", {"model": "q4"})])
        finally:
            server.shutdown()
            server.server_close()
            worker.join(2)
