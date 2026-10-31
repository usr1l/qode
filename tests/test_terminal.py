"""Terminal configuration, provider gating, and frontend ownership checks."""

import os
from pathlib import Path
import signal
import sys
import tempfile
import unittest
from unittest.mock import patch

from local_harness import RuntimeConfig
from local_harness.runtime import ConfigurationError, Runtime
from local_harness.codex_launch import prepare_terminal
from local_harness.state import browser_server_lease
from local_harness.terminal import run_terminal


class TerminalTests(unittest.TestCase):
    def test_native_config_and_permissions_are_preserved_and_relay_is_not_persisted(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(executable=sys.executable, state_dir=directory, model="qode")
            home = Path(directory) / "codex"
            home.mkdir()
            native = 'sandbox_mode = "read-only"\napproval_policy = "on-request"\n[features]\nplugins = true\n'
            (home / "config.toml").write_text(native)
            # Keep the fixture recognized as application-owned state.
            (Path(directory) / ".local-harness-state").touch()
            with patch.dict(os.environ, {
                    "TERM": "xterm-256color", "COLORTERM": "truecolor", "OPENAI_API_KEY": "secret",
                    "CODEX_HOME": "/unrelated/user/codex"}):
                arguments, environment, workspace = prepare_terminal(config, "http://127.0.0.1:9876/v1")
            self.assertEqual(workspace, Path.cwd())
            self.assertEqual(environment["CODEX_HOME"], str(Path(directory) / "codex"))
            self.assertEqual(environment["TERM"], "xterm-256color")
            self.assertEqual(environment["COLORTERM"], "truecolor")
            self.assertEqual(environment["HOME"], os.environ["HOME"])
            self.assertIn("http://127.0.0.1:9876/v1", " ".join(arguments))
            for setting in ("features=", "sandbox_mode=", "approval_policy=", "mcp_servers=", "web_search=", "base_instructions=", "model_catalog_json="):
                self.assertFalse(any(value.startswith(setting) for value in arguments), setting)
            persisted = (Path(directory) / "codex/config.toml").read_text()
            self.assertEqual(persisted, native)

    def test_clients_keep_independent_settings_and_browser_does_not_write_native_config(self):
        with tempfile.TemporaryDirectory() as directory, browser_server_lease(directory):
            first = RuntimeConfig(executable=sys.executable, state_dir=directory, model="first")
            second = RuntimeConfig(executable=sys.executable, state_dir=directory, model="second",
                                   context_tokens=65536, max_output_tokens=16384)
            first_args, first_env, _ = prepare_terminal(first, "http://127.0.0.1:9876/v1")
            second_args, second_env, _ = prepare_terminal(second, "http://127.0.0.1:9877/v1")
            self.assertEqual(first_env["CODEX_HOME"], second_env["CODEX_HOME"])
            self.assertIn('model="first"', first_args)
            self.assertIn('model="second"', second_args)
            self.assertIn('model_context_window=65536', second_args)
            home = Path(directory) / "codex"
            user_config = 'approval_policy = "on-request"\n'
            (home / "config.toml").write_text(user_config)
            runtime = Runtime(first)
            runtime._prepare()
            self.assertEqual((home / "config.toml").read_text(), user_config)
            self.assertIn('"shell_tool" = false', " ".join(runtime._native_arguments()))
            runtime.close()

    def test_generated_config_migration_backs_up_history_and_does_not_repeat(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(executable=sys.executable, state_dir=directory)
            runtime = Runtime(config)
            runtime._prepare()
            home = Path(directory) / "codex"
            from local_harness.runtime import _toml_value
            old = "\n".join(key + " = " + _toml_value(value) for key, value in runtime._settings().items()) + "\n"
            (home / "config.toml").write_text(old)
            (home / "saved-history").write_text("keep")
            prepare_terminal(config, "http://127.0.0.1:9876/v1")
            backups = list(home.glob("config.toml.before-native-terminal-*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(), old)
            self.assertFalse((home / "config.toml").exists())
            self.assertEqual((home / "saved-history").read_text(), "keep")
            prepare_terminal(config, "http://127.0.0.1:9877/v1")
            self.assertEqual(list(home.glob("config.toml.before-native-terminal-*")), backups)
            # After migration, an explicit native choice of the old settings
            # belongs to the user and must not be retired on another launch.
            (home / "config.toml").write_text(old)
            prepare_terminal(config, "http://127.0.0.1:9878/v1")
            self.assertEqual((home / "config.toml").read_text(), old)
            self.assertEqual(list(home.glob("config.toml.before-native-terminal-*")), backups)
            runtime.close()

    def test_failed_migration_preserves_existing_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(executable=sys.executable, state_dir=directory)
            runtime = Runtime(config)
            runtime._prepare()
            from local_harness.runtime import _toml_value
            old = "\n".join(key + " = " + _toml_value(value) for key, value in runtime._settings().items()) + "\n"
            path = Path(directory) / "codex/config.toml"
            path.write_text(old)
            with patch.object(Path, "rename", side_effect=OSError("cannot save backup")):
                with self.assertRaisesRegex(OSError, "cannot save backup"):
                    prepare_terminal(config, "http://127.0.0.1:9876/v1")
            self.assertEqual(path.read_text(), old)
            runtime.close()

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
                    patch("local_harness.terminal.prepare_terminal") as prepare, \
                    patch("local_harness.terminal.ModelManager") as manager, \
                    patch("local_harness.terminal.LocalResponsesAdapter") as adapter, \
                    patch("local_harness.terminal_process.subprocess.Popen") as popen, patch("builtins.print"), \
                    patch("local_harness.terminal_process.os.tcgetpgrp", return_value=123), \
                    patch("local_harness.terminal_process.restore_foreground") as restore, \
                    patch("local_harness.terminal_process.signal_terminal"):
                prepare.return_value = (["native", "--no-daemon"], {}, Path(directory))
                popen.return_value.poll.return_value = 7

                def wait(**kwargs):
                    signal.raise_signal(signal.SIGINT)
                    adapter.return_value.close.assert_not_called()
                    return 7

                popen.return_value.wait.side_effect = wait
                result = run_terminal(config, prompt="initial message", resume=True, last=True, no_alt_screen=True)
                self.assertEqual(result, 7)
                arguments = popen.call_args.args[0][3:]
                self.assertEqual(arguments, ["native", "--no-daemon", "--no-alt-screen", "resume", "--all", "--include-non-interactive",
                                             "--last", "--", "initial message"])
                before_request = adapter.call_args.kwargs["before_request"]
                manager.return_value.state.return_value = {"ready": True}
                before_request({"model": "qode", "tools": [{"type": "function", "name": "request_user_input"}]})
                manager.return_value.state.assert_called_with("qode", refresh=True)
                manager.return_value.state.reset_mock()
                with self.assertRaisesRegex(ValueError, "configured Qode model"):
                    before_request({"model": "other"})
                for tools in ([{"type": "function", "name": "exec_command"}],
                              [{"type": "function", "name": "read_mcp_resource"}],
                              [{"type": "custom", "name": "apply_patch"}], [{"type": "web_search"}]):
                    before_request({"model": "qode", "tools": tools})
                manager.return_value.state.return_value = {"ready": False, "message": "Not loaded"}
                with self.assertRaisesRegex(ValueError, "Not loaded"):
                    before_request({"model": "qode"})
                adapter.return_value.close.assert_called_once()
                manager.return_value.adapter.close.assert_called_once()
                restore.assert_called_once_with(123)
            self.assertEqual(signal.getsignal(signal.SIGINT), previous)

    def test_failed_native_start_closes_relay_and_releases_frontend(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=directory, network_mode="offline")
            with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True), \
                    patch("local_harness.terminal.prepare_terminal") as prepare, \
                    patch("local_harness.terminal.ModelManager") as manager, \
                    patch("local_harness.terminal.LocalResponsesAdapter") as adapter:
                prepare.side_effect = ConfigurationError("incompatible configuration")
                with self.assertRaisesRegex(ConfigurationError, "incompatible configuration"):
                    run_terminal(config)
                adapter.return_value.close.assert_called_once()
                manager.return_value.adapter.close.assert_called_once()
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
