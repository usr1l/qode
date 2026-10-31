"""Terminal configuration, provider gating, and frontend ownership checks."""

import json
import os
from pathlib import Path
import signal
import sys
import tempfile
import unittest
from unittest.mock import patch

from local_harness import RuntimeConfig
from local_harness.runtime import ConfigurationError, Runtime
from local_harness.state import browser_server_lease
from local_harness.terminal import run_terminal


class TerminalTests(unittest.TestCase):
    def test_native_config_is_isolated_and_relay_is_not_persisted(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(executable=sys.executable, state_dir=directory, model="qode")
            runtime = Runtime(config)
            with patch.object(runtime, "start", side_effect=runtime._prepare), patch.dict(os.environ, {
                    "TERM": "xterm-256color", "COLORTERM": "truecolor", "OPENAI_API_KEY": "secret",
                    "CODEX_HOME": "/unrelated/user/codex"}):
                arguments, environment, workspace = runtime.prepare_terminal("http://127.0.0.1:9876/v1")
            self.assertEqual(workspace, Path(directory) / "workspace")
            self.assertEqual(environment["CODEX_HOME"], str(Path(directory) / "codex"))
            self.assertEqual(environment["TERM"], "xterm-256color")
            self.assertEqual(environment["COLORTERM"], "truecolor")
            self.assertNotIn("OPENAI_API_KEY", environment)
            self.assertIn("http://127.0.0.1:9876/v1", " ".join(arguments))
            self.assertIn('"worktrees" = false', " ".join(arguments))
            self.assertIn('"default_mode_request_user_input" = true', " ".join(arguments))
            persisted = (Path(directory) / "codex/config.toml").read_text()
            self.assertIn(config.endpoint, persisted)
            self.assertNotIn("9876", persisted)
            catalog = json.loads(runtime._terminal_catalogs[0].read_text())
            self.assertEqual([row["slug"] for row in catalog["models"]], ["qode"])
            self.assertEqual(catalog["models"][0]["context_window"], config.context_tokens)
            runtime.close()

    def test_clients_keep_independent_catalogs_and_settings(self):
        with tempfile.TemporaryDirectory() as directory, browser_server_lease(directory):
            first = Runtime(RuntimeConfig(executable=sys.executable, state_dir=directory, model="first"))
            second = Runtime(RuntimeConfig(executable=sys.executable, state_dir=directory, model="second",
                                           context_tokens=65536, max_output_tokens=16384))
            with patch.object(first, "start", side_effect=first._prepare), \
                    patch.object(second, "start", side_effect=second._prepare):
                first_args, first_env, _ = first.prepare_terminal("http://127.0.0.1:9876/v1")
                second_args, second_env, _ = second.prepare_terminal("http://127.0.0.1:9877/v1")
            one, two = first._terminal_catalogs[0], second._terminal_catalogs[0]
            self.assertNotEqual(one, two)
            self.assertEqual(first_env["CODEX_HOME"], second_env["CODEX_HOME"])
            self.assertEqual(json.loads(one.read_text())["models"][0]["slug"], "first")
            self.assertEqual(json.loads(two.read_text())["models"][0]["context_window"], 65536)
            self.assertIn('model="first"', first_args)
            self.assertIn('model="second"', second_args)
            first.close()
            self.assertFalse(one.exists())
            self.assertTrue(two.exists())
            second.close()
            self.assertFalse(two.exists())

    def test_noninteractive_invocation_has_no_state_side_effects(self):
        with tempfile.TemporaryDirectory() as directory, patch("sys.stdin.isatty", return_value=False):
            state = Path(directory) / "unused"
            with self.assertRaisesRegex(ConfigurationError, "interactive terminal"):
                run_terminal(RuntimeConfig(state_dir=str(state)))
            self.assertFalse(state.exists())

    def test_native_interrupt_keeps_relay_and_returns_child_exit_code(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=directory, network_mode="offline", model="qode")
            previous = signal.getsignal(signal.SIGINT)
            with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True), \
                    patch("local_harness.terminal.Runtime") as runtime, \
                    patch("local_harness.terminal.ModelManager") as manager, \
                    patch("local_harness.terminal.LocalResponsesAdapter") as adapter, \
                    patch("local_harness.terminal.TerminalControl") as control, \
                    patch("local_harness.terminal_process.subprocess.Popen") as popen, patch("builtins.print"), \
                    patch("local_harness.terminal_process.os.tcgetpgrp", return_value=123), \
                    patch("local_harness.terminal_process.restore_foreground") as restore, \
                    patch("local_harness.terminal_process.signal_terminal"):
                runtime.return_value.prepare_terminal.return_value = (["native", "--no-daemon"], {}, Path(directory))
                control.return_value.__enter__.return_value = "unix:///fixture/control.sock"
                popen.return_value.poll.return_value = 7

                def wait(**kwargs):
                    signal.raise_signal(signal.SIGINT)
                    adapter.return_value.close.assert_not_called()
                    return 7

                popen.return_value.wait.side_effect = wait
                result = run_terminal(config, prompt="initial message", resume=True, last=True, no_alt_screen=True)
                self.assertEqual(result, 7)
                arguments = popen.call_args.args[0][3:]
                self.assertEqual(arguments, ["native", "--remote", "unix:///fixture/control.sock", "--no-alt-screen", "resume", "--include-non-interactive",
                                             "--last", "--", "initial message"])
                before_request = adapter.call_args.kwargs["before_request"]
                manager.return_value.state.return_value = {"ready": True}
                before_request({"model": "qode", "tools": [{"type": "function", "name": "request_user_input"}]})
                manager.return_value.state.assert_called_with("qode", refresh=True)
                manager.return_value.state.reset_mock()
                with self.assertRaisesRegex(ValueError, "configured Qode model"):
                    before_request({"model": "other"})
                with self.assertRaisesRegex(ValueError, "only native clarification"):
                    before_request({"model": "qode", "tools": [{"type": "function", "name": "exec_command"}]})
                manager.return_value.state.assert_not_called()
                manager.return_value.state.return_value = {"ready": False, "message": "Not loaded"}
                with self.assertRaisesRegex(ValueError, "Not loaded"):
                    before_request({"model": "qode"})
                adapter.return_value.close.assert_called_once()
                runtime.return_value.close.assert_called_once()
                control.return_value.__exit__.assert_called_once()
                restore.assert_called_once_with(123)
            self.assertEqual(signal.getsignal(signal.SIGINT), previous)

    def test_failed_native_start_closes_relay_and_releases_frontend(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=directory, network_mode="offline")
            with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True), \
                    patch("local_harness.terminal.Runtime") as runtime, \
                    patch("local_harness.terminal.LocalResponsesAdapter") as adapter:
                runtime.return_value.prepare_terminal.side_effect = ConfigurationError("incompatible configuration")
                with self.assertRaisesRegex(ConfigurationError, "incompatible configuration"):
                    run_terminal(config)
                adapter.return_value.close.assert_called_once()
                runtime.return_value.close.assert_called_once()
            with browser_server_lease(directory):
                pass

    def test_browser_lease_rejects_duplicate_backend_and_foreign_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            with browser_server_lease(directory):
                with self.assertRaisesRegex(ValueError, "web server is already running"):
                    with browser_server_lease(directory):
                        self.fail("A second web backend must not start")
            with browser_server_lease(directory):
                pass
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "personal.txt").write_text("keep")
            with self.assertRaisesRegex(ValueError, "belong to this application"):
                with browser_server_lease(directory):
                    self.fail("Foreign state must not be adopted")
            self.assertEqual(sorted(path.name for path in Path(directory).iterdir()), ["personal.txt"])


if __name__ == "__main__":
    unittest.main()
