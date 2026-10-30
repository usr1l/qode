"""Read-only controlled fixtures, including worker isolation and fake OCR."""

import base64
import http.client
import http.server
from concurrent.futures import Future
import io
import json
import os
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import uuid
import zipfile

import pymupdf
from PIL import Image

from local_harness.file_tools import FileTools
from local_harness.file_workers import OCRCache, parse_source
from local_harness.workspaces import WorkspaceStore, browse_directory, resolve_path
from local_harness.relay import LocalResponsesAdapter
from local_harness.inference import InferenceGate


def archive(path, files):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as stream:
        for name, text in files.items():
            stream.writestr(name, text)


def pdf(path, pages):
    document = pymupdf.open()
    image = io.BytesIO()
    Image.new("RGB", (30, 30), "white").save(image, format="PNG")
    for text, visual in pages:
        page = document.new_page()
        if text:
            page.insert_text((30, 30), text)
        if visual:
            page.insert_image(pymupdf.Rect(30, 60, 90, 120), stream=image.getvalue())
    document.save(path)
    document.close()


class FakeOCR:
    def __init__(self, delay=.01):
        self._lock = threading.RLock()
        self._pending = {}
        self.calls = []
        self.delay = delay

    def begin(self, action, progress=None, **arguments):
        identifier, result = uuid.uuid4().hex, queue.Queue()
        self.calls.append((action, arguments))
        cancelled = threading.Event()
        self._pending[identifier] = (result, progress, cancelled)
        def run():
            if progress:
                progress({"text": "SCANNED"})
            cancelled.wait(self.delay)
            result.put({"result": {"text": "SCANNED", "partial": cancelled.is_set()}})
        threading.Thread(target=run, daemon=True).start()
        return identifier, result

    def call(self, action, **arguments):
        if action == "snapshot":
            return [{"info": {"identifier": "fixture", "instanceReference": "instance-1", "vision": True, "modelKey": "test-model"}}]
        if action == "cancel":
            pending = self._pending.get(arguments["operation_id"])
            if pending:
                pending[2].set()
            return {"requested": bool(pending)}
        raise AssertionError(action)

    def close(self):
        pass


class FileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.cancel = threading.Event()
        self.adapter = FakeOCR()
        self.model = {"identifier": "fixture", "instance_reference": "instance-1", "vision": True}
        self.tools = FileTools(self.root / "state", str(self.workspace), "read-only", self.model,
                               self.adapter, threading.Lock(), self.cancel)

    def tearDown(self):
        self.tools.close()
        self.temp.cleanup()

    def collect(self, name, args):
        pending = self.tools.dispatch(name, args)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            result = self.tools.dispatch("collect_file_result", {"handle": pending["handle"]})
            if result["status"] != "pending":
                return result
        self.fail("File job did not complete")

    def test_bindings_inheritance_persistence_and_failed_save(self):
        store = WorkspaceStore(self.root / "state")
        old, new = str(uuid.uuid4()), str(uuid.uuid4())
        store.select(str(self.workspace))
        self.assertIsNone(store.get(old)["path"])
        store.bind_new(new, store.get()["path"])
        self.assertEqual(WorkspaceStore(self.root / "state").get(new)["path"], str(self.workspace))
        other = self.root / "other"
        other.mkdir()
        with patch.object(Path, "replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                store.select(str(other), new)
        self.assertEqual(store.get(new)["path"], str(self.workspace))
        self.assertEqual(WorkspaceStore(self.root / "state").get()["path"], str(self.workspace))
        self.assertEqual(os.stat(store.path).st_mode & 0o777, 0o600)

    def test_paths_unicode_symlinks_outside_workspace_and_unavailable_mount(self):
        path = self.root / "外部 space.txt"
        path.write_bytes(b"\xef\xbb\xbfFirst\r\nNeedle\r\n")
        link = self.workspace / "linked.txt"
        link.symlink_to(path)
        result = self.collect("read_file", {"path": "linked.txt"})["result"]
        self.assertEqual(result["path"], str(path))
        self.assertEqual(result["records"][1]["locator"], {"line": 2})
        self.assertEqual(result["records"][1]["text"], "Needle")
        self.assertEqual(path.read_bytes(), b"\xef\xbb\xbfFirst\r\nNeedle\r\n")
        self.assertEqual(resolve_path(r"\\wsl.localhost\Ubuntu" + str(path).replace("/", "\\")), path)
        with patch("local_harness.workspaces.Path.resolve", return_value=path) as resolved:
            self.assertEqual(resolve_path(r"C:\Users\外部 space.txt"), path)
            self.assertEqual(str(resolved.call_args.args[0]) if resolved.call_args.args else "", "")
        result = self.collect("read_file", {"path": "/mnt/qode-unavailable/none"})
        self.assertEqual(result["status"], "failed")
        with self.assertRaises(ValueError):
            resolve_path(r"\\remote\share\file")

    def test_browsing_never_reads_or_runs_ocr(self):
        (self.workspace / "child").mkdir()
        (self.workspace / "private.txt").write_text("not opened")
        with patch("local_harness.file_tools.parse_source", side_effect=AssertionError("read")):
            result = browse_directory(str(self.workspace))
        self.assertEqual([d["name"] for d in result["directories"]], ["child"])
        self.assertEqual(self.adapter.calls, [])

    def test_real_mounted_windows_fixture(self):
        public = Path("/mnt/c/Users/Public")
        if not public.is_dir() or not os.access(public, os.W_OK):
            self.skipTest("Requires a writable controlled Windows mount fixture.")
        with tempfile.TemporaryDirectory(prefix="qode-fixture-", dir=public) as directory:
            path = Path(directory) / "Unicode 漢 space.txt"
            path.write_text("Mounted evidence", encoding="utf-8")
            windows = "C:" + str(path)[6:].replace("/", "\\")
            result = self.collect("read_file", {"path": windows})["result"]
            self.assertEqual(result["path"], str(path))
            self.assertEqual(result["records"][0]["text"], "Mounted evidence")

    def test_owned_worker_timeout_and_cancellation_preserve_completed_records(self):
        path = self.workspace / "source.txt"
        path.write_text("fixture")
        processes = []
        original = subprocess.Popen
        code = 'import sys,json,time; sys.stdin.readline(); print(json.dumps({"event":"record","text":"partial","locator":{"line":1},"method":"native","next_cursor":{"at":2}}),flush=True); time.sleep(30)'
        def worker(command, **options):
            process = original([command[0], "-c", code], **options)
            processes.append(process)
            return process
        with patch("local_harness.file_workers.subprocess.Popen", side_effect=worker):
            timed = parse_source(path, threading.Event(), timeout=.15)
            self.assertEqual(timed["records"][0]["text"], "partial")
            self.assertEqual(timed["continuation"], {"at": 2})
            self.assertTrue(timed["partial"])
            cancelled = threading.Event()
            timer = threading.Timer(.15, cancelled.set)
            timer.start()
            try:
                stopped = parse_source(path, cancelled)
                self.assertIn("cancelled", stopped["failures"][0])
            finally:
                timer.join()
        self.assertTrue(all(p.poll() is not None for p in processes))

    def test_text_continuation_is_lossless_and_output_is_bounded(self):
        path = self.workspace / "long.txt"
        original = "漢" * 30000
        path.write_text(original)
        result = self.tools.read(path)
        self.assertTrue(result["partial"])
        self.assertLess(len(json.dumps(result, ensure_ascii=False)), 24000)
        second = self.tools.read(path, cursor=result["continuation"])
        self.assertEqual(result["records"][0]["text"] + second["records"][0]["text"], original)
        path.write_text("\t" * 30000)
        chunks, cursor = [], {}
        for _ in range(10):
            result = self.tools.read(path, cursor=cursor)
            self.assertLess(len(json.dumps(result, ensure_ascii=False)), 24000)
            chunks.extend(r["text"] for r in result["records"])
            cursor = result["continuation"]
            if not cursor:
                break
        self.assertIsNone(cursor)
        self.assertEqual("".join(chunks), "\t" * 30000)

    def test_cached_ocr_control_characters_resume_without_output_overflow(self):
        path = self.workspace / "image.png"
        Image.new("RGB", (20, 20)).save(path)
        key = self.tools.cache.key(path, 1, self.model)
        self.tools.cache.put(path, 1, self.model, {"text": "\t" * 18000, "partial": False}, key)
        first = self.tools.read(path)
        self.assertLess(len(json.dumps(first, ensure_ascii=False)), 24000)
        self.assertTrue(first["ocr_continuation"])
        second = self.tools.read(path, cursor=first["ocr_continuation"])
        self.assertLess(len(json.dumps(second, ensure_ascii=False)), 24000)
        extracted = "".join(r["text"] for r in [*first["records"], *second["records"]] if r["method"] == "ocr")
        self.assertEqual(extracted, "\t" * 18000)

    def test_docx_and_excel_locators_images_and_formula_literals(self):
        word = self.workspace / "a.docx"
        archive(word, {"word/document.xml": '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Paragraph Needle</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>Cell</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>',
                       "word/media/image1.png": "ignored"})
        result = self.tools.read(word)
        self.assertEqual(result["records"][0]["locator"]["paragraph"], 1)
        self.assertEqual(result["records"][1]["locator"]["table"], 1)
        self.assertEqual(result["records"][1]["locator"]["cell"], 1)
        self.assertEqual(result["embedded_images_unsearched"], 1)
        excel = self.workspace / "a.xlsx"
        archive(excel, {"xl/workbook.xml": '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Data" r:id="r1"/></sheets></workbook>',
                        "xl/_rels/workbook.xml.rels": '<Relationships><Relationship Id="r1" Target="worksheets/sheet1.xml"/></Relationships>',
                        "xl/worksheets/sheet1.xml": '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row><c r="B2" t="inlineStr"><is><t>Needle</t></is></c><c r="C2"><f>WEBSERVICE("https://invalid.example")</f><v>999</v></c></row></sheetData></worksheet>'})
        result = self.tools.read(excel)
        self.assertEqual(result["records"][0]["locator"], {"sheet": "Data", "cell": "B2"})
        self.assertIn("not evaluated", result["records"][1]["text"])
        self.assertEqual(self.adapter.calls, [])

    def test_scanned_mixed_pdf_limits_cached_search_and_stale_cache(self):
        path = self.workspace / "mixed.pdf"
        pdf(path, [("Native Needle", True)] + [("", True)] * 4)
        first = self.tools.read(path)
        self.assertEqual(first["visual_pages"], [1])
        self.assertEqual(len(self.adapter.calls), 3)
        self.assertEqual(first["uncached_scans"], [5])
        self.assertEqual(first["ocr_continuation"]["ocr_page"], 5)
        result = self.collect("search_files", {"query": "SCANNED", "path": str(self.workspace)})["result"]
        self.assertEqual(len(self.adapter.calls), 3)
        self.assertEqual(len(result["matches"]), 3)
        self.assertEqual(result["uncached_scans"], [{"path": str(path), "pages": [5]}])
        self.tools.read(path, cursor=first["ocr_continuation"])
        self.assertEqual(len(self.adapter.calls), 4)
        self.tools.read(path, ocr_page=1)
        self.assertEqual(len(self.adapter.calls), 5)
        cached = self.tools.search(self.workspace, {"query": "SCANNED"})
        self.assertEqual(len(cached["matches"]), 5)
        self.tools.model["instance_reference"] = "replacement"
        self.tools.read(path, cursor={"ocr_page": 5})
        self.assertEqual(len(self.adapter.calls), 6)
        pdf(self.workspace / "new.pdf", [("Changed", False)])
        (self.workspace / "new.pdf").replace(path)
        self.assertIsNone(self.tools.cache.get(path, 2, self.tools.model))

    def test_pdf_twenty_page_batch_and_unsupported_vision(self):
        path = self.workspace / "pages.pdf"
        pdf(path, [("Native", False)] * 21)
        result = self.tools.read(path)
        self.assertEqual(result["continuation"], {"at": 21})
        self.assertEqual(self.tools.read(path, cursor=result["continuation"])["records"][0]["locator"], {"page": 21})
        image = self.workspace / "image.webp"
        Image.new("RGB", (20, 20)).save(image)
        self.tools.model["vision"] = False
        result = self.tools.read(image)
        self.assertEqual(result["uncached_scans"], [1])
        self.assertIn("vision", result["ocr_failures"][0]["error"])

    def test_literal_case_filename_filters_cycles_and_match_continuation(self):
        (self.workspace / "a.txt").write_text("Needle needle .*[x]\n" * 205)
        (self.workspace / "ignore.py").write_text("Needle")
        (self.workspace / "cycle").symlink_to(self.workspace, target_is_directory=True)
        args = {"path": str(self.workspace), "query": "needle", "case_sensitive": True, "filename": "*.txt"}
        result = self.collect("search_files", args)["result"]
        self.assertGreater(len(result["matches"]), 0)
        self.assertLessEqual(len(result["matches"]), 200)
        self.assertLess(len(json.dumps(result)), 24000)
        self.assertTrue(result["continuation"])
        second = self.collect("search_files", {**args, "cursor": result["continuation"]})["result"]
        self.assertGreater(len(second["matches"]), 0)
        literal = self.collect("search_files", {**args, "query": ".*[x]"})["result"]
        self.assertTrue(literal["matches"])
        locators, cursor = [], {}
        for _ in range(10):
            chunk = self.tools.search(self.workspace, {**args, "cursor": cursor})
            locators.extend((m["locator"]["line"], m["path"]) for m in chunk["matches"])
            cursor = chunk["continuation"]
            if not cursor:
                break
        self.assertIsNone(cursor)
        self.assertEqual(len(locators), 205)
        self.assertEqual(len(set(locators)), 205)
        long = self.workspace / "long-line.txt"
        long.write_text("ß" * 500 + "NEEDLE" + "end" * 200)
        matches = self.tools.search(long, {"query": "needle"})["matches"]
        self.assertIn("NEEDLE", matches[0]["text"])

    def test_malformed_encrypted_legacy_archives_and_size_limits(self):
        for name, data in [("bad.pdf", b"bad"), ("old.doc", b"legacy"), ("old.xls", b"legacy"), ("bad.docx", b"bad")]:
            path = self.workspace / name
            path.write_bytes(data)
            self.assertTrue(self.tools.read(path)["failures"])
        path = self.workspace / "bomb.docx"
        archive(path, {"word/document.xml": "x" * 5_000_000})
        self.assertIn("archive", self.tools.read(path)["failures"][0])
        path = self.workspace / "encrypted.pdf"
        document = pymupdf.open()
        document.new_page()
        document.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="user")
        document.close()
        self.assertIn("Encrypted", self.tools.read(path)["failures"][0])
        huge = self.workspace / "huge.txt"
        with huge.open("wb") as stream:
            stream.truncate(50 * 1024 * 1024 + 1)
        self.assertEqual(self.collect("read_file", {"path": str(huge)})["status"], "failed")

    def test_slow_ocr_serialization_partial_cancellation_and_turn_budget(self):
        path = self.workspace / "scan.pdf"
        pdf(path, [("", True)] * 12)
        self.adapter.delay = .15
        self.tools.gate.acquire()
        pending = self.tools.dispatch("read_file", {"path": str(path)})
        time.sleep(.25)
        self.assertEqual(self.adapter.calls, [])
        self.assertEqual(self.tools.dispatch("collect_file_result", {"handle": pending["handle"]})["status"], "pending")
        self.tools.gate.release()
        deadline = time.monotonic() + 3
        while not self.adapter.calls and time.monotonic() < deadline:
            time.sleep(.01)
        self.cancel.set()
        result = self.tools.jobs[pending["handle"]]["future"].result(timeout=4)
        output = self.tools.activity()[0]
        self.assertEqual(output["status"], "cancelled")
        self.assertTrue(output["result"]["partial"])
        self.assertTrue(any(r.get("partial") for r in output["result"]["records"]))

    def test_cache_expiry_size_access_and_validation(self):
        path = self.workspace / "text.txt"
        path.write_text("source")
        cache = OCRCache(self.root / "cache", max_bytes=200, ttl=30)
        key = cache.key(path, 1, self.model)
        cache.put(path, 1, self.model, {"text": "abc", "partial": False}, key)
        self.assertEqual(cache.get(path, 1, self.model)["text"], "abc")
        os.utime(cache.directory / (key + ".json"), (time.time() - 31, time.time() - 31))
        self.assertIsNone(cache.get(path, 1, self.model))
        with self.assertRaises(ValueError):
            self.tools.dispatch("execute", {})
        with self.assertRaises(ValueError):
            self.tools.dispatch("read_file", {"path": "a", "cursor": {"at": -1}})
        with self.assertRaises(ValueError):
            self.tools.dispatch("collect_file_result", {"handle": "another-turn"})

    def test_chat_transport_and_ocr_do_not_overlap_inference(self):
        received, release = threading.Event(), threading.Event()
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                received.set()
                release.wait(3)
                body = b'{"output":[]}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        serving = threading.Thread(target=server.serve_forever, daemon=True)
        serving.start()
        relay = LocalResponsesAdapter(f"http://127.0.0.1:{server.server_port}/v1",
                                      inference_lock=self.tools.gate)
        statuses = []
        def chat():
            from urllib.parse import urlsplit
            target = urlsplit(relay.endpoint)
            connection = http.client.HTTPConnection(target.hostname, target.port, timeout=4)
            try:
                connection.request("POST", "/v1/responses", json.dumps({"input": [], "stream": False}),
                                   {"Content-Type": "application/json"})
                response = connection.getresponse()
                statuses.append(response.status)
                response.read()
            finally:
                connection.close()
        thread = threading.Thread(target=chat)
        image = self.workspace / "image.png"
        Image.new("RGB", (20, 20)).save(image)
        try:
            thread.start()
            self.assertTrue(received.wait(2))
            pending = self.tools.dispatch("read_file", {"path": str(image)})
            time.sleep(.25)
            self.assertEqual(self.adapter.calls, [])
            release.set()
            thread.join(3)
            self.assertEqual(statuses, [200])
            self.tools.jobs[pending["handle"]]["future"].result(timeout=4)
            self.assertEqual(len(self.adapter.calls), 1)
        finally:
            release.set()
            thread.join(3)
            relay.close()
            server.shutdown()
            server.server_close()
            serving.join(2)

    def test_unknown_ocr_transport_preserves_partial_and_blocks_next_inference(self):
        path = self.workspace / "image.png"
        Image.new("RGB", (20, 20)).save(path)
        self.tools.gate = InferenceGate()
        def broken(action, progress=None, **arguments):
            identifier, result = uuid.uuid4().hex, queue.Queue()
            self.adapter._pending[identifier] = (result, None, None)
            progress({"text": "retained partial"})
            result.put({"error": "Model service connection ended; operation outcome unknown"})
            return identifier, result
        with patch.object(self.adapter, "begin", side_effect=broken):
            result = self.tools.read(path)
        self.assertTrue(result["partial"])
        self.assertEqual(result["records"][0]["text"], "retained partial")
        with self.assertRaisesRegex(OSError, "unconfirmed"):
            self.tools.gate.acquire(timeout=.01)

    def test_ten_page_turn_budget_cache_eviction_and_failed_cache_write(self):
        path = self.workspace / "scans.pdf"
        pdf(path, [("", True)] * 12)
        cursor = {}
        for _ in range(4):
            before = len(self.adapter.calls)
            result = self.tools.read(path, cursor=cursor)
            self.assertLessEqual(len(self.adapter.calls) - before, 3)
            cursor = result["ocr_continuation"]
        self.assertEqual(len(self.adapter.calls), 10)
        result = self.tools.read(path, cursor=cursor)
        self.assertEqual(result["uncached_scans"], [11, 12])
        self.assertEqual(len(self.adapter.calls), 10)
        cache = OCRCache(self.root / "small-cache", max_bytes=90)
        for page in (1, 2):
            key = cache.key(path, page, self.model)
            cache.put(path, page, self.model, {"text": "x" * 20, "partial": False}, key)
        self.assertIsNone(cache.get(path, 1, self.model))
        self.assertIsNotNone(cache.get(path, 2, self.model))
        self.tools.ocr_pages = 0
        with patch.object(self.tools.cache, "put", side_effect=OSError("cache disk full")):
            result = self.tools.read(path, cursor={"ocr_page": 11})
        self.assertTrue(result["cache_failures"])
        self.assertTrue(any(r["method"] == "ocr" and r["text"] == "SCANNED" for r in result["records"]))


if __name__ == "__main__":
    unittest.main()
