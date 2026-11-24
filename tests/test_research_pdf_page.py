"""Check the optional research PDF reader with real text and blank pages."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

READER = (Path(__file__).resolve().parents[1] / "scripts/deepseek_runtime"
          / "skills/research/scripts/pdf_page.py")


@unittest.skipUnless(importlib.util.find_spec("pypdf"), "optional pypdf reader")
class PdfPageTests(unittest.TestCase):
    def setUp(self):
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.pdf = Path(temporary.name) / "test.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=400, height=400)
        page = writer.add_blank_page(width=400, height=400)
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Courier"),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})
        })
        stream = DecodedStreamObject()
        # The PDF stores the left column first, then the right column.
        stream.set_data(b"BT /F1 12 Tf 12 90 Td (Alder) Tj 0 -20 Td (Birch) Tj ET\n"
                        b"BT /F1 12 Tf 150 90 Td (461) Tj 0 -20 Td (705) Tj ET")
        page[NameObject("/Contents")] = stream
        writer.write(self.pdf)

    def read_page(self, index):
        return subprocess.run([sys.executable, str(READER), str(self.pdf), str(index)],
                              capture_output=True, text=True)

    def test_layout_keeps_values_with_their_rows(self):
        result = self.read_page(2)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([line.split() for line in result.stdout.splitlines() if line.strip()],
                         [["Alder", "461"], ["Birch", "705"]])

    def test_blank_page_gives_a_recovery_action(self):
        result = self.read_page(1)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Inspect the original page image", result.stderr)
        self.assertFalse(result.stdout)

    def test_missing_physical_page(self):
        result = self.read_page(3)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("1 to 2", result.stderr)
        self.assertFalse(result.stdout)
