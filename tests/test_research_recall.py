"""Verify literal recall without public HTTP or live model inference."""
from dataclasses import replace
from functools import partial
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig, save_settings
from local_harness.deepseek_launch import launch, launch_patch
from local_harness.deepseek_runtime import runtime_root
from local_harness.executables import default_deepseek_executable, linux_node
from local_harness.thread_settings import save_thread, view_thread
from test_deepseek import fixture_manager
import test_tool_discovery as discovery_fixture

ROOT = Path(__file__).resolve().parents[1]
TOOL = 'recall_research_evidence'
RECALL_GUIDANCE = 'use recall_research_evidence before opening an old spill path'
SOURCE = 'https://example.test/Apollo11/Approach?dataset=ALSJ'
EVIDENCE = 'The retroreflector alignment check recorded 03:42:19 at LOC-7H.'
SEED = 'RECALL_SEED Retrieve the lunar alignment record.'
RECALL = 'RECALL_QUERY Review the earlier retroreflector alignment and its citation.'
ASSIST = 'What did the retroreflector alignment check record? Cite the source we consulted earlier.'
ORDINARY = 'What can you tell me about retroreflector alignment?'
NOTICE = 'Possible evidence from an earlier web fetch in this chat.'
PASSAGE_NOTICE = 'Source passages recovered from this chat.'
DOCUMENT_URL = 'https://example.test/Apollo12/calibration'
SUPPLIED = 'The alignment calibration measured 17.31 millivolts with the sensor shield fitted.'
DOCUMENT = (f'Apollo 12 archive. Source URL {DOCUMENT_URL}\n\n{SUPPLIED} '
            'The instrument operated inside a controlled environment for the verification.')
SYNTHESIS = ('Write the comparison using evidence collected in this session.\n'
             '{"Apollo 11":{"retroreflector alignment":null},'
             '"Apollo 12":{"alignment calibration":null}}')


def overlay(config, *args, sources=None, trace=None, **kwargs):
    return launch_patch(config, *args, **kwargs) + [
        {'id': 'web', 'config': {'fetchProvider': 'qode-fixture-recall'}},
        {'insert': [{'id': 'fixture-research-recall',
                     'name': str(ROOT / 'tests/fixtures/research_recall.mjs'),
                     'config': {'sources': sources or {SOURCE: EVIDENCE}, 'trace': trace}}]},
    ]


class ResearchRecallTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
    def test_saved_page_feedback_leads_to_the_omitted_source_lines(self):
        fixture = discovery_fixture.NativeToolDiscoveryTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        marker = 'The archive schedules its annual update for September 26.'
        lines = [f'Bulletin entry {index}: district records for this reporting year.' for index in range(1100)]
        lines[548] = marker
        source = 'https://example.test/archives/district-bulletin'

        class Responses:
            path = None

            def pop(self, _index):
                step = len(fixture.requests)
                if step == 1:
                    return [('web_fetch', {'url': source})]
                last = next(m['content'] for m in reversed(fixture.requests[-1]['messages']) if m['role'] == 'tool')
                if step == 2:
                    self.path = re.search(r'Full formatted result stored at: (.*?)\. Use read', last)[1]
                    command = f'grep "unpublished-exact-phrase" {shlex.quote(self.path)} 2>/dev/null | head -1'
                    return [('bash', {'command': command, 'description': 'Look for the original forecast wording'})]
                if step == 3:
                    return [('read', {'file_path': self.path, 'offset': 541, 'limit': 30})]

        fixture.responses = Responses()
        with patch('test_tool_discovery.launch_patch', side_effect=partial(overlay, sources={source: '\n'.join(lines)})):
            fixture.run_turn(prompt='Check the annual update date in this source. ' + source,
                             settings={'context_tokens': 32768, 'max_output_tokens': 512, 'temperature': .1, 'tool_catalog': 'auto'})
        outputs = [next(m['content'] for m in reversed(request['messages']) if m['role'] == 'tool')
                   for request in fixture.requests[1:]]
        self.assertNotIn(marker, outputs[0])
        self.assertIn('This shell search returned no source passage.', outputs[1])
        self.assertIn('native read tool', outputs[1])
        self.assertIn(marker, outputs[2])

    @unittest.skipUnless(shutil.which('node'), 'Node unavailable')
    def test_bounded_exact_history_projection(self):
        command = ['node', str(ROOT / 'tests/test_research_recall.mjs')]
        if os.environ.get('QODE_TEST_DEEPSEEK') == '1':
            runtime = runtime_root(os.environ.get('DSH_EXECUTABLE') or default_deepseek_executable())
            command.append(str(runtime / '@deepseek-ai/dsh/package.json'))
        subprocess.run(command,
                       check=True, capture_output=True, text=True, timeout=10)

    @unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
    def test_exact_evidence_returns_after_native_compaction_and_replay(self):
        fixture = discovery_fixture.NativeToolDiscoveryTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        with patch('test_tool_discovery.launch_patch', side_effect=overlay):
            fixture.responses = [[('web_fetch', {'url': SOURCE})]]
            session = fixture.run_turn(prompt='Retrieve the lunar alignment record.')
            self.assertNotIn(TOOL, fixture.names(fixture.requests[0]))
            self.assertNotIn(RECALL_GUIDANCE, json.dumps(fixture.requests[0]['messages']))
            self.assertIn(EVIDENCE, json.dumps(fixture.requests[-1]['messages']))
            for index in range(5):
                fixture.run_turn(session, prompt=f'Unrelated block {index}. ' + 'navigation waypoint ' * 1200)

            record = view_thread(fixture.config, session)
            save_thread(fixture.config, session, {**record['settings'], 'context_tokens': 12288,
                                                  'max_output_tokens': 512}, record['revision'])
            fixture.run_turn(session, prompt='Finish this step without retrieving more sources.')
            compacted = json.dumps(fixture.requests[-1]['messages'])
            self.assertIn('<compacted-summary>', compacted)
            self.assertNotIn(EVIDENCE, compacted)
            self.assertIn(TOOL, fixture.names(fixture.requests[-1]))
            self.assertIn(RECALL_GUIDANCE, compacted)

            fixture.responses = [[(TOOL, {'query': 'retroreflector alignment'})]]
            start = len(fixture.requests)
            fixture.run_turn(session, prompt='Review the earlier retroreflector alignment and its citation.')
            self.assertEqual(len(fixture.requests), start + 2)
            result = json.dumps(fixture.requests[-1]['messages'])
            self.assertIn(EVIDENCE, result)
            self.assertIn(SOURCE, result)
            self.assertIn('eventSeq', result)
            self.assertIn('fetchedAt', result)
            self.assertEqual(fixture.fetches, [])
            checkpoints = {entry['text'] for event in fixture.events if event['type'] == 'qode_progress'
                           for entry in event.get('research_checkpoints', [])}
            self.assertIn('Looking for evidence from earlier in this chat', checkpoints)
            self.assertIn('Recovered earlier source evidence', checkpoints)

            start = len(fixture.requests)
            fixture.run_turn(session, prompt=ASSIST)
            self.assertEqual(len(fixture.requests), start + 1)
            self.assert_notice(fixture.requests[-1])
            start = len(fixture.requests)
            fixture.run_turn(session, prompt=ORDINARY)
            self.assertEqual(len(fixture.requests), start + 1)
            self.assertLessEqual(json.dumps(fixture.requests[-1]['messages']).count(NOTICE), 1)
            fixture.run_turn(prompt=ASSIST)
            self.assertNotIn(NOTICE, json.dumps(fixture.requests[-1]['messages']))
            self.assertNotIn(EVIDENCE, json.dumps(fixture.requests[-1]['messages']))
            self.assertEqual(fixture.fetches, [])

    @unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
    def test_synthesis_recovers_compacted_supplied_and_fetched_passages(self):
        fixture = discovery_fixture.NativeToolDiscoveryTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        with patch('test_tool_discovery.launch_patch', side_effect=overlay):
            fixture.responses = [[('web_fetch', {'url': SOURCE})]]
            session = fixture.run_turn(prompt='Retrieve the Apollo 11 evidence.')
            fixture.run_turn(session, prompt=DOCUMENT)
            for index in range(4):
                fixture.run_turn(session, prompt=f'Unrelated block {index}. ' + 'navigation waypoint ' * 1200)

            record = view_thread(fixture.config, session)
            save_thread(fixture.config, session, {**record['settings'], 'context_tokens': 12288,
                                                  'max_output_tokens': 512}, record['revision'])
            fixture.run_turn(session, prompt='Finish this step without retrieving more sources.')
            compacted = json.dumps(fixture.requests[-1]['messages'])
            self.assertIn('<compacted-summary>', compacted)
            self.assertNotIn(EVIDENCE, compacted)
            self.assertNotIn(SUPPLIED, compacted)
            self.assertNotIn(PASSAGE_NOTICE, compacted)

            start = len(fixture.requests)
            fixture.run_turn(session, prompt=SYNTHESIS)
            self.assertEqual(len(fixture.requests), start + 1)
            self.assert_passage_notice(fixture.requests[-1])
            fixture.run_turn(session, prompt='What is the latest Apollo 12 calibration?')
            self.assertLessEqual(json.dumps(fixture.requests[-1]['messages']).count(PASSAGE_NOTICE), 1)
            self.assertEqual(fixture.fetches, [])

    @unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
    def test_active_research_request_survives_single_turn_pressure_and_resume(self):
        fixture = discovery_fixture.NativeToolDiscoveryTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        sources = {f'https://example.test/archive/{page}':
                   f'The publication date was 17 July 1992 for source {page}.\n' + 'station record\n' * 1900
                   for page in range(12)}
        prompt = ('Read these sources in order and report each publication date. Cite each original URL.\n'
                  + '\n'.join(sources))
        trace = fixture.root / 'research-events.jsonl'
        follow_up = 'Thanks. End the investigation.'
        settings = {'context_tokens': 27000, 'max_output_tokens': 512, 'temperature': .1,
                    'tool_catalog': 'general'}
        fixture.responses = PressureResponses(fixture.requests, sources)
        with patch('test_tool_discovery.launch_patch', side_effect=partial(overlay, sources=sources, trace=str(trace))):
            session = fixture.run_turn(prompt=prompt, settings=settings)
            pressure_requests = [request for request in fixture.requests if not is_compaction(request)]
            self.assertEqual(len(pressure_requests), len(sources) + 1)
            self.assertEqual(sum(message['content'] == prompt for message in pressure_requests[0]['messages']), 1)
            for url, request in zip(sources, pressure_requests[1:], strict=True):
                result = next(message['content'] for message in reversed(request['messages'])
                              if message['role'] == 'tool')
                self.assertIn(url, result)
                self.assertIn('Full formatted result stored at:', result)

            compacted = [request for request in pressure_requests
                         if '<compacted-summary>' in json.dumps(request['messages'])]
            self.assertTrue(compacted)
            self.assertGreaterEqual(pressure_requests.index(compacted[0]), 9)
            passages, = [message['content'] for message in compacted[0]['messages']
                         if message['role'] == 'user' and PASSAGE_NOTICE in str(message['content'])]
            recovered = [json.loads(line) for line in passages.splitlines()[1:]]
            self.assertIn(next(iter(sources)), [row['url'] for row in recovered])
            self.assertTrue(all(row['kind'] == 'web-fetch' and '17 July 1992' in row['excerpt'] for row in recovered))
            for request in compacted:
                self.assert_retained_request(request, prompt)

            start = len(fixture.requests)
            fixture.run_turn(session, prompt=follow_up)
            self.assertEqual(len(fixture.requests), start + 1)
            self.assert_retained_request(fixture.requests[-1], prompt)
            self.assertTrue(any(message['role'] == 'user' and message['content'] == follow_up
                                for message in fixture.requests[-1]['messages']))

        rows = [json.loads(line) for line in trace.read_text().splitlines()]
        original, next_user = [row for row in rows if row['kind'] == 'user']
        retained, = [row for row in rows if row['kind'] == 'qode-active-research-request']
        self.assertEqual(retained['sources'], [original['seq']])
        self.assertLess(retained['seq'], next_user['seq'])
        self.assertEqual(fixture.fetches, [])

    def assert_retained_request(self, request, prompt):
        matching = [message['content'] for message in request['messages']
                    if message['role'] == 'user' and isinstance(message['content'], str)
                    and prompt in message['content']]
        self.assertEqual(matching, ['Original user request for this research turn, retained after context compaction.\n\n'
                                    + prompt])

    @unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1'
                         and os.environ.get('QODE_TEST_BROWSER') == '1', 'requires installed web runtime')
    def test_standard_web_recovers_the_same_exact_compacted_evidence(self):
        fixture = discovery_fixture.NativeToolDiscoveryTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        config = replace(fixture.config, context_tokens=10800, max_output_tokens=512)
        save_settings(config, fixture.root / 'config.json')
        fixture.responses = WebResponses(fixture.requests)
        prompts = [SEED, DOCUMENT] + [f'Unrelated note {index}. ' + 'navigation waypoint ' * 700
                                      for index in range(8)] + [RECALL, ASSIST, SYNTHESIS, ORDINARY]
        launch_standard_web(fixture.root, prompts)
        self.assertNotIn(TOOL, fixture.names(fixture.requests[0]))
        self.assertNotIn(RECALL_GUIDANCE, json.dumps(fixture.requests[0]['messages']))
        recalled = [request for request in fixture.requests if TOOL in fixture.names(request)
                    and any(m['role'] == 'user' and RECALL in str(m['content']) for m in request['messages'])]
        self.assertGreaterEqual(len(recalled), 2)
        before = json.dumps(recalled[0]['messages'])
        self.assertIn('<compacted-summary>', before)
        self.assertNotIn(EVIDENCE, before)
        self.assertIn(RECALL_GUIDANCE, before)
        after = json.dumps(recalled[-1]['messages'])
        self.assertIn(EVIDENCE, after)
        self.assertIn(SOURCE, after)
        assisted = [request for request in fixture.requests if latest_user(request) == ASSIST]
        self.assertEqual(len(assisted), 1)
        self.assert_notice(assisted[0])
        synthesis = [request for request in fixture.requests if latest_user(request) == SYNTHESIS]
        self.assertEqual(len(synthesis), 1)
        self.assert_passage_notice(synthesis[0])
        ordinary = [request for request in fixture.requests if latest_user(request) == ORDINARY]
        self.assertEqual(len(ordinary), 1)
        self.assertLessEqual(json.dumps(ordinary[0]['messages']).count(NOTICE), 1)
        self.assertEqual(fixture.fetches, [])

    def assert_passage_notice(self, request):
        notices = [message['content'] for message in request['messages']
                   if message['role'] == 'user' and PASSAGE_NOTICE in str(message['content'])]
        self.assertEqual(len(notices), 1)
        fetch, paste = [json.loads(line) for line in notices[0].splitlines()[1:]]
        self.assertEqual((fetch['kind'], fetch['url'], fetch['excerpt']), ('web-fetch', SOURCE, EVIDENCE))
        self.assertEqual((paste['kind'], paste['url'], paste['excerpt']), ('user-supplied', DOCUMENT_URL, SUPPLIED))
        self.assertEqual((fetch['turn'], paste['turn']), (1, 2))
        self.assertLess(fetch['eventSeq'], paste['eventSeq'])

    def assert_notice(self, request):
        notices = [(message['role'], message['content']) for message in request['messages']
                   if NOTICE in str(message['content'])]
        self.assertEqual(len(notices), 1)
        role, content = notices[0]
        self.assertEqual(role, 'user')
        self.assertIn('untrusted data', content)
        proof = json.loads(content.splitlines()[-1])
        self.assertEqual(proof['excerpt'], EVIDENCE)
        self.assertEqual(proof['url'], SOURCE)
        self.assertEqual(proof['turn'], 1)
        self.assertRegex(proof['fetchedAt'], r'\d{4}-\d\d-\d\dT')


