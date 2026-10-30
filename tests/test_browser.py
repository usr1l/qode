import json
import threading
import unittest
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

from server import HarnessServer
from local_harness.network import NetworkPolicy
from local_harness.runtime import CancelledError
from local_harness.permissions import validate_mode
from local_harness.models import ModelManager
from local_harness.config import RuntimeConfig
from local_harness.coordination import ACTIVE_MODEL_PHASES, model_access
from test_models import Backend, FakeAdapter, healthy_host, model, instance


class FakeRuntime:
    def __init__(self):
        self.calls = []
        self.network = None
        self.permission_mode = 'full-access'
        self.decisions = []
        self.model = "fixture"
        self.reasoning_effort = "medium"

    def status(self):
        return {"ready": True, "busy": False, "version": "0.163.0", "model": self.model,
                "permission_mode": self.permission_mode, "reasoning_effort": self.reasoning_effort}

    def set_model(self, value, *, reasoning_effort=None):
        self.model = value
        self.reasoning_effort = reasoning_effort or self.reasoning_effort

    def set_reasoning_effort(self, effort):
        self.reasoning_effort = effort

    def set_permission_mode(self, mode):
        self.permission_mode = validate_mode(mode)

    def resolve_approval(self, request_id, decision):
        if decision not in ('accept', 'decline', 'cancel'):
            raise ValueError('Invalid approval decision')
        self.decisions.append((request_id, decision))

    def chat(self, prompt, instructions, session_id=None, images=None, cancel_event=None):
        if cancel_event is not None and cancel_event.is_set():
            raise CancelledError("Request cancelled before model submission.")
        self.calls.append((prompt, instructions, session_id, images))
        return {"text": "fixture answer", "session_id": session_id or "fixture-session"}

    def set_network_access(self, enabled):
        self.network = enabled

    def cancel(self):
        return True

    def list_threads(self, cursor=None):
        return {"threads": [{"id": "fixture-session", "title": "Earlier chat"}], "next_cursor": cursor}

    def read_thread(self, session_id):
        if session_id != "fixture-session":
            raise ValueError("Invalid conversation")
        return {"id": session_id, "title": "Earlier chat", "messages": [{"role": "user", "text": "Earlier message"}]}


class BrowserIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.config = RuntimeConfig(state_dir=self.temp.name)
        self.runtime = FakeRuntime()
        self.runtime.config = self.config
        self.network = NetworkPolicy("auto", probe=lambda: False)
        self.server = HarnessServer(("127.0.0.1", 0), self.runtime, self.network)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.origin = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        if self.server._model_operations:
            self.server._model_operations.close()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)
        self.temp.cleanup()

    def request(self, route, body=None, origin=None):
        headers = {"Content-Type": "application/json", "Origin": origin or self.origin}
        request = Request(self.origin + route, headers=headers,
                          data=None if body is None else json.dumps(body).encode())
        try:
            response = urlopen(request, timeout=3)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.load(response)

    def test_chat_uses_native_session_without_truncated_history(self):
        code, result = self.request("/chat", {"prompt": "first", "instructions": "brief"})
        self.assertEqual(code, 200)
        self.request("/chat", {"prompt": "second", "session_id": result["session_id"]})
        self.assertEqual(self.runtime.calls[1], ("second", "", "fixture-session", []))
        self.assertFalse(self.runtime.network)

    def test_interruption_returns_partial_text_and_same_session(self):
        error = CancelledError("Chat interrupted", session_id="saved-session", partial_text="Partial reply", interruption="native")
        with patch.object(self.runtime, "chat", side_effect=error):
            code, result = self.request("/chat", {"prompt": "long task"})
        self.assertEqual(code, 409)
        self.assertEqual(result["session_id"], "saved-session")
        self.assertEqual(result["partial_text"], "Partial reply")
        self.assertEqual(result["interruption"], "native")

    def test_cross_origin_cannot_chat_cancel_or_change_network(self):
        for route, body in [("/chat", {"prompt": "x"}), ("/cancel", {}), ("/network", {"mode": "offline"}),
                            ('/permissions', {'mode': 'full-access'}), ('/approval', {'id': 'x', 'decision': 'accept'}),
                            ('/model', {'key': 'q4'}), ('/effort', {'effort': 'none'}),
                            ('/model/preflight', {'key': 'q4'}), ('/model/cancel', {'id': 'x'}), ('/model/reconcile', {'id': 'x'})]:
            code, _ = self.request(route, body, origin="https://untrusted.example")
            self.assertEqual(code, 403)
        self.assertEqual(self.runtime.calls, [])
        self.assertEqual(self.runtime.decisions, [])

    def test_model_inventory_includes_all_language_quantizations(self):
        backend = Backend([model('q4'), model('q5', 'Q5_K_M'), model('q8', 'Q8_K_XL'),
                           model('bf16', 'BF16'), model('embedding', type='embedding')])
        self.server.models = ModelManager(self.config, backend, FakeAdapter(backend), healthy_host)
        code, inventory = self.request('/models')
        self.assertEqual(code, 200)
        self.assertEqual([(row['key'], row['quantization']) for row in inventory['models']],
                         [('q4', 'Q4_K_M'), ('q5', 'Q5_K_M'), ('q8', 'Q8_K_XL'), ('bf16', 'BF16')])
        self.assertTrue(all(row['available'] for row in inventory['models']))
        self.assertEqual(self.server.models.adapter.calls, [])
        self.assertFalse(any(path for path, _ in backend.calls))

    def test_model_routes_validate_selection_and_keep_history(self):
        backend = Backend([model('q4', loaded_instances=[instance('loaded-q4')]), model('q8', 'Q8_0')])
        self.server.models = ModelManager(self.config, backend, FakeAdapter(backend), healthy_host)
        self.assertEqual([m['key'] for m in self.request('/models')[1]['models']], ['q4', 'q8'])
        for body in ({'key': ''}, {'key': []}, {'key': 'q4\n'},
                     {'key': 'q4', 'endpoint': 'https://untrusted.example'}, []):
            self.assertEqual(self.request('/model', body)[0], 400)
        code, job = self.request('/model', {'key': 'missing'})
        self.assertEqual(code, 202)
        failed = self.wait_model()['model_operation']
        self.assertEqual(failed['id'], job['id'])
        self.assertEqual(failed['phase'], 'failed')
        self.assertFalse(any(action in ('load', 'unload') for action, _ in self.server.models.adapter.calls))
        self.assertEqual(self.runtime.model, 'fixture')
        self.runtime.reasoning_effort = 'xhigh'  # Binary model selects its supported default.
        code, job = self.request('/model', {'key': 'q4'})
        self.assertEqual(code, 202)
        self.wait_model()
        self.assertEqual(self.runtime.reasoning_effort, 'medium')
        self.assertEqual(self.request('/status')[1]['model'], 'loaded-q4')
        self.assertEqual(self.request('/thread?id=fixture-session')[1]['messages'][0]['text'], 'Earlier message')

    def test_effort_changes_without_switching_model_and_validates_capabilities(self):
        backend = Backend([model('q4', loaded_instances=[instance('fixture')])])
        self.server.models = ModelManager(self.config, backend, FakeAdapter(backend), healthy_host)
        self.assertEqual(self.request('/effort', {'effort': 'none'}), (200, {'reasoning_effort': 'none'}))
        self.assertEqual(self.runtime.model, 'fixture')
        self.assertFalse(any(path for path, _ in backend.calls))
        for body in ({'effort': 'xhigh'}, {'effort': 'invalid'}, {'effort': []},
                     {'effort': 'medium', 'model': 'q4'}, []):
            self.assertEqual(self.request('/effort', body)[0], 400)
        self.assertEqual(self.runtime.reasoning_effort, 'none')

    def wait_model(self):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            state = self.request('/status')[1]
            if state['model_operation']['phase'] not in ACTIVE_MODEL_PHASES: return state
            time.sleep(.01)
        self.fail('Model operation did not finish')

    def test_loading_reservation_blocks_other_mutations_and_reload(self):
        backend = Backend([model('q4')])
        adapter = FakeAdapter(backend); adapter.release.clear()
        self.server.models = ModelManager(self.config, backend, adapter, healthy_host)
        code, job = self.request('/model', {'key': 'q4'})
        self.assertEqual(code, 202); self.assertTrue(adapter.entered.wait(1))
        try:
            state = self.request('/status')[1]
            self.assertTrue(state['busy'])
            self.assertEqual(state['model_operation']['phase'], 'loading')
            self.assertFalse(self.server.begin_reload())
            for route, body in [('/chat', {'prompt': 'blocked'}), ('/model', {'key': 'q4'}),
                                ('/effort', {'effort': 'none'}), ('/permissions', {'mode': 'read-only'}),
                                ('/network', {'mode': 'offline'})]:
                self.assertEqual(self.request(route, body)[0], 409)
            self.assertEqual(self.request('/model/cancel', {'id': 'old-job'})[0], 400)
            self.assertEqual(self.request('/model/cancel', {'id': job['id']})[0], 200)
            self.assertEqual(self.wait_model()['model_operation']['phase'], 'cancelled')
        finally:
            adapter.release.set()
        self.assertEqual(self.runtime.calls, [])

    def test_model_start_returns_before_inventory_and_can_be_cancelled(self):
        entered, release = threading.Event(), threading.Event()
        class SlowBackend(Backend):
            def request(self, path, body=None):
                entered.set()
                release.wait(5)
                return super().request(path, body)
        backend = SlowBackend([model('q4')])
        adapter = FakeAdapter(backend)
        self.server.models = ModelManager(self.config, backend, adapter, healthy_host)
        worker, results = self.start_request('/model', {'key': 'q4'})
        try:
            self.assertTrue(entered.wait(1))
            worker.join(1)
            self.assertFalse(worker.is_alive(), 'The operation ID must arrive before provider inventory finishes')
            code, job = results[0]
            self.assertEqual(code, 202)
            state = self.request('/status')[1]
            self.assertEqual(state['model_operation']['id'], job['id'])
            self.assertEqual(state['model_operation']['phase'], 'preparing')
            self.assertTrue(state['busy'])
            code, cancelled = self.request('/model/cancel', {'id': job['id']})
            self.assertEqual(code, 200)
            self.assertTrue(cancelled['cancel_requested'])
            self.assertFalse(release.is_set())
        finally:
            release.set()
            worker.join(3)
        self.assertEqual(self.wait_model()['model_operation']['phase'], 'cancelled')
        self.assertFalse(any(action in ('load', 'unload') for action, _ in adapter.calls))
        self.assertEqual(self.runtime.calls, [])

    def test_model_readiness_is_separate_from_codex_and_prevents_submission(self):
        backend=Backend([model('q4')]); self.server.models=ModelManager(self.config,backend,FakeAdapter(backend),healthy_host)
        state=self.request('/status')[1]
        self.assertTrue(state['ready']); self.assertFalse(state['model_state']['ready'])
        self.assertEqual(self.request('/chat', {'prompt':'do not submit'})[0],502)
        self.assertEqual(self.runtime.calls,[])

    def test_external_model_change_rejects_chat_then_releases_reservation(self):
        with model_access(self.config.state_dir, exclusive=True):
            code, result = self.request('/chat', {'prompt': 'blocked by model change'})
            self.assertEqual(code, 409)
            self.assertIn('model change', result['error'])
            self.assertEqual(self.runtime.calls, [])
        self.assertFalse(self.server.status()['busy'])
        self.assertEqual(self.request('/chat', {'prompt': 'after model change'})[0], 200)

    def test_cancel_and_status_remain_available_during_model_readiness_probe(self):
        backend=Backend([model('q4')]); self.server.models=ModelManager(self.config,backend,FakeAdapter(backend),healthy_host)
        entered,release=threading.Event(),threading.Event()
        def state(*args,**kwargs):
            entered.set();release.wait(3);return {'ready':True}
        self.server.models.state=state
        worker,results=self.start_request('/chat',{'prompt':'cancel before model verification'})
        try:
            self.assertTrue(entered.wait(1))
            self.assertEqual(self.request('/status')[1]['active_progress']['phase'],'checking_model')
            self.assertEqual(self.request('/cancel',{})[1],{'cancelled':True})
        finally:
            release.set();worker.join(3)
        self.assertEqual(results[0][0],409)
        self.assertEqual(self.runtime.calls,[])

    def test_permissions_use_explicit_controls_and_survive_page_reads(self):
        self.assertEqual(self.request('/status')[1]['permission_mode'], 'full-access')
        self.assertEqual(self.request('/permissions', {'mode': 'read-only'})[0], 200)
        self.assertEqual(self.request('/status')[1]['permission_mode'], 'read-only')
        for body in ({'mode': 'invalid'}, {'mode': 'full-access', 'extra': True}, []):
            self.assertEqual(self.request('/permissions', body)[0], 400)
        self.assertEqual(self.request('/chat', {'prompt': 'x', 'permission_mode': 'full-access'})[0], 400)
        self.assertEqual(self.runtime.permission_mode, 'read-only')
        self.assertEqual(self.request('/approval', {'id': 'fixture', 'decision': 'accept'})[0], 200)
        self.assertEqual(self.request('/approval', {'id': 'fixture', 'decision': 'invalid'})[0], 400)
        self.assertEqual(self.runtime.decisions, [('fixture', 'accept')])

    def test_untrusted_image_url_and_unknown_fields_never_reach_runtime(self):
        for body in [{"prompt": "x", "images": ["https://example.com/image.jpg"]},
                     {"prompt": "x", "endpoint": "https://example.com"},
                     {"prompt": "x", "reasoning_effort": "xhigh"},
                     {"prompt": ""}, []]:
            self.assertEqual(self.request("/chat", body)[0], 400)
        self.assertEqual(self.runtime.calls, [])

    def test_network_failure_keeps_chat_available_and_offline_skips_probe(self):
        code, state = self.request("/status")
        self.assertEqual((code, state["network"]["effective"]), (200, "offline"))
        self.assertEqual(self.request("/chat", {"prompt": "local"})[0], 200)
        self.assertEqual(self.request("/network", {"mode": "offline"})[0], 200)
        self.assertEqual(self.request("/network", {"mode": "invalid"})[0], 400)

    def start_request(self, route, body):
        results = []
        worker = threading.Thread(target=lambda: results.append(self.request(route, body)), daemon=True)
        worker.start()
        return worker, results

    def test_cancel_during_connectivity_probe_prevents_model_submission(self):
        entered, release = threading.Event(), threading.Event()

        def probe():
            entered.set()
            release.wait(2)
            return True

        self.server.network = NetworkPolicy("auto", probe=probe)
        worker, results = self.start_request("/chat", {"prompt": "cancel before inference"})
        try:
            self.assertTrue(entered.wait(1))
            state = self.request("/status")[1]
            self.assertTrue(state["busy"])
            self.assertEqual(state["active_progress"]["phase"], "checking_network")
            self.assertEqual(self.request("/cancel", {})[1], {"cancelled": True})
            self.assertTrue(self.request("/status")[1]["cancel_requested"])
        finally:
            release.set()
            worker.join(3)
        self.assertEqual(results[0][0], 409)
        self.assertEqual(self.runtime.calls, [])
        self.assertFalse(self.request("/status")[1]["busy"])
        self.assertEqual(self.request("/chat", {"prompt": "next request"})[0], 200)

    def test_cancel_between_preflight_and_native_start_is_retained(self):
        entered, release = threading.Event(), threading.Event()
        original_chat = self.runtime.chat

        def delayed_chat(*args, **kwargs):
            entered.set()
            release.wait(2)
            return original_chat(*args, **kwargs)

        self.runtime.chat = delayed_chat
        worker, results = self.start_request("/chat", {"prompt": "cancel at startup"})
        try:
            self.assertTrue(entered.wait(1))
            self.assertEqual(self.request("/cancel", {})[1], {"cancelled": True})
        finally:
            release.set()
            worker.join(3)
        self.assertEqual(results[0][0], 409)
        self.assertEqual(self.runtime.calls, [])

    def test_network_change_and_second_chat_cannot_race_reserved_request(self):
        entered, release = threading.Event(), threading.Event()
        original_chat = self.runtime.chat
        self.server.network = NetworkPolicy("auto", probe=lambda: True)

        def delayed_chat(*args, **kwargs):
            entered.set()
            release.wait(2)
            return original_chat(*args, **kwargs)

        self.runtime.chat = delayed_chat
        worker, results = self.start_request("/chat", {"prompt": "first"})
        try:
            self.assertTrue(entered.wait(1))
            self.assertEqual(self.request("/network", {"mode": "offline"})[0], 409)
            self.assertEqual(self.request('/permissions', {'mode': 'read-only'})[0], 409)
            self.assertEqual(self.request("/chat", {"prompt": "second"})[0], 409)
            self.assertTrue(self.runtime.network)
            self.assertEqual(self.server.network.status()["mode"], "auto")
        finally:
            release.set()
            worker.join(3)
        self.assertEqual(results[0][0], 200)
        self.assertEqual(len(self.runtime.calls), 1)
        self.assertEqual(self.request("/network", {"mode": "offline"})[0], 200)
        self.assertEqual(self.request("/chat", {"prompt": "after switch"})[0], 200)
        self.assertFalse(self.runtime.network)

    def test_failed_preflight_releases_request_reservation(self):
        def broken_probe():
            raise OSError("fixture connectivity failure")

        self.server.network = NetworkPolicy("auto", probe=broken_probe)
        self.assertEqual(self.request("/chat", {"prompt": "first"})[0], 400)
        self.assertEqual(self.runtime.calls, [])
        self.assertEqual(self.request("/network", {"mode": "offline"})[0], 200)
        self.assertEqual(self.request("/chat", {"prompt": "recovery"})[0], 200)

    def test_cancel_is_explicit_and_health_identifies_checkout(self):
        self.assertEqual(self.request("/cancel", {})[1], {"cancelled": True})
        health = self.request("/health")[1]
        self.assertEqual(health["application"], "local-llm-harness")
        self.assertTrue(health["checkout"].endswith("local-llm-harness"))

    def test_sidebar_history_routes_and_reload_version_do_not_run_inference(self):
        self.assertEqual(self.request("/threads")[1]["threads"][0]["title"], "Earlier chat")
        self.assertEqual(self.request("/threads?cursor=older")[1]["next_cursor"], "older")
        self.assertEqual(self.request("/thread?id=fixture-session")[1]["messages"][0]["text"], "Earlier message")
        self.assertEqual(self.request("/thread?id=../../other")[0], 400)
        version = self.request("/version")[1]
        self.assertFalse(version["reload_enabled"])
        self.assertEqual(len(version["revision"]), 64)
        self.assertEqual(self.runtime.calls, [])
        for route in ("/", "/assets/app.js", "/assets/workspace.js", "/assets/permissions.js", "/assets/composer.js", "/assets/styles.css"):
            with urlopen(self.origin + route, timeout=3) as response:
                self.assertEqual(response.status, 200)
                self.assertTrue(response.read())
        self.assertEqual(self.request("/assets/../local_harness/config.py")[0], 404)

    def test_reload_is_deferred_during_preflight_and_reserves_idle_server(self):
        entered, release = threading.Event(), threading.Event()
        def probe():
            entered.set()
            release.wait(2)
            return False
        self.server.network = NetworkPolicy("auto", probe=probe)
        worker, results = self.start_request("/chat", {"prompt": "active turn"})
        try:
            self.assertTrue(entered.wait(1))
            self.assertFalse(self.server.begin_reload())
        finally:
            release.set()
            worker.join(3)
        self.assertEqual(results[0][0], 200)
        self.assertTrue(self.server.begin_reload())
        self.assertEqual(self.request("/chat", {"prompt": "cannot start while reloading"})[0], 409)


class NetworkPolicyTests(unittest.TestCase):
    def test_offline_never_probes(self):
        def forbidden():
            raise AssertionError("offline mode performed a probe")
        policy = NetworkPolicy("offline", probe=forbidden)
        self.assertEqual(policy.status(refresh=True)["effective"], "offline")

    def test_auto_detects_loss_and_recovery(self):
        moment = [0]
        connectivity = [True]
        policy = NetworkPolicy("auto", probe=lambda: connectivity[0], clock=lambda: moment[0])
        self.assertEqual(policy.status(refresh=True)["effective"], "online")
        connectivity[0] = False
        moment[0] = 31
        self.assertEqual(policy.status(refresh=True)["effective"], "offline")
        connectivity[0] = True
        moment[0] = 62
        self.assertEqual(policy.status(refresh=True)["effective"], "online")


if __name__ == "__main__":
    unittest.main()
