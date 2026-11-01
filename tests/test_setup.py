"""Setup preserves saved data and uses explicit, portable configuration."""

from contextlib import redirect_stdout
from dataclasses import replace
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import pty
import select
import signal
import subprocess
import sys
import termios
import time

from local_harness.config import RuntimeConfig, save_settings, saved_settings
from local_harness.harnesses import choose_harness, launch, claude_profile
from local_harness.setup_workflow import _choose_context, _choose_output, guided_setup, register_launcher
from local_harness.external_terminal import build_launch
from local_harness.installation import endpoint_candidates, linux_node


class SetupTests(unittest.TestCase):
    def test_fresh_setup_configures_codex_without_harness_menu_or_implicit_install(self):
        for available in (True, False):
            with self.subTest(available=available), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "config.json"
                config = RuntimeConfig(state_dir=str(Path(directory) / "state"))
                prompts = []
                def answer(prompt):
                    prompts.append(prompt)
                    return ""
                with patch("local_harness.setup_workflow.saved_settings", return_value=config), \
                     patch("local_harness.setup_workflow.endpoint_candidates", return_value=[config.endpoint]), \
                     patch("local_harness.setup_workflow.ModelManager") as manager, \
                     patch("local_harness.setup_workflow.linux_node", return_value="/linux/node"), \
                     patch("local_harness.setup_workflow.discover_executable", return_value=""), \
                     patch("local_harness.setup_workflow.shutil.which", return_value=None), \
                     patch("local_harness.harnesses.describe_harness"), \
                     patch("local_harness.harnesses.executable_version", side_effect=None if available else ValueError("missing")), \
                     patch("local_harness.harnesses.subprocess.run") as install, \
                     redirect_stdout(io.StringIO()) as output:
                    manager.return_value._catalog.return_value = []
                    self.assertEqual(guided_setup(path, ask=answer, register_path=False), 0)
                    install.assert_not_called()
                self.assertEqual(saved_settings(path).terminal_harness, "codex")
                self.assertNotIn("Terminal harness", output.getvalue())
                self.assertEqual("Install private Codex" in output.getvalue(), not available)
                if not available:
                    self.assertIn("Codex is unavailable", output.getvalue())

    def test_migration_is_read_only_until_atomic_save_with_exact_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            original = b'{"model":"old-alias","timeout_seconds":180,"executable":"/cache/0.163.0-qode.1/codex"}\n'
            path.write_bytes(original)
            config = saved_settings(path)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(config.terminal_harness, "codex")
            self.assertEqual(config.model, "old-alias")
            self.assertIn("qode.1", config.legacy_codex_executable)
            with patch("local_harness.state.os.replace", side_effect=OSError("fixture full disk")):
                with self.assertRaises(OSError):
                    save_settings(config, path)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(next(path.parent.glob("*.before-setup-*")).read_bytes(), original)
            backup = save_settings(config, path)
            self.assertEqual(backup.read_bytes(), original)
            self.assertEqual(saved_settings(path), config)
            self.assertIsNone(save_settings(config, path))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_invalid_or_symlink_configuration_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            for content in ('{"model":"a","model":"b"}', '{bad', '{"schema_version":9}', '{"foreign":true}'):
                path.write_text(content)
                with self.subTest(content=content), self.assertRaises(ValueError):
                    saved_settings(path)
                self.assertEqual(path.read_text(), content)
            target = Path(directory) / "target"
            target.write_text('{}')
            path.unlink()
            path.symlink_to(target)
            with self.assertRaises(ValueError):
                save_settings(RuntimeConfig(), path)
            self.assertTrue(path.is_symlink())

    def test_repeat_setup_with_no_downloaded_model_preserves_history_and_profiles(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            history = Path(directory) / "native-history"
            history.write_bytes(b'private history sentinel')
            config = RuntimeConfig(state_dir=str(Path(directory) / "state"), terminal_harness="claude",
                                   harnesses={"claude": claude_profile()}, model_load_options={"gpu": {"ratio": .22}})
            save_settings(config, path)
            for attempt in range(2):
                with patch("local_harness.setup_workflow.ModelManager") as manager, \
                     patch("local_harness.setup_workflow.linux_node", return_value="/linux/node"), \
                     patch("local_harness.setup_workflow.discover_executable", return_value=""), \
                     patch("local_harness.setup_workflow.shutil.which", return_value=None), \
                     patch("local_harness.setup_workflow.endpoint_candidates", return_value=[config.endpoint]), \
                     redirect_stdout(io.StringIO()) as output:
                    manager.return_value._catalog.return_value = []
                    self.assertEqual(guided_setup(path, ask=lambda _: "", register_path=False), 0)
                    manager.return_value.adapter.begin.assert_not_called()
                self.assertIn("Next: download a model, then rerun qode setup.", output.getvalue())
                self.assertNotIn("Terminal harness", output.getvalue())
                self.assertNotIn("Next: qode load, then qode.", output.getvalue())
                result = saved_settings(path)
                self.assertEqual(result.terminal_harness, "codex")
                self.assertEqual(result.harnesses, config.harnesses)
                self.assertEqual(result.model_load_options, config.model_load_options)
                self.assertEqual(history.read_bytes(), b'private history sentinel')

    def test_failed_connection_is_visible_and_preserves_saved_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            save_settings(RuntimeConfig(state_dir=str(Path(directory) / "state")), path)
            original = path.read_bytes()
            with patch("local_harness.setup_workflow.ModelManager") as manager, \
                    patch("local_harness.setup_workflow.linux_node", return_value="/linux/node"), \
                    patch("local_harness.setup_workflow.endpoint_candidates", return_value=["http://127.0.0.1:1234/v1"]), \
                    redirect_stdout(io.StringIO()) as output:
                manager.return_value._catalog.side_effect = ValueError("Server unavailable")
                self.assertEqual(guided_setup(path, ask=lambda _: "", register_path=False), 1)
                manager.return_value.adapter.close.assert_called_once()
            self.assertIn("Checking LM Studio connection...", output.getvalue())
            self.assertIn("Connection could not be verified", output.getvalue())
            self.assertIn("Server unavailable", output.getvalue())
            self.assertEqual(path.read_bytes(), original)

    def test_real_setup_selects_windows_with_arrows_and_cancel_preserves_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            configuration = root / "config.json"
            save_settings(RuntimeConfig(deployment="linux", state_dir=str(root / "state")), configuration)
            original = configuration.read_bytes()
            history = root / "history"
            history.write_bytes(b"saved conversation")
            master, slave = pty.openpty()
            attributes = termios.tcgetattr(slave)
            command = [sys.executable, str(Path(__file__).resolve().parents[1] / "cli.py"), "setup", "--config", str(configuration), "--no-path"]
            process = subprocess.Popen(command, stdin=slave, stdout=slave, stderr=slave,
                                       env={**os.environ, "TERM": "xterm-256color", "COLUMNS": "100", "LINES": "24"})
            output = b""
            def read_until(marker):
                nonlocal output
                deadline = time.monotonic() + 5
                while marker not in output and time.monotonic() < deadline:
                    if select.select([master], [], [], .1)[0]:
                        output += os.read(master, 65536)
                self.assertIn(marker, output, output.decode(errors="replace"))
            try:
                read_until(b"Enter: confirm")
                os.write(master, b"\x1b[B\r")
                read_until(b"Linux Node 22+ executable")
                self.assertIn(b"Inference host: WSL with Windows", output)
                process.send_signal(signal.SIGINT)
                self.assertEqual(process.wait(timeout=5), 130)
                self.assertEqual(termios.tcgetattr(slave), attributes)
                self.assertEqual(configuration.read_bytes(), original)
                self.assertEqual(history.read_bytes(), b"saved conversation")
                self.assertFalse((root / "state").exists())
            finally:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=5)
                os.close(master)
                os.close(slave)

    def test_declining_path_and_unknown_shell_leave_shell_files_untouched(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            rc = home / ".bashrc"
            rc.write_text("# personal\n")
            with redirect_stdout(io.StringIO()):
                register_launcher(home=home, ask=lambda _: "n", shell="bash")
            self.assertFalse((home / ".local").exists())
            answers = iter(["y", "n"])
            with patch.dict(os.environ, {"PATH": "/usr/bin"}), redirect_stdout(io.StringIO()):
                register_launcher(home=home, ask=lambda _: next(answers), shell="bash")
            self.assertTrue((home / ".local/bin/qode").is_symlink())
            self.assertEqual(rc.read_text(), "# personal\n")
            with patch.dict(os.environ, {"PATH": "/usr/bin", "COLUMNS": "40"}), redirect_stdout(io.StringIO()) as output:
                register_launcher(home=home, ask=lambda _: "y", shell="fish")
            self.assertFalse((home / ".config/fish").exists())
            self.assertIn('export PATH="$HOME/.local/bin:$PATH"', output.getvalue())

    def test_retained_builtin_module_needs_no_codex(self):
        config = RuntimeConfig(executable="/missing/codex", terminal_harness="qode")
        with patch("local_harness.basic_chat.run_chat", return_value=7) as chat, \
             patch("local_harness.runtime.Runtime.start", side_effect=AssertionError("Codex must be absent")):
            self.assertEqual(launch(config), 7)
        chat.assert_called_once_with(config)
        self.assertEqual(choose_harness(config, "qode"), config)

    def test_custom_arguments_are_literal_and_credentials_are_removed(self):
        import sys
        config = RuntimeConfig(model="local-instance")
        profile = {"executable": sys.executable, "args": ["$(touch /tmp/forbidden)", "{model}"],
                   "env": {"MY_ENDPOINT": "{endpoint}", "MY_MODEL": "{model}"},
                   "resume_args": ["--resume", "{session_id}"]}
        with patch.dict(os.environ, {"OPENAI_API_KEY": "secret", "ANTHROPIC_AUTH_TOKEN": "secret", "HTTPS_PROXY": "cloud",
                                    "CLAUDE_CODE_USE_BEDROCK": "1", "ANTHROPIC_CUSTOM_HEADERS": "Authorization: cloud"}):
            argv, env = build_launch(config, profile, "http://127.0.0.1:7654/v1", resume=True, session_id="foreign-id")
        self.assertIn("$(touch /tmp/forbidden)", argv)
        self.assertEqual(argv[-2:], ["--resume", "foreign-id"])
        self.assertEqual(env["MY_MODEL"], "local-instance")
        self.assertEqual(env["MY_ENDPOINT"], "http://127.0.0.1:7654/v1")
        self.assertNotIn("OPENAI_API_KEY", env)
        self.assertNotIn("ANTHROPIC_AUTH_TOKEN", env)
        self.assertNotIn("HTTPS_PROXY", env)
        self.assertNotIn("CLAUDE_CODE_USE_BEDROCK", env)
        self.assertNotIn("ANTHROPIC_CUSTOM_HEADERS", env)
        with self.assertRaisesRegex(ValueError, "attachment"):
            build_launch(config, profile, "http://127.0.0.1:1/v1", images=["example.png"])
        with self.assertRaisesRegex(ValueError, "Resume"):
            build_launch(config, {**profile, "resume_args": []}, "http://127.0.0.1:1/v1", resume=True)

    def test_wsl_candidates_use_route_and_windows_node_is_rejected(self):
        with patch("local_harness.installation.is_wsl", return_value=True), \
             patch("local_harness.installation.capture", return_value="default via 172.31.96.1 dev eth0"):
            self.assertIn("http://172.31.96.1:1234/v1", endpoint_candidates("http://127.0.0.1:1234/v1"))
        with patch("local_harness.installation.shutil.which", return_value="/mnt/c/node.exe"), \
             patch("local_harness.executables.capture", return_value='{"platform":"win32","major":22}'):
            with self.assertRaisesRegex(ValueError, "Linux Node"):
                linux_node("node.exe")

    def test_claude_profile_uses_local_origin_and_same_model_for_background_requests(self):
        import sys
        config = RuntimeConfig(model="local-instance")
        profile = claude_profile(sys.executable)
        argv, environment = build_launch(config, profile, "http://127.0.0.1:7654/v1", resume=True, session_id="native-claude-session")
        self.assertEqual(argv[-4:], ["--model", "local-instance", "--resume", "native-claude-session"])
        self.assertEqual(environment["ANTHROPIC_BASE_URL"], "http://127.0.0.1:7654")
        self.assertEqual(environment["ANTHROPIC_AUTH_TOKEN"], "lmstudio")
        for name in ("ANTHROPIC_MODEL", "ANTHROPIC_DEFAULT_HAIKU_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL", "ANTHROPIC_DEFAULT_OPUS_MODEL"):
            self.assertEqual(environment[name], config.model)

    def test_setup_selects_small_model_and_preserves_explicit_portable_load_options(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            config = RuntimeConfig(state_dir=str(Path(directory) / "state"))
            save_settings(config, path)
            with patch("local_harness.setup_workflow.ModelManager") as manager, \
                 patch("local_harness.setup_workflow.linux_node", return_value="/linux/node"), \
                 patch("local_harness.setup_workflow.discover_executable", return_value=""), \
                 patch("local_harness.setup_workflow.shutil.which", return_value=None), \
                 redirect_stdout(io.StringIO()):
                manager.return_value._catalog.return_value = [{"key":"small-model", "type":"llm", "max_context_length":4096}]
                self.assertEqual(guided_setup(path, ask=lambda _: "", register_path=False), 0)
            result = saved_settings(path)
            self.assertEqual(result.default_model_key, "small-model")
            self.assertEqual(result.context_tokens, 4096)
            self.assertEqual(result.max_output_tokens, 512)
            self.assertEqual(result.model_load_options, {})


class ContextSelectionTests(unittest.TestCase):
    def test_common_presets_and_default_starting_suggestion(self):
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(_choose_context(RuntimeConfig(), 262144, ask=lambda _: ""), 32768)
            self.assertEqual(_choose_context(RuntimeConfig(), 262144, ask=lambda _: "3"), 16384)
        for label in ("4K (4,096 tokens)", "8K (8,192 tokens)", "16K (16,384 tokens)",
                      "32K (32,768 tokens); suggested starting point", "64K (65,536 tokens)",
                      "128K (131,072 tokens)", "256K (262,144 tokens)", "Custom..."):
            self.assertIn(label, output.getvalue())

    def test_model_limit_and_nonstandard_saved_value_remain_selectable(self):
        cases = [(RuntimeConfig(), 6000, 6000),
                 (RuntimeConfig(context_tokens=24576), 65536, 24576),
                 (RuntimeConfig(), 2048, 2048)]
        for config, maximum, expected in cases:
            with self.subTest(maximum=maximum), redirect_stdout(io.StringIO()) as output:
                self.assertEqual(_choose_context(config, maximum, ask=lambda _: ""), expected)
            if maximum < 32768:
                self.assertNotIn("32K", output.getvalue())
            self.assertIn(f"{maximum:,} tokens", output.getvalue())

    def test_custom_value_retries_invalid_input_and_enforces_model_limit(self):
        answers = iter(["Custom... (enter a token count)", "invalid", "1023", "65537", "49152"])
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(_choose_context(RuntimeConfig(), 65536, ask=lambda _: next(answers)), 49152)
        self.assertIn("Enter a whole number", output.getvalue())
        self.assertEqual(output.getvalue().count("Context must be between 1,024 and 65,536"), 2)

    def test_custom_default_and_application_limit(self):
        for answers, expected in [(["Custom... (enter a token count)", ""], 32768),
                                  (["Custom... (enter a token count)", "262145", "262144"], 262144)]:
            replies = iter(answers)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(_choose_context(RuntimeConfig(), 1048576, ask=lambda _: next(replies)), expected)

    def test_invalid_model_context_is_rejected_before_prompting(self):
        for maximum in (None, True, "32768", 512):
            with self.subTest(maximum=maximum), self.assertRaisesRegex(ValueError, "supported context"):
                _choose_context(RuntimeConfig(), maximum, ask=lambda _: self.fail("Do not prompt for unsupported models"))

    def test_custom_setup_saves_only_on_completion_and_preserves_history(self):
        for cancelled in (None, "context", "output"):
            with self.subTest(cancelled=cancelled), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "config.json"
                config = RuntimeConfig(state_dir=str(Path(directory) / "state"))
                save_settings(config, path)
                original = path.read_bytes()
                history = Path(directory) / "history"
                history.write_bytes(b"saved conversation")
                answers = iter(["", "", "", "", "", "Custom... (enter a token count)", "49152",
                                "Custom... (enter a token count)", "6000", "", ""])

                def ask(prompt):
                    if cancelled and prompt.startswith(f"Custom {cancelled} tokens"):
                        raise KeyboardInterrupt()
                    return next(answers)

                with patch("local_harness.setup_workflow.ModelManager") as manager, \
                     patch("local_harness.setup_workflow.linux_node", return_value="/linux/node"), \
                     patch("local_harness.setup_workflow.discover_executable", return_value=""), \
                     patch("local_harness.setup_workflow.shutil.which", return_value=None), \
                     patch("local_harness.setup_workflow.endpoint_candidates", return_value=[config.endpoint]), \
                     redirect_stdout(io.StringIO()):
                    manager.return_value._catalog.return_value = [{"key": "fixture", "type": "llm", "max_context_length": 65536}]
                    if cancelled:
                        with self.assertRaises(KeyboardInterrupt):
                            guided_setup(path, ask=ask, register_path=False)
                    else:
                        self.assertEqual(guided_setup(path, ask=ask, register_path=False), 0)
                    manager.return_value.adapter.begin.assert_not_called()
                if cancelled:
                    self.assertEqual(path.read_bytes(), original)
                    self.assertFalse(list(path.parent.glob("*.before-setup-*")))
                else:
                    self.assertEqual(saved_settings(path).context_tokens, 49152)
                    self.assertEqual(saved_settings(path).max_output_tokens, 6000)
                    self.assertEqual(next(path.parent.glob("*.before-setup-*")).read_bytes(), original)
                self.assertEqual(history.read_bytes(), b"saved conversation")


class OutputSelectionTests(unittest.TestCase):
    def test_output_presets_and_default_starting_suggestion(self):
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(_choose_output(RuntimeConfig(), 32768, ask=lambda _: ""), 4096)
            self.assertEqual(_choose_output(RuntimeConfig(), 32768, ask=lambda _: "3"), 1024)
        for label in ("256 tokens", "512 tokens", "1K (1,024 tokens)", "2K (2,048 tokens)",
                      "4K (4,096 tokens); suggested starting point", "8K (8,192 tokens)",
                      "16K (16,384 tokens)", "Custom..."):
            self.assertIn(label, output.getvalue())

    def test_saved_values_are_retained_and_smaller_context_uses_valid_default(self):
        cases = [(6000, 32768, 6000), (8192, 16384, 8192), (4096, 4096, 512), (1, 1024, 1)]
        for saved, context, expected in cases:
            with self.subTest(saved=saved, context=context), redirect_stdout(io.StringIO()) as output:
                config = RuntimeConfig(max_output_tokens=saved)
                self.assertEqual(_choose_output(config, context, ask=lambda _: ""), expected)
            self.assertIn(f"{min(16384, context - 1):,} tokens", output.getvalue())
            if context <= 4096:
                self.assertNotIn("4K (4,096 tokens)", output.getvalue())
            if context <= 16384:
                self.assertNotIn("16K (16,384 tokens)", output.getvalue())

    def test_custom_output_retries_invalid_input_and_enforces_both_limits(self):
        cases = [(4096, ["invalid", "0", "4096", "3072"], 3072),
                 (32768, ["16385", "16384"], 16384), (32768, [""], 4096)]
        for context, values, expected in cases:
            replies = iter(["Custom... (enter a token count)", *values])
            with self.subTest(context=context, values=values), redirect_stdout(io.StringIO()):
                self.assertEqual(_choose_output(RuntimeConfig(), context, ask=lambda _: next(replies)), expected)


if __name__ == "__main__":
    unittest.main()
