"""Thinking controls use advertised capabilities and preserve private chat state."""
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.shared_model import reasoning_capabilities, provider_reasoning, shared_model_state
from local_harness.thread_settings import (ensure_thread, save_thread, thread_fields,
                                           validate_thread_settings, view_thread)
from local_harness.thread_editor import edit_thread
from local_harness.terminal_chat import PlainTerminal
from scripts.thread_settings import request
from test_deepseek import fixture_manager


class ThreadThinkingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.config = RuntimeConfig(state_dir=str(Path(temporary.name) / 'state'))
        self.capabilities = reasoning_capabilities({'options': [
            {'value': 'none', 'label': 'Off'}, {'value': 'medium', 'label': 'On'}]})
        self.model = {'reasoning': self.capabilities}
        self.record = ensure_thread(self.config, 'chat-a')

    def test_metadata_maps_explicit_off_without_changing_provider_default(self):
        self.assertEqual(provider_reasoning(self.capabilities),
                         {'reasoningEfforts': {'off': None, 'minimal': 'none', 'medium': 'medium'}})
        self.assertEqual(provider_reasoning(None), {})
        self.assertEqual(provider_reasoning({'options': [{'value': 'unknown'}]}), {})
        manager = fixture_manager(self.config)
        manager.backend.models[0]['capabilities'] = {}
        state = shared_model_state(self.config, manager.inventory(self.config.model))
        self.assertEqual(state['model']['reasoning']['options'], [])

    def test_loaded_instance_does_not_inherit_an_alias_thinking_capability(self):
        manager = fixture_manager(self.config)
        manager.config = replace(manager.config, model_aliases={'other': 'fixture'},
                                 model_load_presets={'fixture': 'other'})
        manager.backend.models[0]['capabilities'] = {}
        inventory = manager.inventory('not-selected')
        self.assertTrue(inventory['models'][0]['reasoning']['options'])
        state = shared_model_state(manager.config, inventory)
        self.assertEqual(state['model']['reasoning']['options'], [])

    def test_optional_default_and_invalid_efforts_preserve_legacy_records(self):
        settings = self.record['settings']
        self.assertEqual(validate_thread_settings({**settings, 'reasoning_effort': 'default'}), settings)
        for invalid in ('off', 'on', 'minimal', '', None, True, [], {}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate_thread_settings({**settings, 'reasoning_effort': invalid})
        self.assertEqual(view_thread(self.config, 'chat-a'), self.record)

    def test_dynamic_choices_and_supported_saves_preserve_other_chats(self):
        other = ensure_thread(self.config, 'chat-b')
        self.assertEqual(thread_fields(self.record, self.model)['fields'][-1]['choices'],
                         ['default', 'none', 'medium'])
        self.assertEqual(thread_fields(self.record)['fields'][-1]['choices'], ['default'])
        edited = save_thread(self.config, 'chat-a', {**self.record['settings'], 'reasoning_effort': 'none'},
                             self.record['revision'], model=self.model)
        self.assertEqual(view_thread(self.config, 'chat-b'), other)
        unsupported = thread_fields(edited, None)['fields'][-1]
        self.assertIn('unavailable', unsupported['choice_labels']['none'])
        retained = save_thread(self.config, 'chat-a', {**edited['settings'], 'temperature': .4},
                               edited['revision'], model=None)
        self.assertEqual(retained['settings']['reasoning_effort'], 'none')
        with self.assertRaisesRegex(ValueError, 'supported'):
            save_thread(self.config, 'chat-a', {**retained['settings'], 'reasoning_effort': 'high'},
                        retained['revision'], model=self.model)
        reset = save_thread(self.config, 'chat-a', {**retained['settings'], 'reasoning_effort': 'default'},
                            retained['revision'], model=None)
        self.assertNotIn('reasoning_effort', reset['settings'])
        with self.assertRaisesRegex(ValueError, 'another window'):
            save_thread(self.config, 'chat-a', edited['settings'], edited['revision'], model=self.model)

    def test_terminal_editor_uses_the_same_capability_choices_and_reset(self):
        view = PlainTerminal(ask=lambda _: self.fail('Thinking uses enum choices'))
        view.shared_state = {'model': self.model}
        thinking = len(self.record['fields'])
        with patch.object(view, 'choose', side_effect=[thinking, 'none', 'save']) as choose, patch.object(view, 'say'):
            saved = edit_thread(self.config, 'chat-a', self.record['settings'], view)
        self.assertIn((thinking, 'Thinking: Default (model behavior)'), choose.call_args_list[0].args[1])
        self.assertEqual(choose.call_args_list[1].args[1],
                         [('default', 'Default (model behavior)'), ('none', 'Off'), ('medium', 'On')])
        self.assertEqual(saved['reasoning_effort'], 'none')
        with patch.object(view, 'choose', side_effect=[thinking, 'default', 'save']), patch.object(view, 'say'):
            reset = edit_thread(self.config, 'chat-a', saved, view)
        self.assertNotIn('reasoning_effort', reset)

    def test_web_bridge_validates_choices_and_stale_revisions_atomically(self):
        def call(data):
            return request('', {'session_id': 'chat-a', **data}, self.config.state_dir)
        record = call({'action': 'read', 'model': self.model})
        self.assertEqual(record['fields'][-1]['choices'], ['default', 'none', 'medium'])
        saved = call({'action': 'save', 'settings': {**record['settings'], 'reasoning_effort': 'none'},
                      'revision': record['revision'], 'model': self.model})
        with self.assertRaisesRegex(ValueError, 'another window'):
            call({'action': 'save', 'settings': record['settings'], 'revision': record['revision'], 'model': self.model})
        with self.assertRaisesRegex(ValueError, 'supported'):
            call({'action': 'save', 'settings': {**saved['settings'], 'reasoning_effort': 'high'},
                  'revision': saved['revision'], 'model': self.model})
        self.assertEqual(view_thread(self.config, 'chat-a')['settings'], saved['settings'])


if __name__ == '__main__':
    unittest.main()
