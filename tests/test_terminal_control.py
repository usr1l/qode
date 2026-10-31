"""Owned control workers clean up without model calls or personal state."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.runtime import ConfigurationError
from local_harness.terminal import run_terminal
from local_harness.terminal_control import TerminalControl


class TerminalControlTests(unittest.TestCase):
    def exercise(self, program, *, failure=None):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            worker = root / "codex_terminal.mjs"
            worker.write_text(program)
            controller = TerminalControl(RuntimeConfig(state_dir=str(root / "state")),
                                         ["fixture-codex"], {"PATH": os.defpath}, root)
            popen = subprocess.Popen
            spawned = []

            def launch(*arguments, **options):
                process = popen(*arguments, **options)
                spawned.append(process)
                return process

            with patch("local_harness.terminal_control.SERVICE_DIR", root), \
                 patch("local_harness.terminal_control.linux_node", return_value=sys.executable), \
                 patch("local_harness.terminal_control.STARTUP_TIMEOUT_SECONDS", 1), \
                 patch("local_harness.terminal_control.subprocess.Popen", side_effect=launch):
                if failure:
                    with self.assertRaisesRegex(ConfigurationError, failure):
                        controller.__enter__()
                else:
                    with controller as endpoint:
                        socket_directory = Path(endpoint.removeprefix("unix://")).parent
                        self.assertEqual(socket_directory.stat().st_mode & 0o777, 0o700)
                        self.assertIsNone(controller.process.poll())
                    self.assertFalse(socket_directory.exists())
                controller.close()  # Cleanup stays idempotent.
            self.assertIsNone(controller.process)
            self.assertIsNone(controller.directory)
            self.assertTrue(spawned)
            self.assertTrue(all(process.poll() is not None for process in spawned))
            self.assertTrue(all(stream.closed for process in spawned for stream in (process.stdin, process.stdout, process.stderr)))
            self.assertTrue(all(not reader.is_alive() for reader in controller.readers))
            self.assertFalse((root / "state").exists())

    def test_normal_shutdown_finishes_worker_and_removes_private_directory(self):
        self.exercise("import json,sys\njson.loads(sys.stdin.readline())\nprint('{\"event\":\"ready\"}',flush=True)\nsys.stdin.read()\n")

    def test_startup_error_and_timeout_finish_worker_and_readers(self):
        self.exercise("print('{\"event\":\"error\",\"error\":\"fixture failure\"}',flush=True)\n", failure="fixture failure")
        self.exercise("import time\ntime.sleep(10)\n", failure="Cannot start Codex terminal control")

    def test_missing_node_cleans_up_without_starting_a_process(self):
        controller = TerminalControl(RuntimeConfig(), [], {}, Path.cwd())
        with patch("local_harness.terminal_control.linux_node", side_effect=ValueError("Linux Node missing")), \
             patch("local_harness.terminal_control.subprocess.Popen") as launch:
            with self.assertRaisesRegex(ConfigurationError, "Linux Node missing"):
                controller.__enter__()
        launch.assert_not_called()
        self.assertIsNone(controller.directory)

    def test_control_startup_failure_closes_model_relay_and_runtime(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=directory, network_mode="offline")
            with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True), \
                 patch("local_harness.terminal.Runtime") as runtime, \
                 patch("local_harness.terminal.ModelManager") as models, \
                 patch("local_harness.terminal.LocalResponsesAdapter") as relay, \
                 patch("local_harness.terminal.TerminalControl") as control:
                runtime.return_value.prepare_terminal.return_value = (["codex"], {}, Path(directory))
                control.return_value.__enter__.side_effect = ConfigurationError("fixture startup failure")
                with self.assertRaisesRegex(ConfigurationError, "fixture startup failure"):
                    run_terminal(config)
                relay.return_value.close.assert_called_once()
                models.return_value.adapter.close.assert_called_once()
                runtime.return_value.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
