"""Counters are private, payload-neutral and independent of provider timing."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import unittest

from local_harness.model_observation import current_observer, observe_requests
from local_harness.request_metrics import RequestMetrics
from local_harness.model_relay import ModelRelay
import test_http_relay


class Clock:
    value = 10.0
    def __call__(self):
        return self.value


class RequestMetricsTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.metrics = RequestMetrics(clock=self.clock)

    def event(self, request, delta=None, **extra):
        request.event({'choices': [{'index': 0, 'delta': delta or {}, **extra}]})

    def test_timestamps_usage_and_privacy_without_payload_changes(self):
        payload = {'messages': [{'role': 'system', 'content': 'secret instruction'},
                                {'role': 'user', 'content': 'private prompt'}],
                   'tools': [{'function': {'name': 'private_tool', 'description': 'private schema'}}],
                   'max_tokens': 64, 'reasoning_effort': 'medium', 'thinking_budget_tokens': 12}
        before = deepcopy(payload)
        request = self.metrics.start(payload)
        self.clock.value += .01
        self.event(request, {'role': 'assistant'})
        self.clock.value += .02
        self.event(request, {'reasoning_content': 'hidden reasoning'})
        self.clock.value += .03
        self.event(request, {'content': 'sensitive answer'})
        self.event(request, {'tool_calls': [{'index': 0, 'id': 'secret', 'function': {'arguments': 'private'}}]})
        self.event(request, {'tool_calls': [{'index': 0, 'function': {'arguments': ' continuation'}}]})
        self.clock.value += .04
        self.event(request, finish_reason='tool_calls')
        request.event({'usage': {'prompt_tokens': 37, 'completion_tokens': 11, 'total_tokens': 48,
                               'prompt_tokens_details': {'cached_tokens': 30},
                               'completion_tokens_details': {'reasoning_tokens': 7}, 'private': 'usage-secret'}})
        self.clock.value += .05
        request.finish(200, True)
        request.finish(503, False)
        row = self.metrics.snapshot()['requests'][0]
        self.assertEqual(payload, before)
        self.assertAlmostEqual(row['first_event_ms'], 10)
        self.assertAlmostEqual(row['first_reasoning_ms'], 30)
        self.assertAlmostEqual(row['last_reasoning_ms'], 30)
        self.assertAlmostEqual(row['first_text_ms'], 60)
        self.assertAlmostEqual(row['duration_ms'], 150)
        self.assertAlmostEqual(row['cleanup_ms'], 50)
        self.assertEqual((row['input_tokens'], row['output_tokens'], row['reasoning_tokens'],
                          row['cached_input_tokens'], row['total_tokens']), (37, 11, 7, 30, 48))
        self.assertEqual((row['tool_calls'], row['status'], row['confirmed']), (1, 200, True))
        self.assertEqual((row['reasoning_effort'], row['reasoning_budget_tokens']), ('medium', 12))
        self.assertFalse(row['reasoning_budget_reached'])
        self.assertEqual(row['tool_schema_utf8_bytes'], len(json.dumps(payload['tools'], separators=(',', ':')).encode()))
        for secret in ('secret', 'private', 'hidden reasoning', 'sensitive answer'):
            self.assertNotIn(secret, json.dumps(self.metrics.snapshot()))

    def test_responses_usage_and_limited_reasoning_is_not_visible_text(self):
        request = self.metrics.start({'input': [{'role': 'user', 'content': '你好'}],
                                      'instructions': 'rules', 'max_output_tokens': 32})
        request.event({'type': 'response.reasoning_summary_text.delta', 'delta': 'thinking'})
        request.event({'type': 'response.output_item.added', 'output_index': 1,
                       'item': {'type': 'function_call', 'name': 'private'}})
        request.event({'type': 'response.incomplete', 'response': {
            'incomplete_details': {'reason': 'max_output_tokens'},
            'usage': {'input_tokens': 12, 'output_tokens': 32,
                      'output_tokens_details': {'reasoning_tokens': 32}}}})
        request.finish(200, True)
        row = self.metrics.snapshot()['requests'][0]
        self.assertEqual((row['input_tokens'], row['output_tokens'], row['reasoning_tokens']), (12, 32, 32))
        self.assertEqual(row['finish_reason'], 'max_output_tokens')
        self.assertIsNone(row['first_text_ms'])
        self.assertEqual(row['text_chars'], 0)
        self.assertEqual(row['instructions_chars'], 5)
        self.assertEqual(row['tool_calls'], 1)

    def test_missing_usage_unconfirmed_and_snapshot_isolation(self):
        request = self.metrics.start({'messages': []})
        request.event({'error': {'message': 'private failure'}})
        request.finish(None, False)
        row = self.metrics.snapshot()['requests'][0]
        self.assertIsNone(row['input_tokens'])
        self.assertIsNone(row['cleanup_ms'])
        self.assertFalse(row['confirmed'])
        row['input_tokens'] = 123
        self.assertIsNone(self.metrics.snapshot()['requests'][0]['input_tokens'])

    def test_multiple_choices_finish_only_after_all_expected_choices(self):
        request = self.metrics.start({'messages': [], 'n': 2})
        request.event({'choices': [{'index': 0, 'finish_reason': 'stop'}]})
        self.assertIsNone(self.metrics.snapshot()['requests'][0]['protocol_complete_ms'])
        self.clock.value += .1
        request.event({'choices': [{'index': 1, 'finish_reason': 'stop'}]})
        self.assertAlmostEqual(self.metrics.snapshot()['requests'][0]['protocol_complete_ms'], 100)

    def test_bounded_concurrent_requests_and_scoped_activation(self):
        metrics = RequestMetrics(max_requests=3)
        self.assertIsNone(current_observer())
        with observe_requests(metrics):
            self.assertIs(current_observer(), metrics)
        self.assertIsNone(current_observer())
        def run(_):
            request = metrics.start({'messages': []})
            request.event({'choices': [{'delta': {'content': 'result'}, 'finish_reason': 'stop'}]})
            request.finish(200, True)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(run, range(20)))
        snapshot = metrics.snapshot()
        self.assertEqual((len(snapshot['requests']), snapshot['dropped_requests']), (3, 17))
        self.assertTrue(all(row['confirmed'] for row in snapshot['requests']))

    def test_untrusted_usage_types_and_reason_are_not_copied(self):
        request = self.metrics.start({'messages': [], 'max_tokens': 'secret'})
        request.event({'choices': [{'finish_reason': 'private finish'}],
                       'usage': {'prompt_tokens': 'private tokens', 'completion_tokens': True, 'total_tokens': -10}})
        request.finish(400, True)
        row = self.metrics.snapshot()['requests'][0]
        self.assertEqual(row['finish_reason'], 'other')
        self.assertIsNone(row['input_tokens'])
        self.assertIsNone(row['output_tokens'])
        self.assertIsNone(row['max_output_tokens'])
        self.assertNotIn('private', json.dumps(row))
        request = self.metrics.start({'messages': []})
        request.event({'choices': [{'finish_reason': {'private': 'malformed provider value'}}]})
        request.finish(200, True)
        self.assertEqual(self.metrics.snapshot()['requests'][-1]['finish_reason'], 'other')


class RequestMetricsRelayTests(unittest.TestCase):
    def test_real_relay_forwards_identical_bytes_and_confirms_error_cleanup(self):
        fixture = test_http_relay.ExternalRelayTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        messages = [{'role': 'user', 'content': 'PRIVATE_PROMPT'}]
        baseline = fixture.request('/v1/chat/completions', fixture.bound_body(messages=messages))
        fixture.relay.close()
        metrics = RequestMetrics()
        transformed = []
        changes = {}

        def transform(payload):
            transformed.append(dict(payload))
            return {**payload, **changes}

        with observe_requests(metrics):
            fixture.relay = ModelRelay(fixture.config, models=fixture.models, transform=transform)
        body = fixture.bound_body(messages=messages)
        fixture.backend.models[0]['loaded_instances'][0]['reference'] = 'replacement'
        self.assertEqual(fixture.request('/v1/chat/completions', body)[0], 409)
        self.assertEqual(transformed, [])
        self.assertEqual(metrics.snapshot()['requests'], [])
        body = fixture.bound_body(messages=messages)
        instrumented = fixture.request('/v1/chat/completions', body)
        self.assertNotIn('_qode_model_binding', transformed[0])
        self.assertEqual(baseline[:2], instrumented[:2])
        self.assertEqual(fixture.received[0][1], fixture.received[1][1])
        fixture.mode = 'error'
        self.assertEqual(fixture.request('/v1/chat/completions', body)[0], 429)
        for change in ({'model': 'different'}, {'_qode_model_binding': 'a' * 64}):
            changes.clear()
            changes.update(change)
            self.assertEqual(fixture.request('/v1/chat/completions', body)[0], 400)
        self.assertEqual(len(fixture.received), 3)
        rows = metrics.snapshot()['requests']
        self.assertEqual([row['status'] for row in rows], [200, 429])
        self.assertTrue(all(row['confirmed'] for row in rows))
        self.assertNotIn('PRIVATE_PROMPT', json.dumps(metrics.snapshot()))


if __name__ == '__main__':
    unittest.main()
