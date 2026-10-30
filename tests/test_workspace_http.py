"""Workspace endpoints share existing origin protection and active reservations."""

from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_browser
from local_harness.runtime import Runtime, CancelledError
from local_harness.workspaces import WorkspaceStore
from local_harness.config import RuntimeConfig
from test_files import FakeOCR, pdf


class WorkspaceHTTPTests(unittest.TestCase):
    setUp = test_browser.BrowserIntegrationTests.setUp
    tearDown = test_browser.BrowserIntegrationTests.tearDown
    request = test_browser.BrowserIntegrationTests.request

    def test_cancelled_turn_returns_final_partial_file_activity(self):
        activity = [{"handle": "owned", "tool": "read_file", "status": "cancelled", "result": {"partial": True}}]
        status = self.runtime.status
        with patch.object(self.runtime, "status", side_effect=lambda: {**status(), "file_activity": activity}), \
                patch.object(self.runtime, "chat", side_effect=CancelledError("Interrupted")):
            code, result = self.request("/chat", {"prompt": "read fixture"})
        self.assertEqual(code, 409)
        self.assertEqual(result["file_activity"], activity)

    def test_page_ocr_is_async_frozen_and_cancellable_without_a_chat_turn(self):
        root = Path(self.temp.name)
        source = root / "mixed.pdf"
        pdf(source, [("Native text", True)])
        config = RuntimeConfig(state_dir=str(root / "private"), model="fixture")
        runtime = Runtime(config)
        adapter = FakeOCR(delay=.5)
        self.server.runtime = runtime
        self.server.models = SimpleNamespace(config=config, adapter=adapter, _state_cache=None,
                                            state=lambda *a, **k: {"ready": True, "identifier": "fixture"})
        code, pending = self.request("/workspace/ocr", {"path": str(source), "page": 1, "request_id": "ocr-1"})
        self.assertEqual(code, 202)
        self.assertEqual(pending["status"], "pending")
        self.assertEqual(self.request("/workspace/select", {"path": str(root), "request_id": "2"})[0], 409)
        deadline = time.monotonic() + 3
        while not adapter.calls and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertEqual(adapter.calls[0][1]["instance_reference"], "instance-1")
        self.assertTrue(self.request("/cancel", {})[1]["cancelled"])
        self.server._workspace_worker.join(timeout=4)
        self.assertFalse(self.server._workspace_worker.is_alive())
        activity = self.server.status()["file_activity"]
        self.assertEqual(activity[-1]["status"], "cancelled")
        self.assertTrue(activity[-1]["result"]["partial"])
        self.assertIsNone(runtime._process)

    def test_workspace_origin_validation_persistence_busy_and_preview(self):
        self.runtime.workspaces = WorkspaceStore(self.temp.name)
        self.runtime._validate_session_id = Runtime._validate_session_id
        root = Path(self.temp.name)
        (root / "child").mkdir()
        (root / "source.txt").write_text("<script>untrusted</script>\nLine two")
        request = {"path": str(root), "request_id": "picker-1"}
        self.assertEqual(self.request("/workspace/select", request, origin="http://untrusted.example")[0], 403)
        code, value = self.request("/workspace/browse", request)
        self.assertEqual(code, 200)
        self.assertEqual(value["request_id"], "picker-1")
        self.assertEqual(value["directories"][0]["name"], "child")
        self.assertEqual(self.runtime.calls, [])
        self.assertEqual(self.request("/workspace/select", request)[1]["workspace"]["path"], str(root))
        with patch.object(Path, "replace", side_effect=OSError("disk full")):
            code, value = self.request("/workspace/select", {**request, "path": str(root / "child")})
        self.assertEqual(code, 400)
        self.assertEqual(self.runtime.workspaces.get()["path"], str(root))
        self.server._active_request = {"cancel": __import__("threading").Event(), "phase": "fixture"}
        self.assertEqual(self.request("/workspace/select", request)[0], 409)
        self.server._active_request = None
        self.assertEqual(self.request("/workspace/current", {"session_id": "invalid", "request_id": "1"})[0], 400)
        self.assertEqual(self.request("/workspace/select", {"path": str(root)})[0], 400)
        code, preview = self.request("/workspace/preview", {"path": str(root / "source.txt"), "locator": {"line": 2}, "request_id": "preview-2"})
        self.assertEqual(code, 200)
        self.assertEqual(preview["records"][0]["text"], "Line two")
        self.assertEqual(self.runtime.calls, [])
        self.assertEqual(self.request("/workspace/preview", {"path": str(root / "source.txt"), "fingerprint": "stale", "request_id": "3"})[0], 400)


if __name__ == "__main__":
    unittest.main()
