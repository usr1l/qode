"""Switches may only release the instance reviewed before the operation."""

from dataclasses import replace
import queue
import tempfile
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.model_operations import ModelOperations
from local_harness.model_selection import read_active_selection, save_active_selection
from local_harness.model_transport import AdapterError
from local_harness.models import ModelManager
from test_models import Backend, FakeAdapter, healthy_host, instance, model


class SwitchIdentityTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.config = RuntimeConfig(state_dir=directory.name, model='current')
        self.old = model('old', loaded_instances=[instance('current')])
        self.new = model('new')
        self.backend = Backend([self.old, self.new])
        self.adapter = FakeAdapter(self.backend)
        self.manager = ModelManager(self.config, self.backend, self.adapter, healthy_host)
        save_active_selection(self.config, 'current', 'old', 'medium')
        self.original = read_active_selection(self.config)
        self.operations = ModelOperations(self.manager)
        self.addCleanup(self.operations.close)

    def switch(self, key='new', **options):
        self.operations.start(key, **options)
        self.operations._thread.join(3)
        self.assertFalse(self.operations._thread.is_alive())
        return self.operations.snapshot()

    def mutations(self):
        return [action for action, _ in self.adapter.calls if action in ('unload', 'load')]

    def assert_refused(self, job):
        self.assertEqual(self.mutations(), [])
        self.assertEqual(job['phase'], 'failed', job)
        self.assertEqual(read_active_selection(self.config), self.original)
        self.assertEqual(self.operations.runtime.status()['model'], 'current')
        self.assertFalse(self.operations.busy)

    def test_external_target_appearing_after_preflight_is_never_unloaded(self):
        def add_target():
            self.new['loaded_instances'] = [instance('added-after-preflight')]
            return healthy_host()

        self.manager.probe = add_target
        self.assert_refused(self.switch())
        self.assertEqual(self.new['loaded_instances'], [instance('added-after-preflight')])

    def test_new_instance_of_target_alias_is_not_authorized(self):
        self.manager.config = replace(self.config, model_aliases={'alternate': 'new'})
        alias = model('alternate')
        self.backend.models.append(alias)
        reviewed = self.operations.preflight('new')
        self.old['loaded_instances'] = []
        alias['loaded_instances'] = [instance('current')]
        self.assert_refused(self.switch(assessment_id=reviewed['id']))

    def test_matching_identifier_and_key_cannot_hide_replacement_during_warning(self):
        self.adapter.estimate['passesGuardrails'] = False
        reviewed = self.operations.preflight('new')
        self.old['loaded_instances'][0]['reference'] = 'replacement'
        self.assert_refused(self.switch(assessment_id=reviewed['id'], accept_warnings=True))

    def test_disappearance_during_assessment_cannot_authorize_a_load(self):
        def remove_model():
            self.old['loaded_instances'].clear()
            return healthy_host()

        self.manager.probe = remove_model
        self.assert_refused(self.switch())

    def test_different_key_with_same_identifier_and_reference_is_refused(self):
        def replace_model():
            self.old['key'] = 'unrelated'
            return healthy_host()

        self.manager.probe = replace_model
        self.assert_refused(self.switch())

    def test_another_model_appearing_before_first_load_is_not_a_switch(self):
        self.old['loaded_instances'] = []
        reviewed = self.operations.preflight('new')
        self.old['loaded_instances'] = [instance('current')]
        self.assert_refused(self.switch(assessment_id=reviewed['id']))

    def test_unverifiable_and_disagreeing_snapshots_refuse_switch(self):
        call = self.adapter.call
        for change in ({'instanceReference': None}, {'identifier': 'other'}, {'modelKey': 'other'}):
            with self.subTest(change=change):
                def inconsistent(action, **kwargs):
                    rows = call(action, **kwargs)
                    if action == 'snapshot' and rows:
                        rows[0]['info'].update(change)
                    return rows

                with patch.object(self.adapter, 'call', side_effect=inconsistent):
                    self.assert_refused(self.switch())

    def test_ambiguous_or_missing_sdk_inventory_cannot_authorize_an_unload(self):
        snapshot = self.adapter.call('snapshot')
        for rows in ([], snapshot * 2, [None], [{'info': {}}]):
            with self.subTest(rows=rows), patch.object(self.adapter, 'call', return_value=rows) as call:
                self.assert_refused(self.switch())
                call.assert_called_once_with('snapshot')

    def test_supplied_assessment_cannot_be_silently_replaced(self):
        with self.assertRaisesRegex(ValueError, 'Refresh'):
            self.operations.start('new', assessment_id='missing')
        self.assertEqual(self.adapter.calls, [])
        self.assertIsNone(self.operations.snapshot())

    def test_reuse_rechecks_identity_after_settings_verification(self):
        verify = self.manager.verify_instance

        def replace_after_verify(*args, **kwargs):
            result = verify(*args, **kwargs)
            if kwargs.get('settings') is not None:
                self.old['loaded_instances'][0]['reference'] = 'replacement'
            return result

        self.manager.verify_instance = replace_after_verify
        self.assert_refused(self.switch('old'))

    def test_new_instance_during_second_memory_check_stops_replacement_load(self):
        def add_after_unload():
            if not self.old['loaded_instances']:
                self.new['loaded_instances'] = [instance('external')]
            return healthy_host()

        self.manager.probe = add_after_unload
        job = self.switch()
        self.assertEqual(self.mutations(), ['unload'])
        self.assertEqual(job['phase'], 'failed')
        self.assertFalse(job.get('load_started'))
        self.assertEqual(job['previous_key'], 'old')
        self.assertEqual(self.new['loaded_instances'], [instance('external')])

    def test_verified_switch_scopes_both_adapter_requests(self):
        job = self.switch()
        self.assertEqual(job['phase'], 'succeeded', job)
        self.assertEqual(self.mutations(), ['unload', 'load'])
        unload, load = [args for action, args in self.adapter.calls if action in ('unload', 'load')]
        self.assertEqual(unload['expected_instance'], {
            'modelKey': 'old', 'identifier': 'current', 'instanceReference': 'ref-current'})
        self.assertIsNone(load['expected_instance'])

    def test_external_change_during_load_blocks_adoption(self):
        finish = self.adapter.finish
        for replaced in (False, True):
            with self.subTest(replaced=replaced):
                self.old['loaded_instances'] = []
                self.new['loaded_instances'] = []

                def change_inventory(*args):
                    result = finish(*args)
                    if replaced:
                        self.new['loaded_instances'][0]['reference'] = 'replacement'
                    else:
                        self.old['loaded_instances'] = [instance('external')]
                    return result

                with patch.object(self.adapter, 'finish', side_effect=change_inventory):
                    job = self.switch()
                self.assertEqual(job['phase'], 'failed')
                self.assertEqual(read_active_selection(self.config), self.original)
                self.assertFalse(any(action == 'unload' for action, _ in self.adapter.calls))

    def test_adapter_refusal_leaves_selection_and_external_instance_intact(self):
        call = self.adapter.call

        def refuse(action, **kwargs):
            if action == 'unload':
                self.old['loaded_instances'][0]['reference'] = 'replacement'
                return {'outcome': 'inventory_changed'}
            return call(action, **kwargs)

        with patch.object(self.adapter, 'call', side_effect=refuse):
            self.assert_refused(self.switch())

    def test_lost_unload_acknowledgment_preserves_uncertainty(self):
        call = self.adapter.call

        def lose_reply(action, **kwargs):
            result = call(action, **kwargs)
            if action == 'unload':
                raise AdapterError('Lost unload result')
            return result

        with patch.object(self.adapter, 'call', side_effect=lose_reply):
            self.assertEqual(self.switch()['phase'], 'unknown')
        self.assertEqual(self.mutations(), ['unload'])
        self.assertTrue(self.operations.busy)
        self.assertEqual(read_active_selection(self.config), self.original)

    def test_lost_final_identity_check_does_not_settle_a_submitted_load(self):
        self.old['loaded_instances'] = []
        verify = self.manager.verify_instance

        def disconnected(action, **kwargs):
            raise AdapterError('Lost SDK connection')

        def disconnect_after_settings(*args, **kwargs):
            result = verify(*args, **kwargs)
            self.adapter.call = disconnected
            return result

        self.manager.verify_instance = disconnect_after_settings
        self.assertEqual(self.switch()['phase'], 'unknown')
        self.assertTrue(self.operations.busy)
        self.assertEqual(read_active_selection(self.config), self.original)

    def test_refused_or_cancelled_load_never_cleans_up_an_external_instance(self):
        self.old['loaded_instances'] = []
        for response, phase in [({'outcome': 'inventory_changed'}, 'failed'),
                                ({'outcome': 'cancelled', 'submitted': False}, 'cancelled')]:
            with self.subTest(response=response):
                def refuse(action, **kwargs):
                    self.new['loaded_instances'] = [instance(kwargs['identifier'])]
                    result = queue.Queue()
                    result.put({'result': response})
                    return 'fixture', result

                with patch.object(self.adapter, 'begin', side_effect=refuse):
                    job = self.switch()
                self.assertEqual(job['phase'], phase)
                self.assertFalse(job['load_started'])
                self.assertEqual(self.mutations(), [])
                self.assertEqual(self.new['loaded_instances'], [instance(job['identifier'])])
                self.new['loaded_instances'] = []

    def test_unchanged_reuse_does_not_load_or_unload(self):
        self.assertEqual(self.switch('old')['phase'], 'succeeded')
        self.assertEqual(self.mutations(), [])
