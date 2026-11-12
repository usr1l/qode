"""Explicit host downloads and setup refresh, without network or model weights."""

from contextlib import redirect_stdout
from dataclasses import replace
import io
import os
from pathlib import Path
import pty
import select
import subprocess
import sys
import tempfile
import termios
import time
import unittest
from unittest.mock import Mock, patch

from local_harness.config import RuntimeConfig, save_settings
from local_harness.model_downloads import download_command, download_model
from local_harness.setup_workflow import _choose_model, guided_setup


MODEL = {"key": "fixture-model", "type": "llm", "max_context_length": 32768}


class ModelDownloadTests(unittest.TestCase):
    def test_existing_default_and_empty_inventory_never_download_implicitly(self):
        config = RuntimeConfig(default_model_key=MODEL["key"], deployment="wsl-windows")
        for catalog, expected in [([MODEL], MODEL), ([], None)]:
            with self.subTest(catalog=catalog), redirect_stdout(io.StringIO()) as output, \
                 patch("local_harness.setup_workflow.download_model") as download:
                self.assertEqual(_choose_model(config, Mock(), catalog, ask=lambda _: ""), expected)
                download.assert_not_called()
                self.assertTrue(output.getvalue().rstrip().endswith("Download a model... (open Windows lms get)"))
                if not catalog:
                    self.assertIn("Continue setup without downloading", output.getvalue())

    def test_explicit_download_refreshes_empty_and_existing_inventories(self):
        for catalog in ([], [MODEL]):
            with self.subTest(catalog=catalog):
                config = RuntimeConfig(deployment="wsl-windows")
                downloaded = {**MODEL, "key": "new-model"}
                manager = Mock()
                manager._catalog.return_value = [downloaded]
                answers = iter(["2", ""])
                with redirect_stdout(io.StringIO()), patch("local_harness.setup_workflow.download_model", return_value=0) as download:
                    self.assertEqual(_choose_model(config, manager, catalog, ask=lambda _: next(answers)), downloaded)
                download.assert_called_once_with(config)
                manager._catalog.assert_called_once_with()

    def test_interruption_and_failure_return_to_refreshed_menu(self):
        for result in (130, -2, 1):
            with self.subTest(result=result):
                manager = Mock()
                manager._catalog.return_value = [MODEL]
                answers = iter(["2", ""])
                with redirect_stdout(io.StringIO()) as output, \
                     patch("local_harness.setup_workflow.download_model", return_value=result):
                    self.assertEqual(_choose_model(RuntimeConfig(), manager, [MODEL], ask=lambda _: next(answers)), MODEL)
                manager._catalog.assert_called_once_with()
                self.assertIn("Refreshing the model list", " ".join(output.getvalue().split()))

    def test_unavailable_downloader_returns_to_menu_without_fake_refresh(self):
        manager = Mock()
        answers = iter(["2", ""])
        with redirect_stdout(io.StringIO()) as output, \
             patch("local_harness.setup_workflow.download_model", side_effect=ValueError("CLI missing")):
            self.assertIsNone(_choose_model(RuntimeConfig(), manager, [], ask=lambda _: next(answers)))
        manager._catalog.assert_not_called()
        self.assertIn("Cannot open the downloader", output.getvalue())
        self.assertIn("CLI missing", output.getvalue())

    def test_failed_refresh_preserves_saved_configuration_and_history(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            history = Path(directory) / "history"
            history.write_bytes(b"saved conversation")
            config = RuntimeConfig(state_dir=str(Path(directory) / "state"))
            save_settings(config, path)
            original = path.read_bytes()
            answers = iter(["", "", "", "", "2"])
            with patch("local_harness.setup_workflow.ModelManager") as manager, \
                 patch("local_harness.setup_workflow.linux_node", return_value="/linux/node"), \
                 patch("local_harness.setup_workflow.discover_executable", return_value=""), \
                 patch("local_harness.setup_workflow.shutil.which", return_value=None), \
                 patch("local_harness.setup_workflow.endpoint_candidates", return_value=[config.endpoint]), \
                 patch("local_harness.setup_workflow.download_model", return_value=0), redirect_stdout(io.StringIO()):
                manager.return_value._catalog.side_effect = [[], RuntimeError("fixture disconnected")]
                with self.assertRaisesRegex(ValueError, "Cannot refresh models after lms get"):
                    guided_setup(path, ask=lambda _: next(answers), register_path=False)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(history.read_bytes(), b"saved conversation")
            self.assertFalse(list(path.parent.glob("*.before-setup-*")))

    def test_download_command_uses_configured_host_without_auto_approval(self):
        with tempfile.TemporaryDirectory() as directory:
            for deployment, name in [("linux", "lms"), ("wsl-windows", "lms.exe")]:
                executable = Path(directory) / ("path with spaces " + name)
                executable.write_text("#!/bin/sh\nexit 0\n")
                executable.chmod(0o700)
                config = RuntimeConfig(deployment=deployment, lms_executable=str(executable))
                self.assertEqual(download_command(config), [str(executable), "get"])
                other = "linux" if deployment == "wsl-windows" else "wsl-windows"
                with self.assertRaisesRegex(ValueError, "Choose the .* LM Studio CLI|Choose the Windows lms.exe"):
                    download_command(replace(config, deployment=other))
            with self.assertRaisesRegex(ValueError, "not found"):
                download_command(RuntimeConfig(lms_executable=str(Path(directory) / "missing")))

    def test_noninteractive_download_fails_without_spawning(self):
        with patch("local_harness.model_downloads.download_command", return_value=["lms", "get"]), \
             patch("local_harness.model_downloads.sys.stdin", io.StringIO()), \
             patch("local_harness.model_downloads.run_foreground") as launch:
            with self.assertRaisesRegex(ValueError, "interactive terminal"):
                download_model(RuntimeConfig())
            launch.assert_not_called()

    @unittest.skipUnless(sys.platform == "linux", "Linux foreground process ownership")
    def test_real_terminal_download_and_ctrl_c_return_to_setup_selector(self):
        for interrupted in (False, True):
            with self.subTest(interrupted=interrupted), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                marker = root / "downloaded"
                executable = root / "Windows fixture lms.exe"
                executable.write_text(
                    f"#!{sys.executable}\n"
                    "import pathlib, signal, sys\n"
                    "assert sys.argv[1:] == ['get']\n"
                    "signal.signal(signal.SIGINT, lambda *_: sys.exit(130))\n"
                    "print('FIXTURE_DOWNLOAD_CONFIRM', flush=True)\n"
                    "input()\n"
                    f"pathlib.Path({str(marker)!r}).touch()\n"
                )
                executable.chmod(0o700)
                program = """
import fcntl, os, pathlib, sys, termios
from local_harness.config import RuntimeConfig
from local_harness.models import ModelManager
from local_harness.setup_workflow import _choose_model
fcntl.ioctl(0, termios.TIOCSCTTY, 0)
original = termios.tcgetattr(0)
group = os.tcgetpgrp(0)
class Backend:
    def request(self, _):
        models = [{'key':'downloaded-fixture', 'type':'llm', 'max_context_length':32768}] if pathlib.Path(sys.argv[2]).exists() else []
        return {'models': models}
config = RuntimeConfig(deployment='wsl-windows', lms_executable=sys.argv[1])
manager = ModelManager(config, backend=Backend())
result = _choose_model(config, manager, [])
assert termios.tcgetattr(0) == original
assert os.tcgetpgrp(0) == group
print('SETUP_RESULT=' + (result['key'] if result else 'none'), flush=True)
"""
                master, slave = pty.openpty()
                original = termios.tcgetattr(slave)
                process = subprocess.Popen([sys.executable, "-c", program, str(executable), str(marker)],
                                           stdin=slave, stdout=slave, stderr=slave, start_new_session=True,
                                           env={**os.environ, "TERM": "xterm-256color", "COLUMNS": "100", "LINES": "24"})
                output = b""

                def read_until(expected, start=0):
                    nonlocal output
                    deadline = time.monotonic() + 5
                    while expected not in output[start:] and time.monotonic() < deadline:
                        if select.select([master], [], [], .1)[0]:
                            output += os.read(master, 65536)
                    self.assertIn(expected, output[start:], output.decode(errors="replace"))

                try:
                    read_until(b"Enter: confirm")
                    os.write(master, b"\x1b[B\r")
                    read_until(b"FIXTURE_DOWNLOAD_CONFIRM")
                    start = len(output)
                    os.write(master, b"\x03" if interrupted else b"\r")
                    read_until(b"Enter: confirm", start)
                    os.write(master, b"\r")
                    read_until(b"SETUP_RESULT=none" if interrupted else b"SETUP_RESULT=downloaded-fixture")
                    self.assertEqual(process.wait(timeout=5), 0)
                    self.assertEqual(marker.exists(), not interrupted)
                    self.assertEqual(termios.tcgetattr(slave), original)
                    self.assertIn(b"Downloader interrupted" if interrupted else b"Returned from lms get", output)
                finally:
                    if process.poll() is None:
                        process.terminate()
                    try:
                        process.wait(timeout=7)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
                    os.close(master)
                    os.close(slave)


if __name__ == "__main__":
    unittest.main()
