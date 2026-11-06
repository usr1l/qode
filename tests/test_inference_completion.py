"""Completion evidence and same-server idle reconciliation, without real inference."""
import json
import tempfile
import unittest
from unittest.mock import Mock

from local_harness.config import RuntimeConfig
from local_harness.coordination import model_access
from local_harness.http_relay import _Completion
from local_harness.inference_state import InferenceReservation, _records, reconcile_idle_inference


class CompletionTests(unittest.TestCase):
    def event(self, observer, choices):
        message = ('data: '+json.dumps({'choices': choices})+'\n\n').encode()
        for start in range(0, len(message), 3): observer.feed(message[start:start+3])

    def test_chat_finish_reasons_complete_text_tool_and_length_generations(self):
        for reason in ('stop', 'tool_calls', 'length', 'content_filter'):
            with self.subTest(reason=reason):
                observer = _Completion(chat_choices=1)
                self.event(observer, [{'index':0, 'delta': {'content':'hello'}, 'finish_reason':None}])
                self.assertFalse(observer.complete)
                self.event(observer, [{'index':0, 'delta':{}, 'finish_reason':reason}])
                self.assertTrue(observer.complete)

    def test_all_choices_must_finish_and_completion_is_protocol_scoped(self):
        observer = _Completion(chat_choices=2)
        for index in (0, 0, -1, 2):
            self.event(observer, [{'index':index, 'finish_reason':'stop'}])
            self.assertFalse(observer.complete)
        self.event(observer, [{'index':1, 'finish_reason':'length'}])
        self.assertTrue(observer.complete)
        other = _Completion()
        self.event(other, [{'index':0, 'finish_reason':'stop'}])
        self.assertFalse(other.complete)


class IdleReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.config = RuntimeConfig(state_dir=self.temporary.name, model='fixture')
        self.models = Mock()
        self.models.adapter.call.return_value = [{'identifier':'fixture', 'status':'idle', 'queued':0}]

    def record(self, **changes):
        reservation = InferenceReservation(self.config.state_dir, self.config.endpoint, 'fixture').begin()
        reservation.unknown('Fixture dropped response')
        reservation.record.update(changes)
        reservation._save()
        return reservation

    def test_idle_and_absent_instances_clear_unknown_without_confirmation(self):
        for states in ([{'identifier':'fixture', 'status':'idle', 'queued':0}], []):
            with self.subTest(states=states):
                self.record()
                self.models.adapter.call.return_value = states
                self.assertEqual(reconcile_idle_inference(self.config, self.models), 1)
                self.assertEqual(_records(self.config.state_dir), [])
        self.assertTrue(all(call.args == ('processing',) for call in self.models.adapter.call.call_args_list))

    def test_busy_queued_unknown_and_malformed_states_remain_blocked(self):
        record = self.record()
        for states in ([{'identifier':'fixture', 'status':'generating', 'queued':1}],
                       [{'identifier':'fixture', 'status':'processingPrompt', 'queued':1}],
                       [{'identifier':'fixture', 'status':'idle', 'queued':1}],
                       [{'identifier':'fixture', 'status':'idle'}],
                       [{'identifier':'fixture', 'status':'other', 'queued':0}],
                       [{'identifier':'fixture', 'status':'idle', 'queued':False}],
                       [dict(identifier='fixture', status='idle', queued=0)]*2, None):
            with self.subTest(states=states):
                self.models.adapter.call.return_value = states
                self.assertEqual(reconcile_idle_inference(self.config, self.models), 0)
                self.assertTrue(record.path.exists())
        self.models.adapter.call.side_effect = RuntimeError('Transport failed')
        self.assertEqual(reconcile_idle_inference(self.config, self.models), 0)
        self.assertTrue(record.path.exists())

    def test_ownership_server_and_lock_boundaries_are_preserved(self):
        record = self.record(endpoint='http://another.example:1234/v1')
        self.assertEqual(reconcile_idle_inference(self.config, self.models), 0)
        self.models.adapter.call.assert_not_called()
        record.record.update(endpoint=self.config.endpoint, phase='active')
        record._save()
        self.assertEqual(reconcile_idle_inference(self.config, self.models), 0)
        self.models.adapter.call.assert_not_called()
        record.unknown('fixture')
        with model_access(self.config.state_dir, inference_recovery=True):
            self.assertEqual(reconcile_idle_inference(self.config, self.models), 0)
        self.models.adapter.call.assert_not_called()
        self.assertTrue(record.path.exists())

    def test_damaged_record_is_not_cleared(self):
        record = self.record()
        record.path.write_text('{invalid')
        self.assertEqual(reconcile_idle_inference(self.config, self.models), 0)
        self.assertTrue(record.path.exists())
        self.models.adapter.call.assert_not_called()
