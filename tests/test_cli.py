"""Exercise the terminal entry points without a model or user configuration."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def run_command(self, command, directory):
        environment = {**os.environ, "CODEX_EXECUTABLE": "/nonexistent/qode-test-codex",
                       "LOCAL_HARNESS_CONFIG": str(Path(directory) / "missing-config.json")}
        environment.pop("QODE_RELOAD_SUPERVISED", None)
        return subprocess.run(command, cwd=directory, env=environment,
                              capture_output=True, text=True, timeout=5)

    def test_help_works_from_outside_checkout_without_runtime_or_config(self):
        commands = [[str(ROOT / "qode"), "--help"],
                    [str(ROOT / "start-flight.sh"), "--help"],
                    [sys.executable, str(ROOT / "cli.py"), "--help"],
                    [sys.executable, str(ROOT / "flight_chat.py"), "--help"]]
        with tempfile.TemporaryDirectory() as directory:
            for command in commands:
                with self.subTest(entry=command[0:2]):
                    result = self.run_command(command, directory)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("usage: qode", result.stdout)
                    for option in ("--config", "--port", "--no-reload"):
                        self.assertIn(option, result.stdout)
                    self.assertNotIn("Waiting for a Python code change", result.stdout)
                    self.assertEqual(list(Path(directory).iterdir()), [])

    def test_bad_arguments_fail_before_starting_the_reload_supervisor(self):
        with tempfile.TemporaryDirectory() as directory:
            for arguments in (["--unknown-option"], ["--port", "not-a-number"]):
                with self.subTest(arguments=arguments):
                    result = self.run_command([str(ROOT / "qode"), *arguments], directory)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("error:", result.stderr)
                    self.assertNotIn("Waiting for a Python code change", result.stdout)

    def test_supervised_cli_passes_saved_config_and_options_to_server(self):
        configuration = object()
        with patch.dict(os.environ, {"QODE_RELOAD_SUPERVISED": "1"}), \
                patch.object(cli.RuntimeConfig, "from_env", return_value=configuration) as load, \
                patch.object(cli, "run_server", return_value=75) as serve:
            result = cli.main(["--config", "custom.json", "--port", "9001", "--no-reload"])
        self.assertEqual(result, 75)
        load.assert_called_once_with("custom.json")
        serve.assert_called_once_with(configuration, port=9001, reload_enabled=False)
