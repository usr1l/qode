"""Availability, short chooser groups, and explicit profile configuration."""

from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.harness_profiles import configure_harness
from local_harness.harnesses import available_harnesses, choose_harness, print_harnesses


class HarnessCatalogTests(unittest.TestCase):
    def test_installed_and_configured_are_separate_from_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(executable="/missing/codex", state_dir=directory,
                                   harnesses={"custom-agent": {"executable": sys.executable, "args": []}})
            rows = {row["name"]: row for row in available_harnesses(config)}
            self.assertEqual(rows["qode"]["availability"], "built-in")
            self.assertEqual(rows["codex"]["availability"], "missing")
            self.assertEqual(rows["pi"]["availability"], "needs configuration")
            self.assertEqual(rows["custom-agent"]["availability"], "installed")
            with redirect_stdout(io.StringIO()) as output:
                print_harnesses(config)
            self.assertIn("Available locally", output.getvalue())
            self.assertIn("Install or configure", output.getvalue())
            self.assertIn("not tested live", output.getvalue())
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_chooser_labels_do_not_include_version_license_or_compatibility(self):
        rows = [{"name": "codex", "label": "Codex CLI", "availability": "missing", "status": "long diagnostic"},
                {"name": "qode", "label": "Qode", "availability": "built-in", "status": "long diagnostic"}]
        with patch("local_harness.harnesses.available_harnesses", return_value=rows), \
                patch("local_harness.harnesses.select_option", return_value="qode") as select:
            config = RuntimeConfig(terminal_harness="qode")
            self.assertEqual(choose_harness(config), config)
        self.assertEqual(select.call_args.args[1], [("qode", "Qode (built-in)"), ("codex", "Codex CLI"), ("__custom__", "Custom...")])
        self.assertEqual(select.call_args.kwargs["groups"], {"qode": "Available locally", "codex": "Install or configure",
                                                           "__custom__": "Install or configure"})

    def test_configure_preserves_defaults_and_edits_only_the_requested_profile(self):
        original = {"executable": sys.executable, "args": ["old", "{model}"], "env": {"BASE": "{endpoint}"}}
        config = RuntimeConfig(harnesses={"agent": original, "other": {"executable": sys.executable}})
        replies = iter(["", '["new", "{model}"]', "", "[]", '["resume", "{session_id}"]', '["--image", "{image}"]', ""])
        with redirect_stdout(io.StringIO()):
            result = configure_harness(config, "agent", ask=lambda _: next(replies))
        self.assertEqual(result.terminal_harness, config.terminal_harness)
        self.assertEqual(result.harnesses["other"], config.harnesses["other"])
        self.assertEqual(result.harnesses["agent"]["args"], ["new", "{model}"])
        self.assertEqual(result.harnesses["agent"]["env"], original["env"])
        self.assertEqual(result.harnesses["agent"]["version_args"], [])
        self.assertEqual(config.harnesses["agent"], original)

    def test_invalid_or_cancelled_profile_does_not_change_original(self):
        config = RuntimeConfig(harnesses={"agent": {"executable": sys.executable}})
        replies = iter(["", '"not an argument array"', "", "", "", "", ""])
        with redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
            configure_harness(config, "agent", ask=lambda _: next(replies))
        with self.assertRaises(KeyboardInterrupt):
            configure_harness(config, "agent", ask=lambda _: (_ for _ in ()).throw(KeyboardInterrupt()))
        self.assertEqual(config.harnesses, {"agent": {"executable": sys.executable}})

    def test_profile_named_custom_is_distinct_from_the_new_profile_action(self):
        config = RuntimeConfig(harnesses={"custom": {"executable": sys.executable}})
        with patch("local_harness.harnesses.select_option", return_value="custom"), redirect_stdout(io.StringIO()):
            selected = choose_harness(config, ask=lambda _: self.fail("Do not recreate an existing profile"))
        self.assertEqual(selected.terminal_harness, "custom")

    def test_claude_profile_honors_custom_version_arguments_without_losing_mappings(self):
        profile = {"executable": sys.executable, "args": ["own-arguments"], "env": {"ENDPOINT": "{endpoint}"},
                   "version_args": [], "protocol": "anthropic"}
        config = RuntimeConfig(harnesses={"claude": profile})
        row = next(row for row in available_harnesses(config) if row["name"] == "claude")
        self.assertEqual(row["version"], "version not reported")
        with redirect_stdout(io.StringIO()):
            selected = choose_harness(config, "claude", ask=lambda _: self.fail("The configured executable is available"))
        self.assertEqual(selected.harnesses["claude"], profile)


if __name__ == "__main__":
    unittest.main()
