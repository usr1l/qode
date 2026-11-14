"""Isolated per-thread preferences, atomic saves and environment separation."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig, save_settings
from local_harness.model_profiles import reasoning_overrides
from local_harness.state import prepare_state_directory
from local_harness.thread_settings import (ensure_thread, save_thread, thread_defaults,
                                           validate_thread_settings, view_thread)


class ThreadSettingsTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.config = RuntimeConfig(state_dir=str(self.root / 'state'), default_model_key='a',
            model_profiles={'a': {'context_tokens': 65536, 'max_output_tokens': 2048, 'temperature': .2},
                            'b': {'context_tokens': 32768, 'max_output_tokens': 1024, 'temperature': .4}})

    def path(self, session_id='session-a'):
        return Path(self.config.state_dir) / 'thread-settings' / (session_id + '.json')

    def test_pending_view_is_read_only_and_does_not_share_mutable_values(self):
        defaults = thread_defaults(self.config, 'a')
        view = view_thread(self.config, defaults=defaults)
        self.assertFalse(Path(self.config.state_dir).exists())
        self.assertFalse(view['initialized'])
        self.assertIsNone(view['revision'])
        self.assertEqual([field['path'] for field in view['fields']],
                         [['context_tokens'], ['max_output_tokens'], ['temperature'], ['tool_loading'], ['tool_catalog']])
        view['settings']['temperature'] = 1
        view['fields'][0]['presets'].clear()
        self.assertEqual(defaults['temperature'], .2)
        self.assertTrue(view_thread(self.config)['fields'][0]['presets'])
        self.assertFalse(view_thread(self.config, 'session-a')['initialized'])
        self.assertFalse(Path(self.config.state_dir).exists())

    def test_state_owner_marker_created_during_enumeration_is_accepted(self):
        state = Path(self.config.state_dir)
        state.mkdir()
        iterate = Path.iterdir
        def concurrent_owner(path):
            if path == state:
                (path / '.local-harness-state').touch(mode=0o600)
            return iterate(path)
        with patch.object(Path, 'iterdir', concurrent_owner):
            self.assertEqual(prepare_state_directory(state), state)
        unrelated = self.root / 'unrelated'
        unrelated.mkdir()
        (unrelated / 'existing').write_text('preserve')
        with self.assertRaisesRegex(ValueError, 'must be empty'):
            prepare_state_directory(unrelated)
        self.assertFalse((unrelated / '.local-harness-state').exists())

    def test_tool_loading_is_optional_validated_and_independent_per_chat(self):
        from local_harness.thread_editor import edit_thread
        from local_harness.terminal_chat import PlainTerminal
        first = ensure_thread(self.config, 'session-a')
        second = ensure_thread(self.config, 'session-b')
        view = PlainTerminal(ask=lambda _: self.fail('Enum must not require typed input'))
        with patch.object(view, 'choose', side_effect=['advanced', 3, 'eager', 'save']) as choose, patch.object(view, 'say'):
            edited = edit_thread(self.config, 'session-a', first['settings'], view)
        self.assertNotIn((3, 'Advanced tool loading: On demand'), choose.call_args_list[0].args[1])
        self.assertIn((3, 'Advanced tool loading: On demand'), choose.call_args_list[1].args[1])
        self.assertEqual(edited['tool_loading'], 'eager')
        self.assertEqual(view_thread(self.config, 'session-b'), second)
        for mode in ('invalid', None, True, ['lazy']):
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                validate_thread_settings({**first['settings'], 'tool_loading': mode})

    def test_threads_keep_independent_settings_across_model_and_default_changes(self):
        a = ensure_thread(self.config, 'session-a', thread_defaults(self.config, 'a'))
        b = ensure_thread(self.config, 'session-b', thread_defaults(self.config, 'b'))
        edited = {**a['settings'], 'context_tokens': 131072, 'temperature': .7}
        saved = save_thread(self.config, 'session-a', edited, a['revision'])
        changed = replace(self.config, default_model_key='b', model_profiles={})
        self.assertEqual(ensure_thread(changed, 'session-a', thread_defaults(changed, 'b')), saved)
        self.assertEqual(view_thread(changed, 'session-b'), b)
        self.assertEqual(self.path().stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.path().parent.stat().st_mode & 0o777, 0o700)
        with self.assertRaisesRegex(ValueError, 'another window'):
            save_thread(self.config, 'session-a', a['settings'], a['revision'])

    def test_temporary_environment_values_never_become_saved_defaults(self):
        config_path = self.root / 'config.json'
        config = replace(self.config, model_profiles={}, context_tokens=65536, max_output_tokens=2048)
        save_settings(config, config_path)
        original = config_path.read_bytes()
        with patch.dict(os.environ, {'LOCAL_LLM_CONTEXT_TOKENS': '8192', 'LOCAL_LLM_MAX_OUTPUT_TOKENS': '512',
                                     'LOCAL_LLM_TEMPERATURE': '.9', 'LOCAL_LLM_REASONING_EFFORT': 'none'}):
            runtime = RuntimeConfig.from_env(config_path)
            self.assertEqual(runtime.context_tokens, 8192)
            self.assertEqual(runtime.reasoning_effort, 'medium')
            self.assertEqual(reasoning_overrides(), {'reasoning_effort': 'off'})
            values = ensure_thread(runtime, 'session-env')['settings']
        self.assertEqual(values, {'context_tokens': 65536, 'max_output_tokens': 2048, 'temperature': .1,
                                  'tool_catalog': 'auto'})
        self.assertEqual(config_path.read_bytes(), original)
        with patch.dict(os.environ, {'LOCAL_LLM_REASONING_EFFORT': 'always'}):
            with self.assertRaisesRegex(ValueError, 'LOCAL_LLM_REASONING_EFFORT'):
                RuntimeConfig.from_env(config_path)

    def test_reasoning_choices_follow_capabilities_and_preserve_saved_values(self):
        caps = {'options': [{'value': 'on', 'label': 'On'}, {'value': 'off', 'label': 'Off'}],
                'default': 'on', 'budget': True}
        first = ensure_thread(self.config, 'session-a', reasoning=caps)
        effort, budget = first['fields'][-2:]
        self.assertNotIn('reasoning_effort', first['settings'])
        self.assertEqual(effort['choices'], ['auto', 'on', 'off'])
        self.assertEqual(effort['choice_labels']['auto'], 'Model default (On)')
        self.assertEqual([preset['value'] for preset in budget['presets']], [64, 128, 256])
        with self.assertRaisesRegex(ValueError, 'supported by this model'):
            save_thread(self.config, 'session-a', {**first['settings'], 'reasoning_effort': 'high'},
                        first['revision'], reasoning=caps)
        values = {**first['settings'], 'reasoning_effort': 'on', 'reasoning_budget_tokens': 256}
        for changes in ({'reasoning_effort': 'off'}, {'reasoning_budget_tokens': True},
                        {'reasoning_budget_tokens': 0}, {'max_output_tokens': 256}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_thread_settings({**values, **changes})
        with self.assertRaisesRegex(ValueError, 'does not support a reasoning token budget'):
            save_thread(self.config, 'session-a', values, first['revision'], reasoning={**caps, 'budget': False})
        saved = save_thread(self.config, 'session-a', values, first['revision'], reasoning=caps)
        switched = view_thread(self.config, 'session-a', reasoning={})
        self.assertEqual(switched['settings'], saved['settings'])
        self.assertEqual(switched['fields'][-2]['disabled_choices'], ['on'])
        self.assertTrue(switched['fields'][-1]['unavailable'])
        changed = save_thread(self.config, 'session-a', {**values, 'temperature': .7},
                              saved['revision'], reasoning={})
        self.assertEqual(changed['settings']['reasoning_budget_tokens'], 256)
        graded = {**caps, 'options': [{'value': 'medium', 'label': 'Medium'}], 'default': 'medium'}
        medium = save_thread(self.config, 'session-a', {**values, 'reasoning_effort': 'medium'},
                             changed['revision'], reasoning=graded)
        self.assertEqual(medium['settings']['reasoning_budget_tokens'], 256)
        self.assertFalse(medium['fields'][-1]['unavailable'])

    def test_terminal_effort_picker_clears_budget_when_disabling_thinking(self):
        from local_harness.terminal_chat import PlainTerminal
        from local_harness.thread_editor import edit_thread

        caps = {'options': [{'value': 'on', 'label': 'On'}, {'value': 'off', 'label': 'Off'}],
                'default': 'on', 'budget': True}
        defaults = {**thread_defaults(self.config), 'reasoning_effort': 'on', 'reasoning_budget_tokens': 256}
        ensure_thread(self.config, 'session-a', defaults)
        view = PlainTerminal(ask=lambda _: self.fail('Effort picker must use displayed options'))
        with patch.object(view, 'choose', return_value='off') as choose, patch.object(view, 'say'):
            edited = edit_thread(self.config, 'session-a', None, view, reasoning=caps, effort_only=True)
        self.assertIn(('off', 'Off'), choose.call_args.args[1])
        self.assertEqual(edited['reasoning_effort'], 'off')
        self.assertNotIn('reasoning_budget_tokens', edited)
        self.assertEqual(view_thread(self.config, 'session-a')['settings'], edited)

    def test_validation_rejects_hardware_model_unknown_and_invalid_values(self):
        defaults = thread_defaults(self.config)
        cases = [{'model': 'b'}, {'model_load_options': {'gpu': {'ratio': .5}}},
                 {'context_tokens': 1023}, {'context_tokens': 262145}, {'context_tokens': True},
                 {'context_tokens': 65536.0}, {'max_output_tokens': 0}, {'max_output_tokens': 16385},
                 {'temperature': True}, {'temperature': '0.1'}, {'temperature': float('nan')},
                 {'temperature': float('inf')}, {'temperature': -.1}, {'temperature': 2.1},
                 {'context_tokens': 2048, 'max_output_tokens': 2048}]
        for changes in cases:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                save_thread(self.config, 'session-a', {**defaults, **changes}, None)
        with self.assertRaises(ValueError):
            validate_thread_settings({'temperature': .1})
        self.assertFalse(Path(self.config.state_dir).exists())

    def test_invalid_session_identifiers_and_symlinks_never_write_outside_store(self):
        defaults = thread_defaults(self.config)
        for identifier in ('', '../escape', '/tmp/escape', 'session/a', 'a' * 251, None):
            with self.subTest(identifier=identifier), self.assertRaises(ValueError):
                ensure_thread(self.config, identifier, defaults)
        ensure_thread(self.config, 'session-a', defaults)
        external = self.root / 'external.json'
        external.write_text('external data')
        self.path('session-link').symlink_to(external)
        for action in (lambda: view_thread(self.config, 'session-link'),
                       lambda: save_thread(self.config, 'session-link', defaults, None)):
            with self.assertRaises(ValueError):
                action()
        self.assertEqual(external.read_text(), 'external data')
        os.mkfifo(self.path('session-pipe'))
        with self.assertRaisesRegex(ValueError, 'regular JSON file'):
            view_thread(self.config, 'session-pipe')
        other = replace(self.config, state_dir=str(self.root / 'other-state'))
        Path(other.state_dir).mkdir()
        (Path(other.state_dir) / 'thread-settings').symlink_to(self.path().parent)
        with self.assertRaises(ValueError):
            ensure_thread(other, 'session-outside', defaults)
        self.assertFalse(self.path('session-outside').exists())

    def test_damaged_existing_record_is_never_reset_or_replaced(self):
        defaults = thread_defaults(self.config)
        ensure_thread(self.config, 'session-a', defaults)
        valid = json.loads(self.path().read_text())
        damaged = ['{', json.dumps({**valid, 'settings': {**defaults, 'model': 'b'}}),
                   json.dumps({**valid, 'session_id': 'session-other'}), json.dumps({**valid, 'version': True}),
                   json.dumps({**valid, 'revision': 'invalid'}), json.dumps({**valid, 'extra': 1}),
                   '{"version":1,"version":1}', ' ' * 4097]
        for value in damaged:
            self.path().write_text(value)
            with self.subTest(value=value[:60]):
                with self.assertRaises(ValueError):
                    view_thread(self.config, 'session-a')
                with self.assertRaises(ValueError):
                    ensure_thread(self.config, 'session-a', defaults)
                with self.assertRaises(ValueError):
                    save_thread(self.config, 'session-a', defaults, valid['revision'])
                self.assertEqual(self.path().read_text(), value)

    def test_failed_atomic_save_preserves_previous_record_and_revision(self):
        previous = ensure_thread(self.config, 'session-a')
        original = self.path().read_bytes()
        with patch('local_harness.thread_settings.atomic_write', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                save_thread(self.config, 'session-a', {**previous['settings'], 'temperature': .5}, previous['revision'])
        self.assertEqual(self.path().read_bytes(), original)
        self.assertEqual(view_thread(self.config, 'session-a'), previous)

    def test_concurrent_initialization_and_stale_saves_have_one_winner(self):
        barrier = threading.Barrier(4)
        def initialize(index):
            barrier.wait()
            return ensure_thread(self.config, 'session-a', {**thread_defaults(self.config), 'temperature': index / 10})
        with ThreadPoolExecutor(max_workers=4) as pool:
            initialized = list(pool.map(initialize, range(4)))
        self.assertTrue(all(item == initialized[0] for item in initialized))
        barrier = threading.Barrier(4)
        def save(index):
            barrier.wait()
            try:
                return save_thread(self.config, 'session-a',
                                   {**initialized[0]['settings'], 'temperature': index / 10}, initialized[0]['revision'])
            except ValueError as exc:
                self.assertIn('another window', str(exc))
                return None
        with ThreadPoolExecutor(max_workers=4) as pool:
            saved = [item for item in pool.map(save, range(4)) if item is not None]
        self.assertEqual(len(saved), 1)
        self.assertEqual(view_thread(self.config, 'session-a'), saved[0])

    def test_explicit_save_initializes_missing_session_and_rejects_stale_empty_revision(self):
        defaults = thread_defaults(self.config)
        saved = save_thread(self.config, 'session-a', defaults, None)
        self.assertTrue(saved['initialized'])
        with self.assertRaisesRegex(ValueError, 'another window'):
            save_thread(self.config, 'session-a', defaults, None)
        with self.assertRaises(ValueError):
            save_thread(self.config, 'session-a', defaults, 'invalid')
        self.assertEqual(view_thread(self.config, 'session-a'), saved)


    def test_task_catalog_is_explicit_per_chat_and_general_keeps_legacy_settings(self):
        from local_harness.thread_editor import edit_thread
        from local_harness.terminal_chat import PlainTerminal
        first = ensure_thread(self.config, 'session-a')
        second = ensure_thread(self.config, 'session-b')
        view = PlainTerminal(ask=lambda _: self.fail('Enum must not require typed input'))
        with patch.object(view, 'choose', side_effect=['advanced', 4, 'coding', 'save']) as choose, patch.object(view, 'say'):
            edited = edit_thread(self.config, 'session-a', first['settings'], view)
        self.assertNotIn((4, 'Tool policy: Auto'), choose.call_args_list[0].args[1])
        self.assertIn((4, 'Tool policy: Auto'), choose.call_args_list[1].args[1])
        self.assertEqual(edited['tool_catalog'], 'coding')
        self.assertEqual(view_thread(self.config, 'session-b'), second)
        self.assertEqual(validate_thread_settings({**first['settings'], 'tool_catalog': 'general'}),
                         {key: value for key, value in first['settings'].items() if key != 'tool_catalog'})
        for catalog in ('research', '', None, True, ['coding']):
            with self.subTest(catalog=catalog), self.assertRaises(ValueError):
                validate_thread_settings({**first['settings'], 'tool_catalog': catalog})


if __name__ == '__main__':
    unittest.main()
