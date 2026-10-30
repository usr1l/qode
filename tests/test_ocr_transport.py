"""OCR transport failures retain text while preventing another prediction."""

from pathlib import Path
import queue
import tempfile
import threading
import unittest

from PIL import Image

from local_harness.file_tools import FileTools
from local_harness.inference import InferenceGate


class FailedOCRAdapter:
    def __init__(self, error, text):
        self.error, self.text = error, text
        self._lock = threading.RLock()
        self._pending = {}

    def begin(self, action, *, progress, **arguments):
        assert action == "ocr"
        result = queue.Queue()
        self._pending["owned"] = result
        if self.text:
            progress({"text": self.text})
        result.put({"error": self.error})
        return "owned", result


class OCRTransportTests(unittest.TestCase):
    def test_transport_failures_quarantine_inference_and_retain_partial_text(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "page.png"
            Image.new("RGB", (20, 20)).save(source)
            model = {"identifier": "selected", "instance_reference": "fixed", "vision": True}
            for error in ("OCR prediction transport was interrupted; outcome unknown", "Connection lost",
                          "Socket closed unexpectedly"):
                for text in ("Retained partial transcription", ""):
                    with self.subTest(error=error, partial=bool(text)):
                        gate = InferenceGate()
                        adapter = FailedOCRAdapter(error, text)
                        files = FileTools(root / "state", str(root), "read-only", model, adapter, gate)
                        try:
                            if text:
                                output = files.ocr(source, 1)
                                self.assertEqual(output, {"text": text, "partial": True})
                                self.assertEqual(files.cache.get(source, 1, model)["text"], text)
                            else:
                                with self.assertRaisesRegex(ValueError, error):
                                    files.ocr(source, 1)
                            with self.assertRaisesRegex(OSError, "unconfirmed"):
                                gate.acquire(timeout=.01)
                            self.assertFalse(adapter._pending)
                        finally:
                            files.close()


if __name__ == "__main__":
    unittest.main()
