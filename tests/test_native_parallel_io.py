"""Controlled I/O establishes native overlap, barriers and cancellation semantics."""
import json
import os
from pathlib import Path
import signal
import threading
import time
import unittest

from local_harness.thread_settings import thread_defaults
import test_tool_discovery as discovery


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'set QODE_TEST_DEEPSEEK=1 for native checks')
class NativeParallelIOTests(unittest.TestCase):
    def setUp(self):
        self.observations = {}
        self.fixture = discovery.NativeToolDiscoveryTests('test_required_instructions_remain_and_reference_bodies_load_only_when_read')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.base = self.fixture.config.endpoint.removesuffix('/v1')
        self.fixture.extra_patch = [{'id': 'web', 'config': {'fetchProvider': 'qode-fixture-parallel'}},
            {'insert': [{'id': 'fixture-parallel-io',
                'name': str(Path(__file__).parent / 'fixtures/parallel_io.mjs'), 'config': {'origin': self.base}}]}]

    def fetch(self, path):
        return ('web_fetch', {'url': self.base + path})

    @staticmethod
    def respond(handler, text):
        try:
            handler.send_response(200)
            handler.send_header('Content-Type', 'text/plain')
            handler.end_headers()
            handler.wfile.write(text.encode())
        except (BrokenPipeError, ConnectionResetError):
            pass
        return True

    def test_native_parallel_pool_is_bounded_and_commits_results_in_model_order(self):
        lock = threading.Lock()
        ready, release = threading.Event(), threading.Event()
        starts, completions, peak = [], [], [0]
        active = [0]
        before_release = []
        def handle(handler):
            index = int(handler.path.rsplit('/', 1)[1])
            with lock:
                starts.append(index); active[0] += 1
                peak[0] = max(peak[0], active[0])
                if len(starts) == 10: ready.set()
            release.wait(5)
            time.sleep((11 - index) * .003)
            with lock:
                active[0] -= 1; completions.append(index)
            return self.respond(handler, 'CONTROLLED_PARALLEL_RESULT_' + str(index))
        def unblock():
            if ready.wait(10):
                time.sleep(.15)
                with lock: before_release.append(len(starts))
            release.set()
        self.fixture.retrieval_handler = handle
        self.fixture.responses = [[self.fetch('/parallel/' + str(index)) for index in range(12)]]
        worker = threading.Thread(target=unblock); worker.start()
        try:
            self.fixture.run_turn()
        finally:
            release.set(); worker.join(11)
        self.assertEqual(before_release, [10])
        self.assertEqual(peak[0], 10)
        self.assertEqual(len(starts), 12)
        self.assertNotEqual(completions, list(range(12)))
        results = [message for message in self.fixture.requests[1]['messages'] if message['role'] == 'tool']
        self.assertEqual([result['tool_call_id'] for result in results], ['call_1_' + str(index) for index in range(12)])
        self.assertEqual(len(self.fixture.requests), 2)
        self.observations = {'peak_in_flight': peak[0], 'before_release': before_release[0],
                             'started': len(starts), 'completion_order': completions,
                             'model_order_preserved': True, 'provider_requests': len(self.fixture.requests)}

    def test_native_write_and_shell_calls_form_barriers_between_safe_fetches(self):
        barriers = {}
        for tool in ('write', 'bash'):
            with self.subTest(tool=tool):
                target = self.fixture.root / (tool + '-barrier.txt')
                observed = []
                def handle(handler):
                    observed.append((handler.path, target.exists()))
                    if handler.path.endswith('/before'):
                        time.sleep(.15)
                        observed.append(('before-completed', target.exists()))
                    return self.respond(handler, 'CONTROLLED_BARRIER_RESULT')
                self.fixture.retrieval_handler = handle
                action = ('write', {'file_path': str(target), 'content': 'BARRIER_WRITE'}) if tool == 'write' else (
                    'bash', {'command': "printf BARRIER_WRITE > bash-barrier.txt", 'description': 'Controlled exclusive command'})
                self.fixture.responses = [[self.fetch('/' + tool + '/before'), action, self.fetch('/' + tool + '/after')]]
                self.fixture.run_turn(settings={**thread_defaults(self.fixture.config), 'tool_loading': 'eager'})
                self.assertEqual(observed, [('/' + tool + '/before', False), ('before-completed', False), ('/' + tool + '/after', True)])
                self.assertEqual(target.read_text(), 'BARRIER_WRITE')
                barriers[tool] = observed
        self.observations = {'barriers': barriers}

    def test_cancel_stops_pool_replenishment_and_resume_has_balanced_tool_history(self):
        ready, release = threading.Event(), threading.Event()
        lock = threading.Lock()
        started = []
        interrupted = []
        def handle(handler):
            with lock:
                started.append(handler.path)
                if len(started) == 10: ready.set()
            release.wait(8)
            return self.respond(handler, 'CANCELLED_FIXTURE_RESULT')
        def interrupt():
            if ready.wait(10):
                interrupted.append(time.monotonic())
                os.kill(os.getpid(), signal.SIGINT)
        self.fixture.retrieval_handler = handle
        self.fixture.responses = [[self.fetch('/cancel/' + str(index)) for index in range(12)]]
        worker = threading.Thread(target=interrupt); worker.start()
        try:
            session = self.fixture.run_turn(expected_code=130)
            self.assertEqual(len(interrupted), 1)
            interrupt_seconds = time.monotonic() - interrupted[0]
            self.assertLess(interrupt_seconds, 5)
            self.assertEqual(len(started), 10)
            self.assertEqual(len(self.fixture.requests), 1)
        finally:
            release.set(); worker.join(11)
        self.fixture.retrieval_handler = None
        self.fixture.run_turn(session, prompt='Continue after the controlled interruption.')
        resumed = self.fixture.requests[-1]['messages']
        calls = [call['id'] for message in resumed for call in message.get('tool_calls', [])]
        results = [message['tool_call_id'] for message in resumed if message['role'] == 'tool']
        self.assertEqual(calls, results)
        self.assertEqual(len(results), 12)
        tool_results = [message for message in resumed if message['role'] == 'tool']
        for message in tool_results[-2:]:
            self.assertRegex(message['content'], r'aborted before dispatch|interrupted before.*recorded it as started')
        self.assertNotIn('CANCELLED_FIXTURE_RESULT', json.dumps(resumed))
        self.observations = {'started_before_cancel': len(started), 'unstarted': 2,
                             'interrupt_to_cleanup_seconds': round(interrupt_seconds, 3),
                             'balanced_call_result_pairs_after_resume': len(results),
                             'uncertain_started_results': sum('outcome is unknown' in message['content'] for message in tool_results)}
