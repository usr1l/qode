from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import io
import tempfile
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.coordination import model_access
from local_harness.inference_state import InferenceReservation
from local_harness.model_commands import run_model_command
from local_harness.model_selection import read_active_selection
from local_harness.models import ModelManager
from local_harness.state import prepare_state_directory
from test_models import Backend, FakeAdapter, healthy_host, instance, model


class ModelCommandTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.config = RuntimeConfig(state_dir=temporary.name, model="legacy", model_load_timeout=2, model_cancel_grace=1)
        prepare_state_directory(self.config.state_dir)
        self.backend = Backend([model("first"), model("second")])
        self.adapter = FakeAdapter(self.backend)
        self.manager = ModelManager(self.config, self.backend, self.adapter, healthy_host)

    def run_command(self, action, target=None, **options):
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch("local_harness.model_commands.ModelManager", return_value=self.manager), redirect_stdout(stdout), redirect_stderr(stderr):
            code = run_model_command(self.config, action, target, **options)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_inventory_is_read_only_and_displays_all_models(self):
        code, output, error = self.run_command("models")
        self.assertEqual(code, 0, error)
        self.assertIn("first", output)
        self.assertIn("second", output)
        self.assertEqual(self.adapter.calls, [])

    def test_load_explicit_model_then_scoped_unload(self):
        code, output, error = self.run_command("load", "first")
        self.assertEqual(code, 0, error + output)
        self.assertEqual(read_active_selection(self.config)["model_key"], "first")
        self.backend.models[1]["loaded_instances"] = [instance("external")]
        code, output, error = self.run_command("unload")
        self.assertEqual(code, 0, error + output)
        self.assertEqual(self.backend.models[0]["loaded_instances"], [])
        self.assertEqual(self.backend.models[1]["loaded_instances"][0]["id"], "external")

    def test_missing_legacy_default_does_not_guess_or_load(self):
        code, output, error = self.run_command("load")
        self.assertEqual(code, 1)
        self.assertIn("No default downloaded model", error)
        self.assertEqual(self.adapter.calls, [])

    def test_saved_default_key_is_used_without_changing_legacy_alias(self):
        self.config = replace(self.config, default_model_key="first")
        self.manager.config = self.config
        code, output, error = self.run_command("load")
        self.assertEqual(code, 0, error + output)
        self.assertEqual(read_active_selection(self.config)["model_key"], "first")
        self.assertEqual(self.config.model, "legacy")
        self.assertEqual(self.config.default_model_key, "first")

    def test_memory_warnings_stop_until_explicitly_accepted(self):
        self.manager.probe = lambda: {"error": "fixture unavailable"}
        code, output, error = self.run_command("load", "first")
        self.assertEqual(code, 2, error)
        self.assertIn("--accept-warnings", output)
        self.assertFalse(any(action in ("load", "unload") for action, _ in self.adapter.calls))
        code, output, error = self.run_command("load", "first", accept_warnings=True)
        self.assertEqual(code, 0, error + output)

    def test_ctrl_c_cancels_only_the_owned_operation(self):
        self.adapter.release.clear()
        def interrupt(operations):
            self.assertTrue(self.adapter.entered.wait(1))
            raise KeyboardInterrupt
        with patch("local_harness.model_commands._wait_for_operation", side_effect=interrupt):
            code, output, error = self.run_command("load", "first")
        self.assertEqual(code, 130, error)
        self.assertIn("Cancellation requested", output)
        self.assertTrue(any(action == "cancel" for action, _ in self.adapter.calls))
        self.assertEqual(self.backend.models[0]["loaded_instances"], [])

    def test_unverified_inference_blocks_load_until_explicit_recovery(self):
        with model_access(self.config.state_dir):
            reservation = InferenceReservation(self.config.state_dir, self.config.endpoint, self.config.model).begin()
            reservation.unknown("fixture disconnected")
        code, _, _ = self.run_command("load", "first")
        self.assertEqual(code, 1)
        self.assertEqual(self.adapter.calls, [])
        code, output, error = self.run_command("recover")
        self.assertEqual(code, 2, error)
        self.assertTrue(reservation.path.exists())
        code, output, error = self.run_command("recover", confirm_stopped=True)
        self.assertEqual(code, 0, error + output)
        self.assertFalse(reservation.path.exists())

    def test_recovery_never_clears_a_live_request(self):
        with model_access(self.config.state_dir):
            reservation = InferenceReservation(self.config.state_dir, self.config.endpoint, self.config.model).begin()
            try:
                code, _, _ = self.run_command("recover", confirm_stopped=True)
                self.assertEqual(code, 1)
                self.assertTrue(reservation.path.exists())
            finally:
                reservation.complete()


if __name__ == "__main__":
    unittest.main()
