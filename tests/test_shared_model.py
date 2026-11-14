"""Shared loaded-model identity and passive terminal observation."""

import os
import tempfile
import threading
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.model_monitor import ModelMonitor
from local_harness.models import ModelManager
from local_harness.shared_model import shared_model_state, provider_models
from local_harness.state import prepare_state_directory
from local_harness.inference_state import InferenceReservation
from test_models import Backend, FakeAdapter, model, instance


class SharedModelTests(unittest.TestCase):
    def test_monitor_reconciles_idle_request_before_publishing_loaded_state(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=directory, model='current')
            prepare_state_directory(directory)
            reservation = InferenceReservation(directory, config.endpoint, 'current').begin()
            reservation.unknown('Fixture request finished')
            adapter = FakeAdapter(Backend([model('one', loaded_instances=[instance('current')])]))
            adapter.processing = [{'identifier':'current', 'status':'idle', 'queued':0}]
            manager = ModelManager(config, adapter.backend, adapter)
            states, ready = [], threading.Event()
            def publish(state): states.append(state); ready.set()
            with patch('local_harness.model_monitor.ModelManager', return_value=manager):
                monitor = ModelMonitor(config, publish)
                monitor.start()
                try: self.assertTrue(ready.wait(3))
                finally: monitor.close()
            self.assertFalse(reservation.path.exists())
            self.assertEqual(states[0]['status'], 'loaded')
            self.assertEqual(states[0]['model']['id'], 'current')
            self.assertFalse(any(action in {'load', 'unload'} for action, _ in adapter.calls))

    def test_actual_loaded_model_overrides_cached_choice_and_limits_context(self):
        config = RuntimeConfig(model='stale', context_tokens=65536,
                               model_profiles={'second': {'temperature': .7, 'max_output_tokens': 1024}})
        backend = Backend([model('first'), model('second', loaded_instances=[instance('current', 32768)]),
                           model('embedding', type='embedding', loaded_instances=[instance('embed')])])
        manager = ModelManager(config, backend, FakeAdapter(backend))
        state = shared_model_state(config, manager.inventory(config.model))
        self.assertEqual(state['status'], 'loaded')
        self.assertEqual(state['model']['id'], 'current')
        self.assertEqual(state['model']['contextWindow'], 32768)
        self.assertEqual(state['model']['maxTokens'], 16384)
        self.assertEqual(state['model']['settings']['max_output_tokens'], 1024)
        self.assertEqual(state['model']['settings']['temperature'], .7)
        self.assertEqual(len(state['models']), 2)
        self.assertNotIn('settings', provider_models(state)[0])
        for instances, status in [([], 'unloaded'), ([instance('a'), instance('b')], 'conflict')]:
            backend.models[1]['loaded_instances'] = instances
            state = shared_model_state(config, manager.inventory(config.model))
            self.assertEqual(state['status'], status)
            self.assertIsNone(state['model'])
            self.assertEqual(provider_models(state), [])

    def test_physical_capacity_is_independent_of_defaults_and_unknown_is_not_guessed(self):
        config = RuntimeConfig(context_tokens=32768)
        backend = Backend([model('one', loaded_instances=[instance('current', 131072)])])
        manager = ModelManager(config, backend, FakeAdapter(backend))
        state = shared_model_state(config, manager.inventory(config.model))
        self.assertEqual(state['model']['contextWindow'], 131072)
        self.assertEqual(state['model']['settings']['context_tokens'], 32768)
        backend.models[0]['loaded_instances'][0]['config']['context_length'] = None
        state = shared_model_state(config, manager.inventory(config.model))
        self.assertEqual(state['status'], 'unavailable')
        self.assertIsNone(state['model'])

    def test_reasoning_uses_loaded_variant_and_reserves_wire_default(self):
        config = RuntimeConfig(model='preferred', model_aliases={'preferred': 'base'})
        loaded = instance('current')
        loaded['config']['reasoning_budget_message'] = ''
        backend = Backend([model('base', loaded_instances=[loaded]), model('preferred', capabilities={
            'reasoning': {'allowed_options': ['off', 'low', 'medium', 'high'], 'default': 'medium'}})])
        manager = ModelManager(config, backend, FakeAdapter(backend))
        inventory = manager.inventory(config.model)
        state = shared_model_state(config, inventory)
        capabilities = state['model']['reasoning']
        self.assertEqual([option['value'] for option in capabilities['options']], ['off', 'on'])
        self.assertEqual(capabilities['default'], 'on')
        self.assertTrue(capabilities['budget'])
        self.assertEqual(provider_models(state)[0]['reasoningEfforts'],
                         {'off': None, 'minimal': 'none', 'medium': 'medium'})
        backend.models[0]['architecture'] = 'unverified'
        self.assertFalse(shared_model_state(config, manager.inventory(config.model))['model']['reasoning']['budget'])
        backend.models[0]['architecture'] = 'qwen35'
        del loaded['config']['reasoning_budget_message']
        self.assertFalse(shared_model_state(config, manager.inventory(config.model))['model']['reasoning']['budget'])
        backend.models[0]['loaded_instances'] = []
        row = manager.inventory('other')['models'][0]
        self.assertEqual([option['value'] for option in row['reasoning']['options']], ['off', 'on'])

    def test_loaded_parallel_limit_does_not_claim_active_or_full_context_capacity(self):
        config = RuntimeConfig(context_tokens=131072)
        loaded = instance('current', 262144)
        loaded['config']['parallel'] = 4
        backend = Backend([model('one', loaded_instances=[loaded])])
        manager = ModelManager(config, backend, FakeAdapter(backend))
        state = shared_model_state(config, manager.inventory(config.model))
        capacity = state['model']['capacity']
        self.assertEqual(capacity['configured_context_tokens'], 262144)
        self.assertEqual(capacity['configured_parallel_predictions'], 4)
        self.assertIsNone(capacity['active_predictions'])
        self.assertIsNone(capacity['queued_requests'])
        self.assertIsNone(capacity['verified_context_per_active_chat_tokens'])
        self.assertEqual(capacity['cache_sharing'], 'not-reported')
        self.assertNotIn('capacity', provider_models(state)[0])
        for invalid in (True, 0, -1, 129, '4', None):
            loaded['config']['parallel'] = invalid
            with self.subTest(invalid=invalid):
                current = shared_model_state(config, manager.inventory(config.model))
                self.assertIsNone(current['model']['capacity']['configured_parallel_predictions'])

    def test_monitor_initializes_owned_state_before_publishing_and_releases_adapter(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=directory, model='stale')
            backend = Backend([model('one', loaded_instances=[instance('current')])])
            manager = ModelManager(config, backend, FakeAdapter(backend))
            ready, states = threading.Event(), []
            def publish(state):
                states.append(state)
                ready.set()
            with patch('local_harness.model_monitor.ModelManager', return_value=manager), patch.object(
                    manager.adapter, 'close') as close:
                monitor = ModelMonitor(config, publish)
                monitor.start()
                try:
                    self.assertTrue(ready.wait(3))
                    prepare_state_directory(directory)  # Startup can safely reuse the owned directory.
                    self.assertEqual(states[0]['model']['id'], 'current')
                finally:
                    monitor.close()
                self.assertFalse(monitor.thread.is_alive())
                close.assert_called_once()
                self.assertTrue(all(action == 'snapshot' for action, _ in manager.adapter.calls))

    def test_initial_resume_command_chooses_chat_without_inference(self):
        from local_harness.terminal_chat import run_terminal
        from contextlib import redirect_stdout
        import io
        with tempfile.TemporaryDirectory() as directory, patch(
                'local_harness.conversation_history.choose_chat', return_value=None) as choose, patch(
                'local_harness.terminal_chat.launch') as launch, redirect_stdout(io.StringIO()):
            config = RuntimeConfig(state_dir=directory)
            self.assertEqual(run_terminal(config, ask=lambda _: '/exit', initial_command='/chats'), 0)
            choose.assert_called_once()
            launch.assert_not_called()


class NativeStatusRefreshTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1',
                         'set QODE_TEST_DEEPSEEK=1 for pinned runtime checks')
    def test_request_and_ui_refresh_without_duplicate_server_polling(self):
        import subprocess
        from pathlib import Path
        from local_harness.executables import default_deepseek_executable
        from local_harness.deepseek_runtime import patch_runtime
        runtime = patch_runtime(default_deepseek_executable(), apply=False)
        root = Path(__file__).resolve().parents[1]
        subprocess.run(['node', str(root / 'tests/test_shared_model_runtime.mjs')], check=True,
                       env={**os.environ, 'QODE_DSH_PACKAGE': str(runtime / '@deepseek-ai/dsh/package.json')},
                       capture_output=True, timeout=15)
