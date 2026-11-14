"""Capability-aware reasoning presentation, with temporary state only."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.profile_editor import edit_fields
from local_harness.profile_store import reasoning_fields, reasoning_field_for_draft
from local_harness.thread_editor import edit_thread
from local_harness.thread_settings import ensure_thread, view_thread


def binary_capabilities():
    return {'options': [{'value': 'off', 'label': 'Off'}, {'value': 'on', 'label': 'On'}],
            'default': 'on', 'budget': True}


class ReasoningControlTests(unittest.TestCase):
    def setUp(self):
        self.settings = {'context_tokens': 8192, 'max_output_tokens': 512, 'temperature': .1}

    def test_binary_controls_explain_provider_default_and_independent_settings(self):
        field = reasoning_fields(self.settings, binary_capabilities(), 'Next turn.')[0]
        self.assertEqual(field['choices'], ['auto', 'off', 'on'])
        self.assertEqual(field['choice_labels']['auto'], 'Model default (On)')
        self.assertIn('Qode does not choose effort from the task', field['description'])
        self.assertIn('On/Off thinking, without graded effort levels', field['description'])
        self.assertIn('Tool access, permissions and concurrent requests are configured separately', field['description'])

    def test_graded_controls_only_offer_advertised_choices(self):
        caps = {'options': [{'value': 'low', 'label': 'Low'}, {'value': 'high', 'label': 'High'}],
                'default': 'high', 'budget': False}
        field, = reasoning_fields(self.settings, caps, 'Next turn.')
        self.assertEqual(field['choices'], ['auto', 'low', 'high'])
        self.assertIn('Effort levels are supplied by this model', field['description'])
        self.assertNotIn('On/Off thinking', field['description'])

    def test_unavailable_saved_choices_remain_visible_without_altering_preferences(self):
        settings = {**self.settings, 'reasoning_effort': 'on', 'reasoning_budget_tokens': 64}
        original = deepcopy(settings)
        effort, budget = reasoning_fields(settings, {}, 'Next turn.')
        self.assertEqual(effort['disabled_choices'], ['on'])
        self.assertTrue(budget['unavailable'])
        self.assertEqual(reasoning_field_for_draft(budget, settings)['presets'], [])
        self.assertEqual(settings, original)
        self.assertEqual(reasoning_fields(self.settings, {}, 'Next turn.'), [])

    def test_budget_limits_follow_current_draft_output_and_preserve_original_field(self):
        settings = {**self.settings, 'reasoning_effort': 'on', 'reasoning_budget_tokens': 64}
        original = reasoning_fields(settings, binary_capabilities(), 'Next turn.')[1]
        snapshot = deepcopy(original)
        smaller = reasoning_field_for_draft(original, {**settings, 'max_output_tokens': 128})
        self.assertEqual(smaller['max'], 127)
        self.assertEqual([p['value'] for p in smaller['presets']], [64])
        self.assertIn('Budget left after the full thinking cap: 64 tokens', smaller['description'])
        larger = reasoning_field_for_draft(original, {**settings, 'max_output_tokens': 1024})
        self.assertEqual(larger['max'], 1023)
        self.assertEqual([p['value'] for p in larger['presets']], [64, 128, 256])
        self.assertEqual(original, snapshot)

    def test_exhausted_output_budget_has_actionable_guidance(self):
        settings = {**self.settings, 'reasoning_effort': 'on', 'reasoning_budget_tokens': 64}
        field = reasoning_fields(settings, binary_capabilities(), 'Next turn.')[1]
        invalid = reasoning_field_for_draft(field, {**settings, 'max_output_tokens': 64})
        self.assertIn('Lower the thinking cap or increase maximum output before saving', invalid['description'])
        empty = reasoning_field_for_draft(field, {**self.settings, 'max_output_tokens': 1})
        self.assertTrue(empty['unavailable'])
        self.assertEqual(empty['presets'], [])
        self.assertIn('Increase maximum output before adding a thinking cap', empty['description'])

    def test_terminal_budget_picker_refreshes_after_output_edit(self):
        from local_harness.terminal_chat import PlainTerminal
        settings = {**self.settings, 'reasoning_effort': 'on'}
        fields = [{'path': ['max_output_tokens'], 'label': 'Maximum output tokens', 'type': 'int',
                   'min': 1, 'max': 16384, 'presets': [{'value': 32, 'label': '32'}]},
                  reasoning_fields(settings, binary_capabilities(), 'Next turn.')[1]]
        view = PlainTerminal(ask=lambda _: self.fail('Use controlled editor choices'))
        with patch.object(view, 'choose', side_effect=[0, 32, 1, 'custom', 'save']) as choose, \
             patch.object(view, 'edit_value', return_value=16) as edit, patch.object(view, 'say') as say:
            draft = edit_fields(view, 'Fixture', settings, fields, 'Save')
        self.assertEqual(draft['max_output_tokens'], 32)
        self.assertEqual(draft['reasoning_budget_tokens'], 16)
        self.assertNotIn((64, '64 tokens'), choose.call_args_list[3].args[1])
        self.assertIn('from 1 to 31', edit.call_args.args[2])
        self.assertTrue(any('Total output limit: 32 tokens' in str(call) for call in say.call_args_list))
        self.assertTrue(any('Budget left after the full thinking cap: 16 tokens' in str(call) for call in say.call_args_list))

    def test_terminal_effort_explanation_and_resumed_choice_survive_model_change(self):
        from local_harness.terminal_chat import PlainTerminal
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=str(Path(directory) / 'state'))
            ensure_thread(config, 'reasoning-chat', self.settings)
            view = PlainTerminal(ask=lambda _: self.fail('Use controlled editor choices'))
            with patch.object(view, 'choose', return_value='on'), patch.object(view, 'say') as say:
                selected = edit_thread(config, 'reasoning-chat', None, view,
                                       reasoning=binary_capabilities(), effort_only=True)
            self.assertEqual(selected['reasoning_effort'], 'on')
            self.assertTrue(any('Qode does not choose effort from the task' in str(call) for call in say.call_args_list))
            resumed = view_thread(config, 'reasoning-chat', reasoning={})
            self.assertEqual(resumed['settings'], selected)
            self.assertEqual(resumed['fields'][-1]['disabled_choices'], ['on'])
