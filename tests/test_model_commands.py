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

    def test_inventory_groups_variants_and_separates_capacity_from_loaded_settings(self):
        loaded = instance('qode-load-fixture', 65536)
        loaded['config'].update(parallel=4, flash_attention=True, offload_kv_cache_to_gpu=False,
                                eval_batch_size=2048, speculative_draft_model='')
        self.config = replace(self.config, model='qode-load-fixture')
        self.backend.models = [
            model('qwen3.5-9b@bf16', 'BF16', display_name='Qwen3.5 9B', size_bytes=18 * 1024**3),
            model('qwen3.8-27b@q4_k_m', display_name='Qwen3.8 27B UD'),
            model('qwen3.5-9b@q6_k', 'Q6_K', display_name='Qwen3.5 9B', size_bytes=8 * 1024**3,
                  loaded_instances=[loaded]),
        ]
        code, output, error = self.run_command('models')
        self.assertEqual(code, 0, error)
        self.assertEqual(output.count('Qwen 3.5 9B | Model limit:'), 1)
        self.assertIn('Q6_K | 8.00 GiB file | Loaded (selected)', output)
        self.assertIn('Q4_K_M, UD', output)
        self.assertLess(output.index('Q6_K |'), output.index('BF16 |'))
        self.assertIn('Model limit: 131,072 tokens', output)
        self.assertIn('Context: 65,536 tokens | Parallel slots: 4', output)
        self.assertIn('GPU KV cache: Off', output)
        self.assertNotIn('qode-load-fixture', output)
        self.assertNotIn('eval_batch_size', output)
        self.assertEqual(len(self.backend.calls), 1)
        self.assertEqual(self.adapter.calls, [])
        code, output, error = self.run_command('models', details=True)
        self.assertEqual(code, 0, error)
        self.assertIn('Key: qwen3.5-9b@q6_k', output)
        self.assertIn('Instance: qode-load-fixture', output)
        self.assertIn('eval_batch_size: 2048', output)
        self.assertIn('speculative_draft_model: ""', output)

    def test_unknown_metadata_is_not_displayed_as_zero_and_detail_events_remain_separate(self):
        self.backend.models = [model('custom', '', size_bytes=None, max_context_length=0,
                                    loaded_instances=[{'id': 'custom-instance', 'config': {}}])]
        events = []
        code, output, error = self.run_command('models', inventory_output=lambda text, **kwargs: events.append((text, kwargs['detail'])))
        self.assertEqual(code, 0, error)
        self.assertEqual(output, '')
        visible = '\n'.join(text for text, detail in events if not detail)
        hidden = '\n'.join(text for text, detail in events if detail)
        self.assertIn('File size not reported', visible)
        self.assertIn('Context: not reported | Parallel slots: not reported', visible)
        self.assertNotIn('custom-instance', visible)
        self.assertIn('Instance: custom-instance', hidden)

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

    def test_failed_load_does_not_display_stale_loading_percentage(self):
        self.adapter.server_failure = True
        begin = self.adapter.begin
        def completed_progress(*args, progress=None, **kwargs):
            return begin(*args, progress=lambda _: progress(1), **kwargs)
        self.adapter.begin = completed_progress
        code, output, _ = self.run_command('load', 'first')
        self.assertEqual(code, 1)
        self.assertIn('failed', output)
        self.assertNotIn('failed (100%)', output)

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

    def test_unavailable_idle_verification_blocks_load_until_explicit_recovery(self):
        with model_access(self.config.state_dir):
            reservation = InferenceReservation(self.config.state_dir, self.config.endpoint, self.config.model).begin()
            reservation.unknown("fixture disconnected")
        code, _, _ = self.run_command("load", "first")
        self.assertEqual(code, 1)
        self.assertTrue(self.adapter.calls)
        self.assertTrue(all(action == 'processing' for action, _ in self.adapter.calls))
        code, output, error = self.run_command("recover")
        self.assertEqual(code, 2, error)
        self.assertTrue(reservation.path.exists())
        code, output, error = self.run_command("recover", confirm_stopped=True)
        self.assertEqual(code, 0, error + output)
        self.assertFalse(reservation.path.exists())

    def test_recovery_reports_unverified_load_until_explicit_replacement(self):
        self.adapter.loaded_context = 8192
        code, output, error = self.run_command('load', 'first')
        self.assertEqual(code, 1, error)
        self.assertIn('qode model recover', output)
        code, output, error = self.run_command('recover', confirm_stopped=True)
        self.assertEqual(code, 2, error)
        self.assertIn('qode load', output)
        self.assertIsNone(read_active_selection(self.config))
        self.adapter.loaded_context = self.config.context_tokens
        self.assertEqual(self.run_command('load', 'second', accept_warnings=True)[0], 0)
        self.assertEqual(self.run_command('recover')[0], 0)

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
