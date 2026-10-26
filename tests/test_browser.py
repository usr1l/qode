import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

from flight_chat import HarnessServer
from local_harness.network import NetworkPolicy
from local_harness.runtime import CancelledError


class FakeRuntime:
    def __init__(self):
        self.calls = []
        self.network = None

    def status(self):
        return {"ready": True, "busy": False, "version": "0.163.0", "model": "fixture"}

    def chat(self, prompt, instructions, session_id=None, images=None, cancel_event=None):
        if cancel_event is not None and cancel_event.is_set():
            raise CancelledError("Request cancelled before model submission.")
        self.calls.append((prompt, instructions, session_id, images))
        return {"text": "fixture answer", "session_id": session_id or "fixture-session"}

    def set_network_access(self, enabled):
        self.network = enabled

    def cancel(self):
        return True


class BrowserIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.runtime = FakeRuntime()
        self.network = NetworkPolicy("auto", probe=lambda: False)
        self.server = HarnessServer(("127.0.0.1", 0), self.runtime, self.network)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.origin = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)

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
        for route, body in [("/chat", {"prompt": "x"}), ("/cancel", {}), ("/network", {"mode": "offline"})]:
            code, _ = self.request(route, body, origin="https://untrusted.example")
            self.assertEqual(code, 403)
        self.assertEqual(self.runtime.calls, [])

    def test_untrusted_image_url_and_unknown_fields_never_reach_runtime(self):
        for body in [{"prompt": "x", "images": ["https://example.com/image.jpg"]},
                     {"prompt": "x", "endpoint": "https://example.com"},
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
