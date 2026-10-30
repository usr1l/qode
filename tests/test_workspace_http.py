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
from test_files import FakeOCR, archive, pdf


class WorkspaceHTTPTests(unittest.TestCase):
    setUp = test_browser.BrowserIntegrationTests.setUp
    tearDown = test_browser.BrowserIntegrationTests.tearDown
    request = test_browser.BrowserIntegrationTests.request

    def test_invalid_ocr_session_and_failed_start_leave_server_available(self):
        runtime = Runtime(RuntimeConfig(state_dir=self.temp.name, model="fixture"))
        self.addCleanup(runtime.close)
        self.server.runtime = runtime
        body = {"path": "/tmp/not-read.pdf", "page": 1, "request_id": "bad-ocr"}
        with patch.object(runtime, "read_thread") as read_thread:
            for session in (["bad"], {"id": "bad"}, 1, True, "not-a-uuid", ""):
                with self.subTest(session=session):
                    code, result = self.request("/workspace/ocr", {**body, "session_id": session})
                    self.assertEqual(code, 400)
                    self.assertIn("native Codex UUID", result["error"])
                    self.assertIsNone(self.server._active_request)
                    self.assertEqual(self.request("/workspace/current", {"request_id": "next"})[0], 200)
            read_thread.assert_not_called()
        with patch.object(runtime.workspaces, "get", side_effect=OSError("binding unavailable")):
            self.assertEqual(self.request("/workspace/ocr", body)[0], 400)
        self.assertIsNone(self.server._active_request)
        with patch("server.threading.Thread.start", side_effect=RuntimeError("worker unavailable")):
            with self.assertRaisesRegex(RuntimeError, "worker unavailable"):
                self.server.start_page_ocr(body)
        self.assertIsNone(self.server._active_request)
        self.assertIsNone(self.server._workspace_worker)
        self.assertEqual(self.request("/workspace/current", {"request_id": "after-failed-start"})[0], 200)
        self.assertEqual(self.server._workspace_activity[-1]["status"], "failed")

    def test_office_previews_open_exact_locations_and_report_missing_targets(self):
        self.runtime.workspaces = WorkspaceStore(self.temp.name)
        root = Path(self.temp.name)
        word = root / "locations.docx"
        ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        paragraph = lambda text: "<w:p><w:r><w:t>" + text + "</w:t></w:r></w:p>"
        archive(word, {
            "word/document.xml": '<w:document ' + ns + '><w:body>'
                + paragraph("prefix " * 100) * 100 + paragraph("LATE-PARAGRAPH")
                + '<w:tbl><w:tr><w:tc>' + paragraph("TABLE-CELL")
                + '</w:tc></w:tr></w:tbl></w:body></w:document>',
            "word/header1.xml": '<w:hdr ' + ns + '>' + paragraph("first header")
                + paragraph("SECOND-HEADER") + '</w:hdr>',
        })
        excel = root / "locations.xlsx"
        sns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        archive(excel, {
            "xl/workbook.xml": '<workbook ' + sns
                + ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                + '<sheets><sheet name="Earlier" r:id="first"/><sheet name="Later" r:id="last"/></sheets></workbook>',
            "xl/_rels/workbook.xml.rels": '<Relationships><Relationship Id="first" Target="worksheets/first.xml"/>'
                + '<Relationship Id="last" Target="worksheets/last.xml"/></Relationships>',
            "xl/worksheets/first.xml": '<worksheet ' + sns + '><sheetData>'
                + ''.join('<row><c r="A' + str(i) + '" t="inlineStr"><is><t>' + "prefix " * 100
                          + '</t></is></c></row>' for i in range(1, 101)) + '</sheetData></worksheet>',
            "xl/worksheets/last.xml": '<worksheet ' + sns + '><sheetData><row><c r="B42" t="inlineStr">'
                + '<is><t>LATE-CELL</t></is></c></row></sheetData></worksheet>',
        })
        cases = [
            (word, {"part": "word/document.xml", "paragraph": 101}, "LATE-PARAGRAPH"),
            (word, {"part": "word/document.xml", "table": 1, "row": 1, "cell": 1}, "TABLE-CELL"),
            (word, {"part": "word/header1.xml", "paragraph": 2}, "SECOND-HEADER"),
            (excel, {"sheet": "Later", "cell": "B42"}, "LATE-CELL"),
        ]
        for source, locator, expected in cases:
            with self.subTest(locator=locator):
                code, result = self.request("/workspace/preview", {"path": str(source), "locator": locator, "request_id": "office"})
                self.assertEqual(code, 200)
                self.assertEqual(result["records"][0]["locator"], locator)
                self.assertEqual(result["records"][0]["text"], expected)
                self.assertEqual(result["failures"], [])
                self.assertNotIn("image", result)
        code, missing = self.request("/workspace/preview", {"path": str(excel),
            "locator": {"sheet": "Later", "cell": "Z99"}, "request_id": "absent"})
        self.assertEqual(code, 200)
        self.assertTrue(missing["partial"])
        self.assertTrue(missing["failures"])
        self.assertEqual(missing["records"], [])
        for source, locator in [(word, {"part": [], "paragraph": 1}),
                                (word, {"part": "word/document.xml", "table": 1, "row": 1, "cell": True}),
                                (excel, {"sheet": "Later", "cell": 42})]:
            self.assertEqual(self.request("/workspace/preview", {
                "path": str(source), "locator": locator, "request_id": "bad-location"})[0], 400)
        self.assertEqual(self.runtime.calls, [])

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
