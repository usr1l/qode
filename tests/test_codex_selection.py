"""Unpinned Codex selection and private installation using local CLI fixtures."""

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig, saved_settings
from local_harness.executables import default_codex_executable
from local_harness.harnesses import available_harnesses, choose_harness, executable_version, launch


def write_codex(path, version="0.166.0"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!{sys.executable}\nimport sys\nassert sys.argv[1:] == ['--version']\nprint({('codex-cli ' + version)!r})\n")
    path.chmod(0o700)


class CodexSelectionTests(unittest.TestCase):
    def test_setup_and_launch_accept_other_upstream_releases_without_installing(self):
        with tempfile.TemporaryDirectory() as directory:
            executable = Path(directory) / "codex"
            for version in ("0.163.0", "0.166.0", "0.999.0-alpha.1"):
                write_codex(executable, version)
                config = RuntimeConfig(executable=str(executable), state_dir=str(Path(directory) / "state"))
                row = next(row for row in available_harnesses(config) if row["name"] == "codex")
                self.assertEqual(row["status"], "open source; codex-cli " + version)
                with redirect_stdout(io.StringIO()), patch("local_harness.harnesses.confirm") as confirm:
                    selected = choose_harness(config, "codex")
                self.assertEqual(selected.terminal_harness, "codex")
                self.assertEqual(selected.executable, str(executable))
                confirm.assert_not_called()
                with patch("local_harness.terminal.run_terminal", return_value=7) as terminal:
                    self.assertEqual(launch(selected), 7)
                terminal.assert_called_once_with(selected)

    def test_non_codex_and_historical_branded_executables_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "codex"
            write_codex(path, "0.163.0-qode.1")
            original = path.read_bytes()
            with self.assertRaisesRegex(ValueError, "upstream Codex"):
                executable_version(str(path), codex=True)
            self.assertEqual(path.read_bytes(), original)
            write_codex(path)
            path.write_text(path.read_text().replace("codex-cli", "other-cli"))
            with self.assertRaisesRegex(ValueError, "Codex CLI version"):
                executable_version(str(path), codex=True)

    def test_default_discovery_prefers_path_and_preserves_private_installations(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            current = root / "bin/codex"
            private = root / ".local/share/qode/codex/node_modules/.bin/codex"
            legacy = root / ".local/share/qode/codex/0.163.0/node_modules/.bin/codex"
            for path in (current, private, legacy):
                write_codex(path)
            configuration = root / "config.json"
            configuration.write_text(json.dumps({"state_dir": str(root / "state")}))
            with patch.dict(os.environ, {"HOME": str(root), "PATH": str(current.parent)}, clear=True):
                for expected in (current, private, legacy):
                    self.assertEqual(default_codex_executable(), str(expected))
                    self.assertEqual(saved_settings(configuration).executable, str(expected))
                    self.assertEqual(RuntimeConfig.from_env(configuration).executable, str(expected))
                    expected.unlink()
                self.assertEqual(default_codex_executable(), "codex")
                write_codex(current)
                write_codex(legacy)
                configuration.write_text(json.dumps({"executable": str(legacy), "state_dir": str(root / "state")}))
                original = configuration.read_bytes()
                self.assertEqual(saved_settings(configuration).executable, str(legacy))
                self.assertEqual(RuntimeConfig.from_env(configuration).executable, str(legacy))
                self.assertEqual(configuration.read_bytes(), original)
                self.assertTrue(legacy.exists())
                self.assertFalse((root / "state").exists())

    def test_private_install_uses_unversioned_package_and_never_replaces_path_codex(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            npm = root / "npm"
            arguments = root / "arguments.json"
            current = root / "bin/codex"
            write_codex(current)
            original = current.read_bytes()
            code = current.read_text()
            npm.write_text(f"#!{sys.executable}\nimport json, pathlib, sys\n"
                           f"pathlib.Path({str(arguments)!r}).write_text(json.dumps(sys.argv[1:]))\n"
                           "root = pathlib.Path(sys.argv[sys.argv.index('--prefix') + 1])\n"
                           "target = root / 'node_modules/.bin/codex'\n"
                           f"target.parent.mkdir(parents=True, exist_ok=True)\ntarget.write_text({code!r})\ntarget.chmod(0o700)\n")
            npm.chmod(0o700)
            config = RuntimeConfig(executable=str(root / "missing"))
            with patch.dict(os.environ, {"HOME": str(root)}), \
                 patch("local_harness.harnesses.prerequisites", return_value=(sys.executable, str(npm))), \
                 redirect_stdout(io.StringIO()):
                selected = choose_harness(config, "codex", ask=lambda _: "y")
            args = json.loads(arguments.read_text())
            self.assertEqual(args, ["install", "--prefix", str(root / ".local/share/qode/codex"),
                                    "--no-audit", "--no-fund", "@openai/codex"])
            self.assertEqual(selected.executable, str(root / ".local/share/qode/codex/node_modules/.bin/codex"))
            self.assertEqual(executable_version(selected.executable, codex=True)[1], "codex-cli 0.166.0")
            self.assertEqual(current.read_bytes(), original)

    def test_declining_install_and_path_keeps_preference(self):
        config = RuntimeConfig(executable="/fixture/absent/codex")
        answers = iter(["n", ""])
        with patch("local_harness.harnesses.prerequisites") as install, redirect_stdout(io.StringIO()):
            self.assertEqual(choose_harness(config, "codex", ask=lambda _: next(answers)), config)
        install.assert_not_called()


if __name__ == "__main__":
    unittest.main()
