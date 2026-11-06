"""Per-model defaults, explicit reloads and atomic user edits without live inference."""

from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig, save_settings, saved_settings
from local_harness.model_catalog import HarnessModelCatalog
from local_harness.model_operations import ModelOperations
from local_harness.model_picker import choose_model
from local_harness.model_profiles import settings_for_model, apply_request_settings
from local_harness.model_selection import read_active_selection
from local_harness.models import ModelManager
from local_harness.profile_store import read_profile, save_profile
from test_model_picker import View
from test_models import Backend, FakeAdapter, healthy_host, instance, model


class ProfileAdapter(FakeAdapter):
    def begin(self, action, **args):
        self.loaded_context = args.get('config', {}).get('contextLength', 32768)
        request_id, result = super().begin(action, **args)
        self.requests[request_id]['config'] = args.get('config', {})
        self.requests[request_id]['identifier'] = args['identifier']
        return request_id, result

    def finish(self, identifier, result, timeout):
        outcome = super().finish(identifier, result, timeout)
        if outcome.get('outcome') == 'loaded':
            request = self.requests[identifier]
            for row in self.backend.models:
                for loaded in row['loaded_instances']:
                    if loaded['id'] == request['identifier']:
                        loaded['sdk_config'] = deepcopy(request['config'])
        return outcome


class ModelProfileTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'config.json'
        config = RuntimeConfig(state_dir=str(Path(self.directory.name) / 'state'),
            model='loaded-a', default_model_key='a', model_cancel_grace=1,
            model_profiles={
                'a': {'context_tokens': 65536, 'max_output_tokens': 2048, 'temperature': .2,
                      'model_load_options': {'gpu': {'ratio': .08}, 'maxParallelPredictions': 8}},
                'b': {'context_tokens': 32768, 'max_output_tokens': 1024, 'temperature': .3,
                      'model_load_options': {'maxParallelPredictions': 1}},
            })
        save_settings(config, self.path)
        self.config = RuntimeConfig.from_env(self.path)
        self.backend = Backend([model('a'), model('b')])
        self.adapter = ProfileAdapter(self.backend)
        self.manager = ModelManager(self.config, self.backend, self.adapter, healthy_host)

    def wait(self, operations):
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            job = operations.snapshot()
            if job['phase'] in {'succeeded', 'failed', 'unknown', 'needs_confirmation', 'cancelled'}:
                operations._thread.join(2)
                return job
            time.sleep(.01)
        self.fail('Model operation did not settle')

    def test_profile_load_snapshot_and_recovery_use_original_settings(self):
        original = self.path.read_bytes()
        operations = ModelOperations(self.manager)
        self.addCleanup(operations.close)
        operations.start('a')
        job = self.wait(operations)
        self.assertEqual(job['phase'], 'succeeded', job)
        load = next(args for action, args in self.adapter.calls if action == 'load')['config']
        self.assertEqual((load['contextLength'], load['maxParallelPredictions'], load['gpu']['ratio']), (65536, 8, .08))
        active = read_active_selection(self.config)
        self.assertEqual(active['settings']['max_output_tokens'], 2048)
        self.assertEqual(self.path.read_bytes(), original)
        journal = Path(self.config.state_dir) / 'model-operation.json'
        job['phase'] = 'unknown'; journal.write_text(json.dumps(job))
        changed = replace(self.config, model_profiles={'a': {'model_load_options': {'maxParallelPredictions': 1}}})
        recovery = ModelOperations(ModelManager(changed, self.backend, self.adapter, healthy_host))
        self.addCleanup(recovery.close)
        self.assertEqual(recovery.reconcile(job['id'])['phase'], 'succeeded')
        self.assertEqual(read_active_selection(changed)['settings']['model_load_options']['maxParallelPredictions'], 8)

    def test_loaded_model_with_old_settings_offers_explicit_reload(self):
        self.backend.models[0]['loaded_instances'] = [instance('loaded-a')]
        with patch('local_harness.model_picker.ModelManager', return_value=self.manager):
            view = View(['loaded-a', False])
            self.assertIsNone(choose_model(self.config, 'loaded-a', view))
            self.assertIn('Reload ', view.choices[1][0])
            self.assertIn('64K context', view.choices[1][0])
            self.assertIn('8 slots', view.choices[1][0])
            self.assertFalse(any(action == 'load' for action, _ in self.adapter.calls))
            chosen = choose_model(self.config, 'loaded-a', View(['loaded-a', True]))
        self.assertEqual(chosen[2]['context_tokens'], 65536)
        self.assertNotEqual(chosen[0], 'loaded-a')

    def test_catalog_profiles_and_reply_limits_follow_requested_model(self):
        self.backend.models[0]['loaded_instances'] = [instance('loaded-a', 65536)]
        self.backend.models[1]['loaded_instances'] = [instance('loaded-b')]
        catalog = HarnessModelCatalog(self.config, self.manager.inventory('loaded-a'))
        rows = {row['id']: row for row in catalog.entries}
        self.assertEqual((rows['loaded-a']['contextWindow'], rows['loaded-b']['contextWindow']), (65536, 32768))
        request = apply_request_settings({'model': 'loaded-b', 'max_tokens': 8192}, catalog.bindings['loaded-b']['settings'])
        self.assertEqual((request['max_tokens'], request['temperature']), (1024, .3))
        self.assertEqual(apply_request_settings({'max_tokens': 10}, catalog.bindings['loaded-a']['settings'])['max_tokens'], 10)
        self.assertEqual(settings_for_model(self.config, 'unknown')['context_tokens'], 32768)

    def test_aliases_share_only_their_canonical_profile_and_env_wins(self):
        config = replace(self.config, model_aliases={'native-a': 'a'}, model_load_options={'gpu': {'disabledGpus': []}})
        resolved = settings_for_model(config, 'native-a')
        self.assertEqual(resolved['model_load_options']['gpu'], {'ratio': .08, 'disabledGpus': []})
        with patch.dict(os.environ, {'LOCAL_LLM_CONTEXT_TOKENS': '16384', 'LOCAL_LLM_MAX_OUTPUT_TOKENS': '512'}):
            runtime = RuntimeConfig.from_env(self.path)
            self.assertEqual(settings_for_model(runtime, 'a')['context_tokens'], 16384)
            self.assertEqual(settings_for_model(runtime, 'a')['max_output_tokens'], 512)
            self.assertEqual(read_profile(runtime, 'a')['settings']['context_tokens'], 65536)
        self.assertEqual(settings_for_model(config, 'b')['model_load_options']['maxParallelPredictions'], 1)

    def test_user_edits_survive_reload_preserve_other_models_and_reject_stale_writes(self):
        original = self.path.read_bytes()
        a, b = read_profile(self.config, 'a'), read_profile(self.config, 'b')
        a['settings']['context_tokens'] = 131072
        save_profile(self.config, 'a', a['settings'], a['revision'])
        b['settings']['temperature'] = .4
        save_profile(self.config, 'b', b['settings'], b['revision'])
        saved = saved_settings(self.path)
        self.assertEqual(saved.model_profiles['a']['context_tokens'], 131072)
        self.assertEqual(saved.model_profiles['b']['temperature'], .4)
        self.assertEqual(saved.context_tokens, self.config.context_tokens)
        self.assertEqual(saved.default_model_key, 'a')
        backups = list(self.path.parent.glob('config.json.before-setup-*'))
        self.assertIn(original, [path.read_bytes() for path in backups])
        with self.assertRaisesRegex(ValueError, 'another window'):
            save_profile(self.config, 'a', a['settings'], a['revision'])

    def test_invalid_and_failed_saves_preserve_user_settings(self):
        original = self.path.read_bytes()
        record = read_profile(self.config, 'a')
        for changes in ({'endpoint': 'http://remote/'}, {'max_output_tokens': 999999},
                        {'model_load_options': {'gpu': {'ratio': 2}}},
                        {'model_load_options': {'maxParallelPredictions': None}}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                save_profile(self.config, 'a', {**record['settings'], **changes}, record['revision'])
            self.assertEqual(self.path.read_bytes(), original)
        record['settings']['temperature'] = .4
        with patch('local_harness.state.atomic_write', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                save_profile(self.config, 'a', record['settings'], record['revision'])
        self.assertEqual(self.path.read_bytes(), original)

    def test_terminal_settings_save_without_loading_and_cancel_preserves_file(self):
        from local_harness.profile_editor import edit_model_profile
        from local_harness.terminal_chat import PlainTerminal
        self.backend.models[0]['loaded_instances'] = [instance('loaded-a')]
        view = PlainTerminal(ask=lambda _: '98304')
        with patch('local_harness.profile_editor.ModelManager', return_value=self.manager):
            with patch.object(view, 'choose', side_effect=[0, 'custom', 'save']), patch.object(view, 'say'):
                self.assertTrue(edit_model_profile(self.config, 'loaded-a', view))
            original = self.path.read_bytes()
            view.ask = lambda _: '131072'
            with patch.object(view, 'choose', side_effect=[0, 'custom', 'cancel']), patch.object(view, 'say'):
                self.assertFalse(edit_model_profile(self.config, 'loaded-a', view))
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(saved_settings(self.path).model_profiles['a']['context_tokens'], 98304)
        self.assertFalse(any(action == 'load' for action, _ in self.adapter.calls))

    def test_plain_settings_retry_invalid_numbers_and_keep_blank_values(self):
        from local_harness.profile_editor import edit_model_profile
        from local_harness.terminal_chat import PlainTerminal
        replies = iter(['64k', '262145', '98304', 'NaN', '2.1', '.4', ''])
        view = PlainTerminal(ask=lambda _: next(replies))
        with patch('local_harness.profile_editor.ModelManager', return_value=self.manager), \
                patch.object(view, 'choose', side_effect=[0, 'custom', 2, 'custom', 1, 'custom', 'save']) as choose, \
                patch.object(view, 'say') as say:
            self.assertTrue(edit_model_profile(self.config, 'a', view))
        saved = saved_settings(self.path).model_profiles['a']
        self.assertEqual(saved['context_tokens'], 98304)
        self.assertEqual(saved['temperature'], .4)
        self.assertEqual(saved['max_output_tokens'], 2048)
        self.assertEqual([call.args[2] for call in choose.call_args_list[::2]], [0, 0, 2, 1])
        errors = [call.args[0] for call in say.call_args_list if call.args[0].startswith('Enter ')]
        self.assertEqual(len(errors), 4)

    def test_preset_choices_save_without_entering_custom_input(self):
        from local_harness.profile_editor import edit_model_profile
        from local_harness.terminal_chat import PlainTerminal
        view = PlainTerminal(ask=lambda _: self.fail('A preset should not request typed input'))
        with patch('local_harness.profile_editor.ModelManager', return_value=self.manager), \
                patch.object(view, 'choose', side_effect=[0, 131072, 2, .7, 'save']), patch.object(view, 'say'):
            self.assertTrue(edit_model_profile(self.config, 'a', view))
        saved = saved_settings(self.path).model_profiles['a']
        self.assertEqual(saved['context_tokens'], 131072)
        self.assertEqual(saved['temperature'], .7)

    def test_bad_profiles_fail_before_model_operations(self):
        for profiles in ([], {'a': {'endpoint': 'http://remote/'}}, {'a': {'context_tokens': True}},
                         {'a': {'temperature': float('nan')}}, {'a': {'context_tokens': 1024, 'max_output_tokens': 2048}}):
            with self.subTest(profiles=profiles), self.assertRaises(ValueError):
                replace(self.config, model_profiles=profiles)
        self.assertEqual(RuntimeConfig().model_profiles, {})


if __name__ == '__main__':
    unittest.main()