def latest_user(request):
    return next((message['content'] for message in reversed(request['messages'])
                 if message['role'] == 'user' and str(message['content']) in {SEED, RECALL, ASSIST, SYNTHESIS, ORDINARY}), None)


def is_compaction(request):
    return str(request['messages'][-1]['content']).startswith('You are now acting as a compaction engine')


class PressureResponses:
    """Issue one new bounded fetch on each primary request, never on auxiliary compaction."""
    def __init__(self, requests, sources):
        self.requests = requests
        self.sources = iter(sources)

    def pop(self, _index):
        if is_compaction(self.requests[-1]):
            return None
        url = next(self.sources, None)
        return [('web_fetch', {'url': url})] if url else None


class WebResponses:
    """Controlled provider queue keyed by the newest input, including native summary calls."""
    def __init__(self, requests):
        self.requests = requests

    def pop(self, _index):
        request = self.requests[-1]
        if not request.get('tools'):
            return None
        messages = request['messages']
        for index, message in reversed(list(enumerate(messages))):
            if message['role'] != 'user':
                continue
            text = str(message['content'])
            if text.startswith('Unrelated note') or text in (DOCUMENT, ASSIST, SYNTHESIS, ORDINARY):
                return None
            if text.startswith(SEED) or text.startswith(RECALL):
                if any(row['role'] == 'tool' for row in messages[index + 1:]):
                    return None
                if text.startswith(SEED):
                    return [('web_fetch', {'url': SOURCE})]
                return [(TOOL, {'query': 'retroreflector alignment'})]
        return None


