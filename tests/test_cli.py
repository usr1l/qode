"""Exercise the terminal entry points without a model or user configuration."""

import os
import json
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import cli
from local_harness.state import FRONTEND_BUSY_EXIT_CODE, browser_server_lease

ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def test_legacy_claude_preference_cannot_redirect_terminal_or_resume(self):
        from local_harness.config import RuntimeConfig
        config = RuntimeConfig(terminal_harness="claude")
        for arguments in ([], ["chat"], ["resume", "--last"]):
            with self.subTest(arguments=arguments), \
                    patch.object(cli.RuntimeConfig, "from_env", return_value=config), \
                    patch("local_harness.harnesses.launch", return_value=0) as launch:
                self.assertEqual(cli.main(arguments), 0)
                self.assertEqual(launch.call_args.kwargs["harness"], "codex")

    def test_codex_verify_is_explicit_and_configure_preserves_legacy_profiles(self):
        from local_harness.config import RuntimeConfig
        configuration = RuntimeConfig()
        verify = Mock(return_value=1)
        with patch.object(cli.RuntimeConfig, "from_env", return_value=configuration), \
                patch.dict(sys.modules, {"local_harness.harness_verification": SimpleNamespace(verify_harness=verify)}):
            self.assertEqual(cli.main(["harness", "verify", "codex", "--tools"]), 1)
        verify.assert_called_once_with(configuration, "codex", tools=True)
        with tempfile.TemporaryDirectory() as directory:
            from local_harness.config import save_settings, saved_settings
            path = Path(directory) / "config.json"
            original = RuntimeConfig(terminal_harness="claude", harnesses={"agent": {"executable": sys.executable}})
            save_settings(original, path)
            from dataclasses import replace
            edited = replace(original, executable="/fixture/codex")
            with patch("local_harness.harness_profiles.configure_harness", return_value=edited) as configure, \
                    patch("builtins.print"):
                self.assertEqual(cli.main(["harness", "configure", "codex", "--config", str(path)]), 0)
            configure.assert_called_once_with(original, "codex")
            self.assertEqual(saved_settings(path).terminal_harness, "codex")
            self.assertEqual(saved_settings(path).executable, "/fixture/codex")
            self.assertEqual(saved_settings(path).harnesses, original.harnesses)

    def run_command(self, command, directory):
        environment = {**os.environ, "CODEX_EXECUTABLE": "/nonexistent/qode-test-codex",
                       "LOCAL_HARNESS_CONFIG": str(Path(directory) / "missing-config.json")}
        environment.pop("QODE_RELOAD_SUPERVISED", None)
        return subprocess.run(command, cwd=directory, env=environment,
                              capture_output=True, text=True, timeout=5)

    def test_help_works_from_outside_checkout_without_runtime_or_config(self):
        commands = [([str(ROOT / "qode"), "--help"], ("--image", "--no-alt-screen", "qode web")),
                    ([str(ROOT / "qode"), "chat", "--help"], ("--image", "prompt")),
                    ([str(ROOT / "qode"), "resume", "--help"], ("session_id", "--last")),
                    ([str(ROOT / "qode"), "web", "--help"], ("--port", "--no-reload")),
                    ([str(ROOT / "start-flight.sh"), "--help"], ("--port", "--no-reload")),
                    ([sys.executable, str(ROOT / "cli.py"), "--help"], ("--image", "--no-alt-screen")),
                    ([sys.executable, str(ROOT / "flight_chat.py"), "--help"], ("--port", "--no-reload")),
                    ([sys.executable, str(ROOT / "scripts/dev_server.py"), "--help"], ("--port", "--no-reload"))]
        with tempfile.TemporaryDirectory() as directory:
            for command, options in commands:
                with self.subTest(entry=command[0:2]):
                    result = self.run_command(command, directory)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("usage: qode", result.stdout)
                    for option in ("--config", *options):
                        self.assertIn(option, " ".join(result.stdout.split()))
                    self.assertNotIn("Waiting for a Python code change", result.stdout)
                    self.assertEqual(list(Path(directory).iterdir()), [])

    def test_bad_arguments_fail_before_starting_the_reload_supervisor(self):
        with tempfile.TemporaryDirectory() as directory:
            for arguments in (["--harness", "claude"], ["harness", "select"], ["harness", "verify", "claude"], ["--unknown-option"], ["--port", "8765"],
                              ["web", "--port", "not-a-number"], ["web", "--unknown-option"],
                              ["resume", "session-id", "--last"], ["--image"],
                              ["resume", "--search"], ["web", "--image", "screenshot.png"]):
                with self.subTest(arguments=arguments):
                    result = self.run_command([str(ROOT / "qode"), *arguments], directory)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("error:", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertNotIn("Waiting for a Python code change", result.stdout)
                    self.assertEqual(list(Path(directory).iterdir()), [])

    def test_bad_configuration_fails_cleanly_before_runtime_or_watcher_start(self):
        with tempfile.TemporaryDirectory() as directory:
            for arguments in ([], ["web"], ["resume", "--last"]):
                with self.subTest(arguments=arguments):
                    result = self.run_command([str(ROOT / "qode"), *arguments], directory)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("Cannot read runtime configuration", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertNotIn("Waiting for a Python code change", result.stdout)
                    self.assertEqual(list(Path(directory).iterdir()), [])

    def test_occupied_web_state_exits_without_entering_the_reload_retry_loop(self):
        with tempfile.TemporaryDirectory() as directory:
            state_dir = Path(directory) / "state"
            configuration = Path(directory) / "config.json"
            configuration.write_text(json.dumps({"state_dir": str(state_dir), "network_mode": "offline"}))
            with browser_server_lease(state_dir):
                result = self.run_command([str(ROOT / "qode"), "web", "--config", str(configuration)], directory)
            self.assertEqual(result.returncode, FRONTEND_BUSY_EXIT_CODE, result.stderr)
            self.assertIn("web server is already running", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertNotIn("Waiting for a Python code change", result.stdout)

    def test_default_and_explicit_chat_dispatch_to_terminal(self):
        for arguments, environment in (([], {}), (["chat"], {"QODE_RELOAD_SUPERVISED": "1"})):
            configuration, terminal = object(), Mock(return_value=7)
            with self.subTest(arguments=arguments), \
                    patch.dict(os.environ, environment, clear=True), \
                    patch.object(cli.RuntimeConfig, "from_env", return_value=configuration) as load, \
                    patch.dict(sys.modules, {"local_harness.harnesses": SimpleNamespace(launch=terminal)}):
                self.assertEqual(cli.main(arguments), 7)
            load.assert_called_once_with(None)
            terminal.assert_called_once_with(configuration, harness="codex", prompt=None, images=[], resume=False,
                                             session_id=None, last=False, no_alt_screen=False)

    def test_terminal_options_and_config_before_or_after_command(self):
        for arguments in (["--config", "custom.json", "chat"],
                          ["chat", "--config", "custom.json"],
                          ["--config=custom.json"]):
            configuration, terminal = object(), Mock(return_value=0)
            with self.subTest(arguments=arguments), \
                    patch.object(cli.RuntimeConfig, "from_env", return_value=configuration) as load, \
                    patch.dict(sys.modules, {"local_harness.harnesses": SimpleNamespace(launch=terminal)}):
                result = cli.main([*arguments, "--image", "web", "--image", "second.png",
                                   "--no-alt-screen", "Explain both images"])
            self.assertEqual(result, 0)
            load.assert_called_once_with("custom.json")
            terminal.assert_called_once_with(configuration, harness="codex", prompt="Explain both images",
                                             images=["web", "second.png"], resume=False,
                                             session_id=None, last=False, no_alt_screen=True)

    def test_double_dash_allows_a_command_name_as_the_prompt(self):
        terminal = Mock(return_value=0)
        with patch.object(cli.RuntimeConfig, "from_env", return_value=object()), \
                patch.dict(sys.modules, {"local_harness.harnesses": SimpleNamespace(launch=terminal)}):
            cli.main(["--", "web"])
        self.assertEqual(terminal.call_args.kwargs["prompt"], "web")

    def test_resume_picker_session_and_last_dispatch(self):
        for selection, session_id, last in (([], None, False), (["saved-session"], "saved-session", False),
                                           (["--last"], None, True)):
            configuration, terminal = object(), Mock(return_value=0)
            with self.subTest(selection=selection), \
                    patch.object(cli.RuntimeConfig, "from_env", return_value=configuration) as load, \
                    patch.dict(sys.modules, {"local_harness.harnesses": SimpleNamespace(launch=terminal)}):
                cli.main(["--config", "custom.json", "resume", *selection])
            load.assert_called_once_with("custom.json")
            terminal.assert_called_once_with(configuration, harness="codex", prompt=None, images=[], resume=True,
                                             session_id=session_id, last=last, no_alt_screen=False)

    def test_web_passes_only_web_options_to_supervisor(self):
        for arguments in (["--config", "custom.json", "web"], ["web", "--config", "custom.json"]):
            with self.subTest(arguments=arguments), patch.dict(os.environ, {}, clear=True), \
                    patch.object(cli.RuntimeConfig, "from_env", return_value=object()), \
                    patch("scripts.dev_server.main", return_value=75) as supervise:
                self.assertEqual(cli.main([*arguments, "--port", "9001", "--no-reload"]), 75)
            supervise.assert_called_once_with(["--config", "custom.json", "--port", "9001", "--no-reload"])

    def test_supervised_cli_passes_saved_config_and_options_to_server(self):
        for prefix in (["web"], []):
            configuration = object()
            with self.subTest(prefix=prefix), \
                    patch.dict(os.environ, {"QODE_RELOAD_SUPERVISED": "1"}), \
                    patch.object(cli.RuntimeConfig, "from_env", return_value=configuration) as load, \
                    patch("server.run_server", return_value=75) as serve:
                result = cli.main([*prefix, "--config", "custom.json", "--port", "9001", "--no-reload"])
            self.assertEqual(result, 75)
            load.assert_called_once_with("custom.json")
            serve.assert_called_once_with(configuration, port=9001, reload_enabled=False)

    def test_legacy_python_entry_point_preserves_web_dispatch(self):
        import flight_chat
        with patch.object(flight_chat, "qode_main", return_value=75) as launch:
            self.assertEqual(flight_chat.main(["--port", "9001"]), 75)
        launch.assert_called_once_with(["web", "--port", "9001"])

    def test_terminal_startup_error_has_no_traceback(self):
        for failure in (cli.HarnessError("configured model is unavailable"),
                        ValueError("another Qode interface is running"), OSError("cannot start Codex")):
            terminal, error = Mock(side_effect=failure), StringIO()
            with self.subTest(failure=failure), \
                    patch.object(cli.RuntimeConfig, "from_env", return_value=object()), \
                    patch.dict(sys.modules, {"local_harness.harnesses": SimpleNamespace(launch=terminal)}), \
                    redirect_stderr(error):
                self.assertEqual(cli.main([]), 1)
            self.assertEqual(error.getvalue(), f"qode: error: {failure}\n")
