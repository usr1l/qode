"""User-owned model choices with real coordination and a simulated model adapter."""

from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.model_picker import choose_model
from local_harness.model_selection import read_active_selection
from local_harness.model_transport import AdapterError
from local_harness.models import ModelError, ModelManager
from local_harness.state import prepare_state_directory
from local_harness.inference_state import InferenceReservation, InferenceUnresolved
from test_models import Backend, FakeAdapter, healthy_host, instance, model


class View:
    def __init__(self, answers):
        self.answers = iter(answers)
        self.choices, self.messages, self.progress = [], [], []

    def choose(self, title, options, default=None):
        self.choices.append((title, options, default))
        return next(self.answers)

    def say(self, message):
        self.messages.append(message)

    def status(self, message):
        pass

    def model_operation(self, job, name=''):
        self.progress.append(job)

    def shared_model(self, state):
        self.shared_state = state


class ModelPickerTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.config = RuntimeConfig(state_dir=self.directory.name, model='first-instance', model_cancel_grace=1)
        self.backend = Backend([
            model('first', 'Q6_K', display_name='Qwen3.5 9B', loaded_instances=[instance('first-instance')]),
            model('second', 'Q8_0', display_name='Qwen3.5 9B'),
        ])
        self.adapter = FakeAdapter(self.backend)
        self.manager = ModelManager(self.config, self.backend, self.adapter, healthy_host)

    def pick(self, view):
        with patch('local_harness.model_picker.ModelManager', return_value=self.manager):
            return choose_model(self.config, 'first-instance', view)

    def test_discovery_and_escape_do_not_load_or_write_selection(self):
        view = View([None])
        self.assertIsNone(self.pick(view))
        options = view.choices[0][1]
        self.assertEqual(options, [('first-instance', 'Qwen 3.5 9B (Q6_K)  ✓'),
                                   ('second', 'Qwen 3.5 9B (Q8_0)  (not loaded)')])
        self.assertEqual(self.adapter.calls, [])
        self.assertIsNone(read_active_selection(self.config))
        self.assertFalse((Path(self.directory.name) / 'model-operation.json').exists())
        # Opening the picker before the first task must leave launchable app state.
        self.assertEqual(prepare_state_directory(self.config.state_dir), Path(self.directory.name))

    def stale_request(self):
        prepare_state_directory(self.config.state_dir)
        record = InferenceReservation(self.config.state_dir, self.config.endpoint, 'first-instance').begin()
        record.unknown('Fixture ended without a final event')
        return record

    def test_idle_request_is_reconciled_before_opening_the_model_menu(self):
        record = self.stale_request()
        self.adapter.processing = [{'identifier':'first-instance', 'status':'idle', 'queued':0}]
        view = View([None])
        self.assertIsNone(self.pick(view))
        self.assertTrue(view.choices)
        self.assertFalse(record.path.exists())
        self.assertEqual([action for action, _ in self.adapter.calls], ['processing'])
        self.assertEqual(self.backend.models[0]['loaded_instances'][0]['id'], 'first-instance')
        self.assertIsNone(read_active_selection(self.config))

    def test_request_finishing_while_menu_is_open_is_reconciled_before_selection(self):
        self.adapter.processing = [{'identifier':'first-instance', 'status':'idle', 'queued':0}]
        view = View([])
        def choose(*_):
            self.stale_request()
            return 'first-instance'
        view.choose = choose
        selected = self.pick(view)
        self.assertEqual(selected[0], 'first-instance')
        self.assertEqual(view.shared_state['model']['id'], 'first-instance')
        self.assertFalse(any(action in {'load', 'unload'} for action, _ in self.adapter.calls))

    def test_busy_queued_and_unverifiable_requests_remain_blocked_before_menu(self):
        for states in ([{'identifier':'first-instance', 'status':'generating', 'queued':1}],
                       [{'identifier':'first-instance', 'status':'idle', 'queued':1}], None):
            with self.subTest(states=states):
                record = self.stale_request()
                self.adapter.processing = states
                view = View([])
                with self.assertRaises(InferenceUnresolved): self.pick(view)
                self.assertEqual(view.choices, [])
                self.assertTrue(record.path.exists())
                self.assertFalse(any(action in {'load', 'unload'} for action, _ in self.adapter.calls))
                record.path.unlink()

    def test_unowned_state_is_rejected_before_inventory_or_mutation(self):
        original = Path(self.directory.name) / 'personal.txt'
        original.write_text('preserve this')
        with patch('local_harness.model_picker.ModelManager') as manager:
            with self.assertRaisesRegex(ValueError, 'belong to this application'):
                choose_model(self.config, 'first-instance', View([None]))
            manager.assert_not_called()
        self.assertEqual(list(Path(self.directory.name).iterdir()), [original])

    def test_extra_loaded_instances_block_selection(self):
        self.backend.models[1]['loaded_instances'] = [instance('second-instance')]
        with self.assertRaisesRegex(ModelError, 'Unload extra'):
            self.pick(View(['second-instance']))
        self.assertEqual(self.adapter.calls, [])
        self.assertIsNone(read_active_selection(self.config))

    def test_unloaded_model_requires_explicit_load_choice(self):
        self.assertIsNone(self.pick(View(['second', False])))
        self.assertEqual(self.adapter.calls, [('snapshot', {})])
        self.assertEqual(self.backend.models[0]['loaded_instances'][0]['id'], 'first-instance')
        self.assertIsNone(read_active_selection(self.config))

    def test_replacement_during_either_confirmation_requires_a_fresh_choice(self):
        for during_warning in (False, True):
            with self.subTest(during_warning=during_warning):
                self.backend.models[0]['loaded_instances'] = [instance('first-instance')]
                self.adapter.estimate['passesGuardrails'] = not during_warning
                view = View(['second', True, True])
                choose = view.choose

                def replace_during_prompt(*args):
                    answer = choose(*args)
                    if len(view.choices) == (3 if during_warning else 2):
                        self.backend.models[0]['loaded_instances'][0]['reference'] = 'replacement'
                    return answer

                view.choose = replace_during_prompt
                with self.assertRaisesRegex(ModelError, 'Refresh'):
                    self.pick(view)
                self.assertFalse(any(action in {'load', 'unload'} for action, _ in self.adapter.calls))
                self.assertIsNone(read_active_selection(self.config))

    def test_unavailable_identity_is_a_picker_error_before_confirmation(self):
        view = View(['second'])
        with patch.object(self.adapter, 'call', side_effect=AdapterError('No SDK connection')) as call:
            with self.assertRaisesRegex(ModelError, 'No SDK connection'):
                self.pick(view)
        call.assert_called_once_with('snapshot')
        self.assertEqual(len(view.choices), 1)

    def test_disappearing_target_cannot_redirect_confirmation_to_an_alias(self):
        self.config = replace(self.config, model_aliases={'alternate': 'second'})
        self.manager.config = self.config
        self.backend.models.append(model('alternate'))
        view = View(['second', True])
        choose = view.choose

        def remove_during_confirmation(*args):
            answer = choose(*args)
            if answer is True:
                self.backend.models.pop(1)
            return answer

        view.choose = remove_during_confirmation
        with self.assertRaisesRegex(ModelError, 'Refresh'):
            self.pick(view)
        self.assertFalse(any(action in {'load', 'unload'} for action, _ in self.adapter.calls))
        self.assertIsNone(read_active_selection(self.config))

    def test_explicit_load_uses_existing_operation_and_returns_verified_instance(self):
        view = View(['second', True])
        identifier, name, settings = self.pick(view)
        self.assertEqual(view.shared_state['model']['id'], identifier)
        self.assertEqual(view.shared_state['model']['key'], 'second')
        self.assertEqual(settings, self.manager.settings('second'))
        self.assertEqual(name, 'Qwen 3.5 9B (Q8_0)')
        self.assertEqual(read_active_selection(self.config)['identifier'], identifier)
        self.assertEqual(self.backend.models[0]['loaded_instances'], [])
        self.assertEqual(self.backend.models[1]['loaded_instances'][0]['id'], identifier)
        self.assertEqual([action for action, _ in self.adapter.calls].count('load'), 1)

    def test_loading_progress_updates_before_completion_then_clears(self):
        self.adapter.release.clear()
        begin = self.adapter.begin
        callback = None
        def tracked_begin(*args, progress=None, **kwargs):
            nonlocal callback
            callback = progress
            return begin(*args, progress=progress, **kwargs)
        self.adapter.begin = tracked_begin
        view = View(['second', True])
        def update(job, name=''):
            view.progress.append(job)
            if job and job.get('phase') == 'loading':
                if job.get('progress') == .25:
                    callback(.65)
                elif job.get('progress') == .65:
                    self.adapter.release.set()
        view.model_operation = update
        self.pick(view)
        reported = [job.get('progress') for job in view.progress if job and job['phase'] == 'loading']
        self.assertIn(.25, reported)
        self.assertIn(.65, reported)
        self.assertEqual(view.progress[-2]['phase'], 'succeeded')
        self.assertIsNone(view.progress[-1])

    def test_declined_memory_warnings_preserve_loaded_model(self):
        self.manager.probe = lambda: {'error': 'fixture memory unavailable'}
        view = View(['second', True, False])
        self.assertIsNone(self.pick(view))
        self.assertTrue(view.messages)
        self.assertEqual(view.choices[-1][2], False)
        self.assertFalse(any(action in {'load', 'unload'} for action, _ in self.adapter.calls))
        self.assertEqual(self.backend.models[0]['loaded_instances'][0]['id'], 'first-instance')

    def test_failed_load_is_not_reported_as_selected(self):
        self.adapter.server_failure = True
        with self.assertRaisesRegex(ModelError, 'rejected'):
            self.pick(View(['second', True]))
        self.assertIsNone(read_active_selection(self.config))

    def test_stale_choice_cannot_switch_to_reassigned_instance(self):
        view = View([])
        def choose(*args):
            self.backend.models[0]['loaded_instances'] = []
            self.backend.models[1]['loaded_instances'] = [instance('first-instance')]
            return 'first-instance'
        view.choose = choose
        with self.assertRaisesRegex(ModelError, 'no longer ready'):
            self.pick(view)
        self.assertFalse(any(action in {'load', 'unload'} for action, _ in self.adapter.calls))

    def test_interrupt_cancels_the_owned_load(self):
        self.adapter.release.clear()
        view = View(['second', True])
        interrupted = False
        def update(job, name=''):
            nonlocal interrupted
            view.progress.append(job)
            if self.adapter.entered.is_set() and not interrupted:
                interrupted = True
                raise KeyboardInterrupt
        view.model_operation = update
        with self.assertRaises(KeyboardInterrupt):
            self.pick(view)
        self.assertIn('cancel', [action for action, _ in self.adapter.calls])
        self.assertEqual(self.backend.models[1]['loaded_instances'], [])
        self.assertTrue(view.progress[-2]['cancel_requested'])
        self.assertIsNone(view.progress[-1])
