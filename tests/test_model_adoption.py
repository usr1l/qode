"""Admission and explicit recovery of Qode-owned loads using controlled inventories."""

from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.coordination import ModelAccessBusy, model_access
from local_harness.errors import BusyError
from local_harness.model_operations import ModelOperations
from local_harness.model_selection import read_active_selection
from local_harness.model_transport import AdapterError
from local_harness.models import ModelError, ModelManager
from test_models import Backend, FakeAdapter, healthy_host, instance, model


class AdoptionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.config = RuntimeConfig(state_dir=directory.name, model='old')
        self.record = Path(directory.name) / 'model-operation.json'
        self.backend = Backend([model('old'), model('new')])
        self.adapter = FakeAdapter(self.backend)
        self.owner = self.operations()

    @property
    def instances(self):
        return self.backend.models[1]['loaded_instances']

    def operations(self, config=None):
        operations = ModelOperations(ModelManager(config or self.config, self.backend, self.adapter, healthy_host))
        self.addCleanup(operations.close)
        return operations

    def wait(self, owner):
        owner._thread.join(3)
        self.assertFalse(owner._thread.is_alive())
        return owner.snapshot()

    def assert_blocked(self):
        with self.assertRaisesRegex(ModelAccessBusy, 'recover'):
            with model_access(self.config.state_dir):
                self.fail('The unverified load was admitted')

    def assert_allowed(self):
        with model_access(self.config.state_dir):
            pass

    def cancelled_late_load(self):
        self.adapter.ignore_cancel = True
        self.adapter.release.clear()
        job = self.owner.start('new')
        try:
            self.assertTrue(self.adapter.entered.wait(2))
            self.assertTrue(self.owner.cancel(job['id'])['cancel_requested'])
        finally:
            self.adapter.release.set()
        return self.wait(self.owner)

    def failed_verification(self):
        self.adapter.loaded_context = 8192
        self.owner.start('new')
        job = self.wait(self.owner)
        self.assertEqual(job['phase'], 'failed')
        self.assertTrue(job['owned_loaded'])
        self.assertIsNone(read_active_selection(self.config))
        return job

    def test_cancelled_completion_survives_rest_failure_and_restart(self):
        request = self.backend.request

        def unavailable(*args):
            if self.instances:
                raise ModelError('Temporary inventory failure')
            return request(*args)

        with patch.object(self.backend, 'request', side_effect=unavailable):
            job = self.cancelled_late_load()
        self.assertEqual(job['phase'], 'unknown')
        self.assertTrue(job['cancel_requested'])
        self.assertEqual(json.loads(self.record.read_text())['phase'], 'unknown')
        self.assert_blocked()
        restarted = self.operations()
        with self.assertRaises(BusyError):
            restarted.start('old')
        self.assertEqual(restarted.reconcile(job['id'])['phase'], 'cancelled')
        self.assertFalse(self.instances)
        unloads = [args for action, args in self.adapter.calls if action == 'unload']
        self.assertEqual(len(unloads), 1)
        self.assertEqual(unloads[0]['expected_instance']['instanceReference'], 'ref-' + job['identifier'])
        self.assert_allowed()

    def test_failed_cleanup_cannot_unload_reassigned_identifier(self):
        with patch.object(self.owner, '_cleanup_cancelled', side_effect=ModelError('No inventory')):
            job = self.cancelled_late_load()
        self.instances[0]['reference'] = 'external'
        recovered = self.operations().reconcile(job['id'])
        self.assertNotEqual(recovered['phase'], 'succeeded')
        self.assertFalse(any(action == 'unload' for action, _ in self.adapter.calls))
        self.assertIsNone(read_active_selection(self.config))
        self.assertEqual(self.instances[0]['reference'], 'external')

    def test_cancellation_checks_identity_before_cleanup_and_confirms_absence(self):
        finish = self.adapter.finish

        def replace_after_completion(*args):
            result = finish(*args)
            self.instances[0]['reference'] = 'external'
            return result

        with patch.object(self.adapter, 'finish', side_effect=replace_after_completion):
            job = self.cancelled_late_load()
        self.assertEqual(job['phase'], 'unknown')
        self.assertFalse(any(action == 'unload' for action, _ in self.adapter.calls))
        self.assert_blocked()

    def test_wrong_profile_blocks_inference_until_verified_against_original_settings(self):
        job = self.failed_verification()
        self.assert_blocked()
        restarted = self.operations(replace(self.config, context_tokens=8192))
        unresolved = restarted.reconcile(job['id'], confirm_stopped=True)
        self.assertNotEqual(unresolved['phase'], 'succeeded')
        self.assert_blocked()
        self.assertIsNone(read_active_selection(self.config))
        self.instances[0]['config']['context_length'] = 32768
        self.assertEqual(restarted.reconcile(job['id'])['phase'], 'succeeded')
        self.assertEqual(read_active_selection(self.config)['identifier'], job['identifier'])
        self.assert_allowed()

    def test_warning_and_cancelled_replacement_cannot_erase_pending_adoption(self):
        self.failed_verification()
        self.adapter.estimate['passesGuardrails'] = False
        replacement = self.operations()
        replacement.start('old')
        warning = self.wait(replacement)
        self.assertEqual(warning['phase'], 'needs_confirmation')
        self.assert_blocked()
        replacement.cancel(warning['id'])
        self.assert_blocked()
        self.adapter.loaded_context = 32768
        reviewed = replacement.preflight('old')
        replacement.start('old', assessment_id=reviewed['id'], accept_warnings=True)
        self.assertEqual(self.wait(replacement)['phase'], 'succeeded')
        self.assert_allowed()

    def test_recovery_never_adopts_a_reused_name_or_operates_on_another_endpoint(self):
        job = self.failed_verification()
        elsewhere = self.operations(replace(self.config, endpoint='http://127.0.0.1:1/v1'))
        with self.assertRaisesRegex(ModelError, 'endpoint'):
            elsewhere.reconcile(job['id'], confirm_stopped=True)
        self.assert_blocked()
        self.instances[0].update(reference='external', config={'context_length': 32768})
        self.assertNotEqual(self.operations().reconcile(job['id'])['phase'], 'succeeded')
        self.assertIsNone(read_active_selection(self.config))
        self.assertFalse(any(action == 'unload' for action, _ in self.adapter.calls))

    def test_confirmed_absence_releases_failed_adoption(self):
        job = self.failed_verification()
        self.instances.clear()
        self.assert_blocked()
        self.operations().reconcile(job['id'], confirm_stopped=True)
        self.assert_allowed()

    def test_known_rejection_and_external_settings_mismatch_have_no_adoption_gate(self):
        self.adapter.server_failure = True
        self.owner.start('new')
        self.assertEqual(self.wait(self.owner)['phase'], 'failed')
        self.instances.append(instance('external', 8192))
        self.assert_allowed()

    def test_recovery_snapshot_failure_preserves_block_across_processes(self):
        job = self.failed_verification()
        with patch.object(self.adapter, 'call', side_effect=AdapterError('SDK offline')):
            result = self.operations().reconcile(job['id'])
        self.assertIn('SDK offline', result['message'])
        self.assert_blocked()

    def test_explicit_unload_only_clears_after_confirmed_release(self):
        job = self.failed_verification()
        self.assert_blocked()
        cleanup = self.operations()
        cleanup.unload(job['identifier'])
        self.assertEqual(self.wait(cleanup)['phase'], 'succeeded')
        self.assertFalse(self.instances)
        self.assert_allowed()

    def test_lost_metadata_with_identity_requires_explicit_reverification(self):
        finish = self.adapter.finish

        def metadata_lost(*args):
            return {**finish(*args), 'outcome': 'unknown'}

        with patch.object(self.adapter, 'finish', side_effect=metadata_lost):
            self.owner.start('new')
            job = self.wait(self.owner)
        self.assertEqual(job['phase'], 'unknown')
        self.assert_blocked()
        self.assertIsNone(read_active_selection(self.config))
        self.assertEqual(self.operations().reconcile(job['id'])['phase'], 'succeeded')
        self.assert_allowed()

    def test_missing_receipt_never_authorizes_adoption_or_cleanup_by_name(self):
        finish = self.adapter.finish

        def missing_reference(*args):
            result = finish(*args)
            del result['info']['instanceReference']
            return result

        with patch.object(self.adapter, 'finish', side_effect=missing_reference):
            self.owner.start('new')
            job = self.wait(self.owner)
        self.assertEqual(job['phase'], 'unknown')
        self.assert_blocked()
        restarted = self.operations()
        restarted.reconcile(job['id'], confirm_stopped=True)
        self.assert_blocked()
        self.assertIsNone(read_active_selection(self.config))
        self.assertFalse(any(action == 'unload' for action, _ in self.adapter.calls))
        self.instances.clear()
        restarted.reconcile(job['id'], confirm_stopped=True)
        self.assert_allowed()

    def test_legacy_failed_loads_remain_unresolved_without_a_receipt(self):
        job = self.failed_verification()
        old = json.loads(self.record.read_text())
        old.pop('owned_instance', None)
        for cancelled in (False, True):
            with self.subTest(cancelled=cancelled):
                old.update(cancel_requested=cancelled, owned_loaded=not cancelled)
                self.record.write_text(json.dumps(old))
                self.assert_blocked()
                restarted = self.operations()
                self.assertTrue(restarted.busy)
                restarted.reconcile(job['id'], confirm_stopped=True)
                self.assert_blocked()
                self.assertFalse(any(action == 'unload' for action, _ in self.adapter.calls))
        old.update(phase='succeeded', owned_loaded=True, cancel_requested=False)
        self.record.write_text(json.dumps(old))
        self.assert_allowed()

    def test_profile_edits_after_success_do_not_block_a_verified_model(self):
        self.owner.start('new')
        job = self.wait(self.owner)
        self.assertEqual(job['phase'], 'succeeded')
        changed = self.operations(replace(self.config, context_tokens=65536))
        self.assertFalse(changed.models.state(job['identifier'], refresh=True)['ready'])
        self.assert_allowed()

    def test_recovery_rejects_settings_from_a_different_instance_reference(self):
        job = self.failed_verification()
        call = self.adapter.call
        snapshots = 0

        def swap_during_verification(action, **kwargs):
            nonlocal snapshots
            value = call(action, **kwargs)
            if action == 'snapshot':
                snapshots += 1
                if snapshots == 2:
                    value[0]['info']['instanceReference'] = 'other'
                    value[0]['config']['contextLength'] = self.config.context_tokens
            return value

        with patch.object(self.adapter, 'call', side_effect=swap_during_verification):
            self.operations().reconcile(job['id'])
        self.assertIsNone(read_active_selection(self.config))
        self.assert_blocked()

    def test_cancelled_worker_cannot_cancel_another_clients_recovery(self):
        self.assertEqual(self.cancelled_late_load()['phase'], 'cancelled')
        self.assertTrue(self.owner._cancel.is_set())
        other = self.operations()
        self.adapter.loaded_context = 8192
        other.start('new')
        job = self.wait(other)
        self.assertEqual(job['phase'], 'failed')
        self.instances[0]['config']['context_length'] = self.config.context_tokens
        self.assertEqual(self.owner.reconcile(job['id'])['phase'], 'succeeded')
        self.assertEqual(self.instances[0]['id'], job['identifier'])

    def test_unacknowledged_cleanup_cannot_release_the_gate_or_repeat_an_unload(self):
        call = self.adapter.call

        def lose_reply(action, **kwargs):
            result = call(action, **kwargs)
            if action == 'unload':
                raise AdapterError('Reply lost')
            return result

        with patch.object(self.adapter, 'call', side_effect=lose_reply):
            job = self.cancelled_late_load()
        self.assertEqual(job['phase'], 'unknown')
        self.assert_blocked()
        self.assertFalse(self.instances)
        self.assertEqual(self.operations().reconcile(job['id'])['phase'], 'cancelled')
        self.assertEqual(sum(action == 'unload' for action, _ in self.adapter.calls), 1)
        self.assert_allowed()

    def test_lost_explicit_unload_and_replacement_need_confirmation_without_second_unload(self):
        job = self.failed_verification()
        call = self.adapter.call

        def lose_reply(action, **kwargs):
            result = call(action, **kwargs)
            if action == 'unload':
                self.instances.append(dict(instance(job['identifier']), reference='replacement'))
                raise AdapterError('Reply lost')
            return result

        with patch.object(self.adapter, 'call', side_effect=lose_reply):
            self.owner.unload(job['identifier'])
            unload = self.wait(self.owner)
        self.assertEqual(unload['phase'], 'unknown')
        self.assert_blocked()
        restarted = self.operations()
        restarted.reconcile(unload['id'])
        self.assert_blocked()
        restarted.reconcile(unload['id'], confirm_stopped=True)
        self.assert_allowed()
        self.assertEqual(self.instances[0]['reference'], 'replacement')
        self.assertEqual(sum(action == 'unload' for action, _ in self.adapter.calls), 1)

    def test_recovery_never_resubmits_an_uncertain_cancellation_unload(self):
        call = self.adapter.call
        attempts = []

        def timeout(action, **kwargs):
            if action == 'unload':
                attempts.append(kwargs)
                raise AdapterError('Unload acknowledgement timed out')
            return call(action, **kwargs)

        with patch.object(self.adapter, 'call', side_effect=timeout):
            job = self.cancelled_late_load()
            self.assertEqual(job['phase'], 'unknown')
            restarted = self.operations()
            self.assertEqual(restarted.reconcile(job['id'])['phase'], 'unknown')
            self.assertEqual(len(attempts), 1)
            self.assert_blocked()
            with self.assertRaises(BusyError):
                restarted.unload(job['identifier'])
            restarted.reconcile(job['id'], confirm_stopped=True)
            self.assertEqual(len(attempts), 1)
            self.assert_blocked()
        self.assertEqual(self.instances[0]['id'], job['identifier'])
        restarted.unload(job['identifier'])
        self.assertEqual(self.wait(restarted)['phase'], 'succeeded')
        self.assert_allowed()

    def test_cancellation_unload_requires_a_durable_record_before_dispatch(self):
        from local_harness.state import atomic_write

        def fail_before_unload(path, text):
            if json.loads(text).get('cleanup_started'):
                raise OSError('Cannot save cleanup state')
            atomic_write(path, text)

        with patch('local_harness.model_operations.atomic_write', side_effect=fail_before_unload):
            job = self.cancelled_late_load()
        self.assertEqual(job['phase'], 'unknown')
        self.assertTrue(self.instances)
        self.assertFalse(any(action == 'unload' for action, _ in self.adapter.calls))
        self.assert_blocked()
        self.assertEqual(self.operations().reconcile(job['id'])['phase'], 'cancelled')
        self.assertFalse(self.instances)
        self.assert_allowed()
