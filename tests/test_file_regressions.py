"""Bounded extraction and literal-search continuation regression fixtures."""

import io
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
import zipfile

import pymupdf
from PIL import Image

from local_harness.file_tools import FileTools
from local_harness.file_workers import parse_source


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def write_archive(path, parts):
    with zipfile.ZipFile(path, "w") as archive:
        for name, value in parts.items():
            archive.writestr(name, value)


class FileRegressionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.tools = FileTools(self.root / "state", str(self.root), "read-only", {}, None, threading.Lock())

    def tearDown(self):
        self.tools.close()
        self.temporary.cleanup()

    def all_records(self, path):
        records, cursor, seen = [], {}, set()
        while True:
            result = self.tools.read(path, cursor=cursor, allow_ocr=False)
            self.assertLessEqual(len(json.dumps(result)), 24000)
            self.assertEqual(result["failures"], [])
            records.extend(result["records"])
            cursor = result["continuation"]
            if not cursor:
                return records
            key = json.dumps(cursor, sort_keys=True)
            self.assertNotIn(key, seen, "Continuation did not make progress")
            seen.add(key)

    def all_matches(self, path, query, **settings):
        matches, cursor, seen = [], {}, set()
        while True:
            result = self.tools.search(path, {"query": query, "cursor": cursor, **settings})
            self.assertLessEqual(len(json.dumps(result)), 24000)
            self.assertEqual(result["failures"], [])
            matches.extend(result["matches"])
            cursor = result["continuation"]
            if not cursor:
                return matches
            # Exercise the public cursor validator without scheduling extra reads.
            for key in ("match_prefix", "native_prefix", "match_state"):
                if key in cursor:
                    self.assertIsInstance(cursor[key], int)
            key = json.dumps(cursor, sort_keys=True)
            self.assertNotIn(key, seen, "Search continuation did not make progress")
            seen.add(key)

    def test_empty_text_records_are_bounded_and_lossless(self):
        path = self.root / "blank.txt"
        path.write_text("\n" * 1000)
        records = self.all_records(path)
        self.assertEqual([record["locator"]["line"] for record in records], list(range(1, 1001)))
        self.assertTrue(all(record["text"] == "" for record in records))

    def test_blank_spreadsheet_cells_are_bounded_and_lossless(self):
        path = self.root / "blank.xlsx"
        cells = "".join(f'<c r="A{index}"/>' for index in range(1, 501))
        write_archive(path, {
            "xl/workbook.xml": f'<workbook xmlns="{S}" xmlns:r="{R}"><sheets><sheet name="Blank" r:id="one"/></sheets></workbook>',
            "xl/_rels/workbook.xml.rels": '<Relationships><Relationship Id="one" Target="worksheets/sheet1.xml"/></Relationships>',
            "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{S}"><sheetData><row>{cells}</row></sheetData></worksheet>',
        })
        records = self.all_records(path)
        self.assertEqual([record["locator"]["cell"] for record in records], [f"A{index}" for index in range(1, 501)])

    def test_literal_matches_across_chunks_and_casefold_expansion(self):
        path = self.root / "long.txt"
        path.write_text("x" * 40000)
        boundary = len(parse_source(path, threading.Event())["records"][0]["text"])
        for literal, query, sensitive in (("NEEDLE", "NEEDLE", True), ("Straße", "STRASSE", False)):
            with self.subTest(literal=literal):
                path.write_text("x" * (boundary - 3) + literal + "x" * 100)
                matches = self.all_matches(path, query, case_sensitive=sensitive)
                self.assertEqual(len(matches), 1)
                self.assertEqual(matches[0]["locator"], {"line": 1})
                self.assertTrue(matches[0]["match_crosses_chunk"])

    def test_query_larger_than_escaped_chunk_and_nonoverlapping_matches(self):
        path = self.root / "controls.txt"
        path.write_text("\t" * 9000)
        self.assertEqual(len(self.all_matches(path, "\t" * 4096)), 2)
        path.write_text("a" * 40000)
        self.assertEqual(len(self.all_matches(path, "a" * 4096)), 9)

    def test_match_limit_and_chunk_continuations_do_not_duplicate_or_drop(self):
        path = self.root / "many.txt"
        path.write_text("needle " * 6000)
        matches = self.all_matches(path, "needle", case_sensitive=True)
        self.assertEqual(len(matches), 6000)
        self.assertTrue(all(match["locator"] == {"line": 1} for match in matches))

    def test_long_paths_fit_complete_collected_result_envelopes(self):
        directory = self.root
        while len(str(directory)) + 201 + len("/needle.txt") < 3700:
            directory /= "a" * 200
        remaining = 3700 - len(str(directory)) - len("/needle.txt") - 1
        directory /= "b" * remaining
        directory.mkdir(parents=True)
        path = directory / "needle.txt"
        self.assertEqual(len(str(path)), 3700)
        path.write_text("needle\n" * 1000)

        def collect(name, arguments):
            handle = self.tools.dispatch(name, arguments)["handle"]
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                value = self.tools.dispatch("collect_file_result", {"handle": handle})
                if value["status"] != "pending":
                    self.assertEqual(value["status"], "completed")
                    self.assertLessEqual(len(json.dumps(value, ensure_ascii=False)), 24000)
                    return value["result"]
            self.fail("File job did not complete")

        first = collect("search_files", {"path": str(path), "query": "needle"})
        second = collect("search_files", {"path": str(path), "query": "needle", "cursor": first["continuation"]})
        self.assertGreater(second["matches"][0]["locator"]["line"], first["matches"][-1]["locator"]["line"])
        path.write_text("x" * 40000)
        collect("read_file", {"path": str(path)})

    def test_match_state_does_not_cross_native_records_or_files(self):
        workspace = self.root / "workspace"
        workspace.mkdir()
        (workspace / "one.txt").write_text("NEE\nDLE\nNEE")
        (workspace / "two.txt").write_text("DLE")
        self.assertEqual(self.all_matches(workspace, "NEEDLE"), [])

    def cache_text(self, path, text):
        key = self.tools.cache.key(path, 1, self.tools.model)
        self.tools.cache.put(path, 1, self.tools.model, {"text": text, "partial": False}, key)

    def mixed_pdf(self, text):
        path = self.root / "mixed.pdf"
        document = pymupdf.open()
        page = document.new_page(width=8000, height=2000)
        self.assertGreater(page.insert_textbox(pymupdf.Rect(20, 20, 7980, 1800), text, fontsize=10), 0)
        image = io.BytesIO()
        Image.new("RGB", (10, 10), "white").save(image, format="PNG")
        page.insert_image(pymupdf.Rect(10, 1800, 30, 1820), stream=image.getvalue())
        extracted = page.get_text(sort=True).strip()
        document.save(path)
        document.close()
        return path, extracted

    def test_native_prefix_survives_ocr_continuation_without_repeating_page_ocr(self):
        path, native = self.mixed_pdf("a" * 40000)
        self.cache_text(path, "b" * 17000 + "MARKER " * 40)
        query = "a" * 123
        self.assertEqual(len(self.all_matches(path, query)), native.count(query))
        self.assertEqual(len(self.all_matches(path, "MARKER")), 40)

    def test_ocr_chunk_state_match_limit_and_native_separation(self):
        path, _ = self.mixed_pdf("NEE")
        self.cache_text(path, "DLE")
        self.assertEqual(self.all_matches(path, "NEEDLE"), [])
        self.cache_text(path, "\x01" * 9000 + "needle " * 500)
        self.assertEqual(len(self.all_matches(path, "\x01" * 4096)), 2)
        self.assertEqual(len(self.all_matches(path, "needle")), 500)

    def test_word_content_controls_preserve_paragraph_table_row_and_cell_text(self):
        path = self.root / "controls.docx"
        write_archive(path, {"word/document.xml": f'''<w:document xmlns:w="{W}"><w:body>
          <w:p><w:r><w:t>ordinary</w:t></w:r></w:p>
          <w:sdt><w:sdtPr><w:alias w:val="ignored properties"/></w:sdtPr><w:sdtContent>
            <w:p><w:r><w:t>controlled paragraph</w:t></w:r></w:p>
            <w:tbl><w:sdt><w:sdtContent><w:tr><w:sdt><w:sdtContent><w:tc>
              <w:p><w:r><w:t>controlled cell</w:t></w:r></w:p>
            </w:tc></w:sdtContent></w:sdt></w:tr></w:sdtContent></w:sdt></w:tbl>
          </w:sdtContent></w:sdt></w:body></w:document>'''})
        records = self.all_records(path)
        self.assertEqual([record["text"] for record in records], ["ordinary", "controlled paragraph", "controlled cell"])
        self.assertEqual(records[1]["locator"], {"part": "word/document.xml", "paragraph": 2})
        self.assertEqual(records[2]["locator"], {"part": "word/document.xml", "table": 1, "row": 1, "cell": 1})
        self.assertEqual(len(self.all_matches(path, "controlled")), 2)


if __name__ == "__main__":
    unittest.main()