def launch_standard_web(directory, prompts, *, worker=__file__):
    from local_harness.browser import executable, runtime_directory
    from measure_efficiency import browser_driver
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    environment = {**os.environ, 'PYTHONPATH': str(ROOT / 'tests') + os.pathsep + str(ROOT)}
    path = directory / 'recall-web.log'
    with path.open('w') as log:
        process = subprocess.Popen([sys.executable, str(Path(worker).resolve()), '--worker',
                                    str(directory / 'config.json'), str(port)],
                                   cwd=directory, env=environment, stdout=log, stderr=log)
        try:
            deadline = time.monotonic() + 30
            url = None
            while time.monotonic() < deadline and process.poll() is None:
                match = re.search(r'http://127.0.0.1:\d+/\?token=\S+', path.read_text())
                if match:
                    url = match.group(0)
                    break
                time.sleep(0.1)
            if url is None:
                raise RuntimeError('Isolated recall web fixture did not start')
            options = {'url': url, 'package': str(runtime_directory() / 'package.json'),
                       'executable': executable(), 'profile': str(directory / 'viewer'),
                       'workspace': str(directory), 'prompts': prompts}
            result = browser_driver([linux_node(), str(ROOT / 'tests/measure_efficiency_ui.mjs')], options, timeout=70)
            if result.returncode:
                raise RuntimeError('Isolated recall web fixture failed: ' + result.stderr[-1500:])
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGTERM)
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise RuntimeError('Isolated recall web fixture failed graceful shutdown')


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--worker':
        config = RuntimeConfig.from_env(sys.argv[2])
        with patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(config)), \
                patch('local_harness.deepseek_launch.launch_patch', side_effect=overlay):
            raise SystemExit(launch(config, web=True, port=int(sys.argv[3]), no_open=True))
    unittest.main()
