"""Copied-adapter admission experiments; private providers and no installed edits."""
import json
import os
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

from local_harness.deepseek_launch import launch_patch
from local_harness.token_counter import TokenCounterRelay
from payload_adapter import copy_payload_adapter
from test_token_counter import CounterAdapter
import test_tool_discovery as discovery
import measure_efficiency
import test_terminal_permissions as permissions
from local_harness.config import RuntimeConfig
from local_harness.state import prepare_state_directory


def configure_counter(rows, counter, settings=None):
    for row in rows:
        for entry in row.get('insert', []):
            if entry['id'] == 'qode-thread-settings':
                entry['config']['tokenCounter'] = {'endpoint': counter.endpoint, 'token': counter.token}
                if settings:
                    entry['config']['defaults'] = settings
                    entry['config']['initialSettings'] = settings
    return rows


def web_worker(config_path, port, enabled, destination):
    config = RuntimeConfig.from_env(config_path)
    prepare_state_directory(config.state_dir)
    counter = TokenCounterRelay(config, adapter=CounterAdapter())
    fixture_path = Path(config.state_dir) / 'counter-fixture.json'
    fixture = json.loads(fixture_path.read_text()) if fixture_path.exists() else {}
    counter.adapter.results = fixture.get('results', [])
    loader = copy_payload_adapter(config.executable, Path(config.state_dir) / 'adapter-copy')
    original = measure_efficiency.overlay
    def overlay(path):
        observe = original(path)
        return lambda *args, **kwargs: configure_counter(observe(*args, **kwargs), counter, fixture.get('settings'))
    try:
        with patch.object(measure_efficiency, 'overlay', side_effect=overlay), \
                patch.dict(os.environ, {'NODE_OPTIONS': '--import ' + loader}):
            return measure_efficiency.web_worker(config_path, port, enabled, destination)
    finally:
        path = Path(config.state_dir) / 'counted-wire.json'
        path.write_text(json.dumps(counter.adapter.wires)); path.chmod(0o600)
        counter.close()


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
class ExactAdmissionRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.fixture = discovery.NativeToolDiscoveryTests('runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        f = self.fixture
        f.metadata.touch()
        self.adapter = CounterAdapter()
        self.counter = TokenCounterRelay(f.config, adapter=self.adapter)
        self.addCleanup(self.counter.close)
        self.adapter_path = copy_payload_adapter(f.config.executable, f.root / 'adapter-copy')

    def overlay(self, *args, **kwargs):
        return configure_counter(launch_patch(*args, **kwargs), self.counter)

    def run_turn(self, *args, **kwargs):
        with patch.object(discovery, 'launch_patch', side_effect=self.overlay), \
                patch.dict(os.environ, {'NODE_OPTIONS': '--import ' + self.adapter_path}):
            return self.fixture.run_turn(*args, **kwargs)

    def test_final_payload_is_counted_without_rewriting_tools_or_history(self):
        f = self.fixture
        (f.root / 'evidence.txt').write_text('EXACT_EVIDENCE=31')
        f.responses = [[('read', {'file_path': str(f.root / 'evidence.txt')})]]
        session = self.run_turn(prompt='Read evidence then answer.')
        self.run_turn(session, prompt='Preserve that evidence on this follow-up.')
        self.assertEqual(len(self.adapter.wires), 3)
        self.assertEqual(self.adapter.wires, f.requests)
        self.assertIn('EXACT_EVIDENCE=31', json.dumps(f.requests[-1]))

    def test_exact_overflow_is_blocked_before_http_with_typed_failure(self):
        self.adapter.results = [{'status': 'counted', 'input_tokens': 20000,
            'model': 'fixture', 'context_tokens': 32768, 'template_sha256': 'a' * 64}]
        self.run_turn(settings={'context_tokens': 8192, 'max_output_tokens': 512, 'temperature': .1},
                      prompt='Short fixture with underestimated CJK count.', expected_code=1)
        self.assertEqual(self.fixture.requests, [])
        self.assertIn('QODE_CONTEXT_LIMIT', json.dumps(self.fixture.events) + str(self.fixture.errors))
        self.assertEqual(len(self.adapter.wires), 1)

    def test_exact_fit_avoids_heuristic_rejection_without_lowering_output_cap(self):
        f = self.fixture
        settings = {'context_tokens': 8192, 'max_output_tokens': 512, 'temperature': .1}
        prompt = 'Long prose fixture. ' + 'details ' * 4000
        f.run_turn(prompt=prompt, settings=settings, expected_code=1)
        self.assertEqual(f.requests, [])
        self.adapter.results = [{'status': 'counted', 'input_tokens': 6000,
            'model': 'fixture', 'context_tokens': 32768, 'template_sha256': 'a' * 64}]
        self.run_turn(prompt=prompt, settings=settings)
        self.assertEqual(len(f.requests), 1)
        self.assertEqual(f.requests[0]['max_tokens'], 512)
        self.assertEqual(self.adapter.wires, f.requests)

    def test_missing_adapter_hook_keeps_original_guard(self):
        with patch.object(discovery, 'launch_patch', side_effect=self.overlay):
            self.fixture.run_turn(prompt='Uncounted oversized prompt. ' + 'details ' * 4000,
                settings={'context_tokens': 8192, 'max_output_tokens': 512, 'temperature': .1}, expected_code=1)
        self.assertEqual(self.adapter.wires, [])
        self.assertEqual(self.fixture.requests, [])

    def test_unsupported_clamped_wire_falls_back_to_original_guard_before_http(self):
        f = self.fixture
        settings = {'context_tokens': 32768, 'max_output_tokens': 16384, 'temperature': .1}
        prompt = 'Clamped prose fixture. ' + 'details ' * 12000
        f.run_turn(prompt=prompt, settings=settings, expected_code=1)
        self.adapter.results = [{'status': 'unsupported', 'reason': 'UNVERIFIED_PROJECTION'}]
        self.run_turn(prompt=prompt, settings=settings, expected_code=1)
        self.assertEqual(f.requests, [])
        self.assertEqual(len(self.adapter.wires), 1)
        self.assertEqual(self.adapter.wires[0]['max_tokens'], 16384)
        self.assertIn('QODE_CONTEXT_LIMIT', json.dumps(f.events) + str(f.errors))

    def test_exact_fit_restores_configured_output_after_pi_estimate_clamp(self):
        f = self.fixture
        settings = {'context_tokens': 32768, 'max_output_tokens': 2048, 'temperature': .1}
        prompt = 'Output budget boundary. ' + 'details ' * 12400
        f.run_turn(prompt=prompt, settings=settings)
        baseline = f.requests[-1]
        self.assertEqual(baseline['max_tokens'], 1)
        self.adapter.results = [{'status': 'counted', 'input_tokens': 20000,
            'model': 'fixture', 'context_tokens': 32768, 'template_sha256': 'a' * 64}]
        self.run_turn(prompt=prompt, settings=settings)
        self.assertEqual(f.requests[-1]['max_tokens'], 2048)
        self.assertEqual(self.adapter.wires[-1], f.requests[-1])
        self.assertEqual(f.requests[-1], {**baseline, 'max_tokens': 2048})

    def test_native_compaction_rebuild_recounts_the_new_serialization(self):
        f = self.fixture
        session = self.run_turn(prompt='Keep MARKER_NATIVE. ' + 'details ' * 1500)
        for _ in range(2):
            self.run_turn(session, prompt='More existing context. ' + 'details ' * 1500)
        previous = len(f.requests)
        self.adapter.results = [lambda wire: {'status': 'counted', 'input_tokens': 50000,
            'model': wire['model'], 'context_tokens': 32768, 'template_sha256': 'a' * 64}]
        self.run_turn(session, prompt='What MARKER_NATIVE is retained?')
        self.assertGreater(len(f.requests), previous + 1)
        self.assertIn('<compacted-summary>', json.dumps(f.requests[-1]))
        self.assertEqual(self.adapter.wires[-1], f.requests[-1])
        self.assertNotEqual(self.adapter.wires[-2]['messages'], self.adapter.wires[-1]['messages'])
        self.assertGreater(len(self.adapter.wires), previous + 1)  # denied and rebuilt wire both counted

    def test_native_summary_restores_its_counted_output_cap_without_recursion(self):
        f = self.fixture
        settings = {'context_tokens': 32768, 'max_output_tokens': 2048, 'temperature': .1}
        session = self.run_turn(prompt='Earlier evidence. ' + 'details ' * 12400, settings=settings)
        for index in range(2):
            self.run_turn(session, prompt=f'Additional retained evidence {index}. ' + 'details ' * 1500,
                          settings=settings)
        def count(tokens):
            return {'status': 'counted', 'input_tokens': tokens, 'model': 'fixture',
                    'context_tokens': 32768, 'template_sha256': 'a' * 64}
        self.adapter.results = [count(50000), count(20000), count(100)]
        previous = len(f.requests)
        self.run_turn(session, prompt='Retain the earlier evidence.', settings=settings)
        self.assertEqual(len(f.requests), previous + 2)  # one summary and the rebuilt agent request
        summary, rebuilt = f.requests[-2:]
        self.assertEqual(summary['max_tokens'], 2048)
        # Native summaries omit temperature; the normal relay supplies its
        # configured default after admission. This does not change input tokens.
        self.assertNotIn('temperature', self.adapter.wires[-2])
        self.assertEqual(summary['temperature'], .1)
        self.assertEqual({**self.adapter.wires[-2], 'temperature': .1}, summary)
        self.assertEqual(self.adapter.wires[-1], rebuilt)
        self.assertIn('<compacted-summary>', json.dumps(rebuilt))

    def test_long_tool_trace_can_compact_completed_steps_with_native_pairing(self):
        f = self.fixture
        paths = []
        for index in range(3):
            path = f.root / f'trace-{index}.txt'
            path.write_text(f'TRACE_MARKER_{index}\n' + 'bounded evidence text\n' * 500)
            paths.append(path)
        f.responses = [[('read', {'file_path': str(path)})] for path in paths]
        def count(tokens):
            return {'status': 'counted', 'input_tokens': tokens, 'model': 'fixture',
                    'context_tokens': 32768, 'template_sha256': 'a' * 64}
        self.adapter.results = [count(100), count(100), count(100), count(12000)]
        self.run_turn(prompt='Read three files and retain the latest evidence.',
                      settings={'context_tokens': 8192, 'max_output_tokens': 512, 'temperature': .1})
        self.assertEqual(len(self.adapter.wires), 5)
        final = f.requests[-1]
        self.assertIn('[... tool result middle pruned ...]', json.dumps(final),
                      'Native pruning should reduce completed tool results before summarization.')
        self.assertLess(len(json.dumps(final)), len(json.dumps(self.adapter.wires[-2])))
        self.assertIn('TRACE_MARKER_2', json.dumps(final))
        self.assertEqual(final['max_tokens'], 512)
        calls = {call['id'] for message in final['messages'] for call in message.get('tool_calls', [])}
        results = {message['tool_call_id'] for message in final['messages'] if message['role'] == 'tool'}
        self.assertEqual(calls, results)
        self.assertTrue(calls)
        self.assertEqual(self.adapter.wires[-1], final)

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated Chrome')
    def test_standard_web_counts_same_final_wire(self):
        f = self.fixture
        (f.root / 'evidence.txt').write_text('WEB_COUNT_EVIDENCE=31')
        f.responses = [[('read', {'file_path': str(f.root / 'evidence.txt')})]]
        measure_efficiency.run_web(f, True, worker_script=Path(__file__).resolve())
        captured = json.loads((Path(f.config.state_dir) / 'counted-wire.json').read_text())
        self.assertEqual(len(captured), 2)
        self.assertEqual(captured, f.requests)
        self.assertIn('WEB_COUNT_EVIDENCE=31', json.dumps(f.requests[-1]))

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated Chrome')
    def test_standard_web_restores_exactly_admitted_output_cap(self):
        f = self.fixture
        state = Path(f.config.state_dir)
        prepare_state_directory(state)
        (state / 'counter-fixture.json').write_text(json.dumps({
            'settings': {'context_tokens': 32768, 'max_output_tokens': 2048, 'temperature': .1},
            'results': [{'status': 'counted', 'input_tokens': 20000,
                'model': 'fixture', 'context_tokens': 32768, 'template_sha256': 'a' * 64}]}))
        measure_efficiency.run_web(f, True, worker_script=Path(__file__).resolve(),
            prompt='Output budget boundary. ' + 'details ' * 12400 + 'Reply DISCOVERY_DONE.')
        captured = json.loads((state / 'counted-wire.json').read_text())
        self.assertEqual(len(f.requests), 1)
        self.assertEqual(f.requests[0]['max_tokens'], 2048)
        self.assertEqual(captured, f.requests)

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated Chrome')
    def test_standard_web_restores_summary_cap_without_recursive_compaction(self):
        f = self.fixture
        state = Path(f.config.state_dir)
        prepare_state_directory(state)
        def count(tokens):
            return {'status': 'counted', 'input_tokens': tokens, 'model': 'fixture',
                    'context_tokens': 32768, 'template_sha256': 'a' * 64}
        (state / 'counter-fixture.json').write_text(json.dumps({
            'settings': {'context_tokens': 32768, 'max_output_tokens': 2048, 'temperature': .1},
            'results': [count(20000)] * 3 + [count(50000), count(20000), count(100)]}))
        prompts = ['Earlier evidence. ' + 'details ' * 12400 + 'Reply DISCOVERY_DONE.']
        prompts += [f'Additional retained evidence {index}. ' + 'details ' * 1500
                    + 'Reply DISCOVERY_DONE.' for index in range(2)]
        prompts += ['Retain the earlier evidence. Reply DISCOVERY_DONE.']
        measure_efficiency.run_web(f, True, worker_script=Path(__file__).resolve(), prompts=prompts)
        captured = json.loads((state / 'counted-wire.json').read_text())
        self.assertEqual(len(f.requests), 5)
        summary, rebuilt = f.requests[-2:]
        self.assertEqual(summary['max_tokens'], 2048)
        self.assertNotIn('temperature', captured[-2])
        self.assertEqual({**captured[-2], 'temperature': .1}, summary)
        self.assertEqual(captured[-1], rebuilt)
        self.assertIn('<compacted-summary>', json.dumps(rebuilt))

    def test_unknown_projection_and_sdk_failure_keep_explicit_estimate_fallback(self):
        for status in ['unsupported', 'unavailable']:
            self.adapter.results = [{'status': status, 'reason': 'UNVERIFIED_PROJECTION'}]
            self.run_turn(prompt='Ordinary small fallback fixture.')
            self.assertEqual(self.adapter.wires[-1], self.fixture.requests[-1])
        self.assertEqual(self.adapter.wires, self.fixture.requests)


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
class ExactAdmissionPermissionTests(unittest.TestCase):
    def test_pending_approval_and_rejection_remain_native(self):
        f = permissions.NativeTerminalPermissionTests('runTest')
        f.setUp(); self.addCleanup(f.doCleanups)
        counter = TokenCounterRelay(f.config, adapter=CounterAdapter())
        self.addCleanup(counter.close)
        loader = copy_payload_adapter(f.config.executable, f.root / 'adapter-copy')
        records = f.root / 'pending-approval.jsonl'
        def overlay(*args, **kwargs):
            rows = configure_counter(launch_patch(*args, **kwargs), counter)
            return rows + [{'insert': [{'id': 'fixture-context-approval',
                'name': str(Path(__file__).parent / 'fixtures/context_approval.mjs'),
                'config': {'path': str(records)}}]}]
        target = f.workspace / 'denied.txt'
        f.responses = [f.write(target, escalate=True)]
        with patch('local_harness.deepseek_launch.launch_patch', side_effect=overlay), \
                patch.dict(os.environ, {'NODE_OPTIONS': '--import ' + loader}):
            session = f.run_turn(permission_preset='read-only', tool_loading='eager', outcome='rejected')
        self.assertFalse(target.exists())
        self.assertEqual(f.permissions(session)['current'], 'read-only')
        observations = [json.loads(line) for line in records.read_text().splitlines()]
        self.assertTrue(observations)
        for observation in observations:
            self.assertEqual(observation['result']['kind'], 'error')
            self.assertRegex(observation['result']['text'], 'idle|busy|in progress')
            self.assertEqual(observation['before'], observation['after'])
        self.assertEqual(counter.adapter.wires, f.requests)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--worker':
        raise SystemExit(web_worker(sys.argv[2], sys.argv[3], sys.argv[4] == '1', sys.argv[5]))
    unittest.main()
