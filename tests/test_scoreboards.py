"""Deterministic scoreboard projection checks; no network or model runtime."""

import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.deepseek_launch import launch, launch_patch
from local_harness.executables import linux_node
from test_deepseek import fixture_manager
import test_tool_discovery as discovery_fixture


ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=20261108'
PROMPT = 'Fetch ' + SOURCE + ', then reply DISCOVERY_DONE.'


class ScoreboardProjectionTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node is unavailable')
    def test_complete_scoreboard_and_fail_closed_projection(self):
        result = subprocess.run(
            ['node', str(ROOT / 'tests/test_scoreboards.mjs')],
            cwd=ROOT, text=True, capture_output=True, timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('scoreboard projection checks passed', result.stdout)


def overlay(root, baseline, mode):
    def apply(*args, **kwargs):
        entries = launch_patch(*args, **kwargs)
        if baseline:
            original = ROOT / 'scripts/deepseek_runtime/retrieval-policy'
            target = root / 'baseline'
            target.mkdir(exist_ok=True)
            code = (original / 'index.mjs').read_text()
            for line in ["import {applyScoreboardProjection} from './scoreboards.mjs';\n",
                         '  applyScoreboardProjection(ctx, local);\n']:
                assert code.count(line) == 1
                code = code.replace(line, '')
            (target / 'index.mjs').write_text(code)
            for name in ('policy.mjs', 'web-images.mjs', 'scoreboards.mjs', 'scoreboard-sources.mjs', 'web-focus.mjs'):
                shutil.copy(original / name, target / name)
            for entry in entries:
                for plugin in entry.get('insert', []):
                    if plugin['id'] == 'qode-retrieval-policy':
                        plugin['name'] = str(target / 'index.mjs')
        return entries + [
            {'id': 'web', 'config': {'fetchProvider': 'qode-fixture-scoreboards'}},
            {'insert': [{'id': 'fixture-scoreboards', 'name': str(ROOT / 'tests/fixtures/scoreboards.mjs'),
                         'config': {'root': str(root), 'body': str(root / 'scoreboard-body.json'),
                                    'mode': mode, 'url': SOURCE}}]}]
    return apply


def web_worker(config_path, port, baseline, mode):
    config = RuntimeConfig.from_env(config_path)
    with patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(config)), \
            patch('local_harness.deepseek_launch.launch_patch',
                  side_effect=overlay(Path(config_path).parent, baseline, mode)):
        return launch(config, web=True, port=int(port), no_open=True)


def run_web(fixture, baseline, mode):
    from local_harness.browser import executable, runtime_directory
    from measure_efficiency import browser_driver
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = {**os.environ, 'PYTHONPATH': str(ROOT / 'tests') + os.pathsep + str(ROOT)}
    with (fixture.root / 'web.log').open('w') as log:
        process = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), '--worker',
             str(fixture.root / 'config.json'), str(port), str(int(baseline)), mode],
            env=env, cwd=fixture.root, stdout=log, stderr=log,
        )
        try:
            deadline = time.monotonic() + 30
            url = None
            while time.monotonic() < deadline and process.poll() is None:
                found = re.search(r'http://127.0.0.1:\d+/\?token=\S+', (fixture.root / 'web.log').read_text())
                if found:
                    url = found.group(0)
                    break
                time.sleep(.1)
            if url is None:
                raise RuntimeError('Private scoreboard web fixture did not start')
            options = {'url': url, 'package': str(runtime_directory() / 'package.json'),
                       'executable': executable(), 'profile': str(fixture.root / 'viewer'),
                       'workspace': str(fixture.root), 'prompt': PROMPT}
            result = browser_driver([linux_node(), str(ROOT / 'tests/measure_efficiency_ui.mjs')], options)
            if result.returncode:
                raise RuntimeError('Private scoreboard web fixture failed: ' + result.stderr[-1500:])
        finally:
            process.send_signal(signal.SIGTERM)
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise RuntimeError('Private scoreboard web fixture failed graceful shutdown')


def source_body():
    explicit = os.environ.get('QODE_SCOREBOARD_SOURCE')
    if explicit:
        return Path(explicit).read_text()
    result = subprocess.run([linux_node(), str(ROOT / 'tests/test_scoreboards.mjs'), '--emit-fixture'],
                            text=True, capture_output=True, check=True, timeout=20)
    document = json.loads(result.stdout.splitlines()[-1])
    # Match the reviewed source's size with explicit synthetic metadata padding.
    document['fixturePadding'] = ''
    document['fixturePadding'] = 'x' * (167749 - len(json.dumps(document, separators=(',', ':'))))
    return json.dumps(document, separators=(',', ':'))


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
class NativeScoreboardProjectionTests(unittest.TestCase):
    def trial(self, surface, baseline=False, mode='valid'):
        fixture = discovery_fixture.NativeToolDiscoveryTests('runTest')
        fixture.setUp()
        try:
            body = source_body()
            if mode == 'malformed':
                body = body[:100000]
            (fixture.root / 'scoreboard-body.json').write_text(body)
            fixture.responses = [[('web_fetch', {'url': SOURCE})]]
            if surface == 'web':
                run_web(fixture, baseline, mode)
            else:
                with patch('test_tool_discovery.launch_patch', side_effect=overlay(fixture.root, baseline, mode)):
                    fixture.run_turn(prompt=PROMPT)
            self.assertEqual(len(fixture.requests), 2)
            text = next(message['content'] for message in fixture.requests[-1]['messages'] if message['role'] == 'tool')
            canonical = rows(fixture.root / 'scoreboard-canonical.jsonl')
            decisions = rows(fixture.root / 'scoreboard-decisions.jsonl')
            fetches = rows(fixture.root / 'scoreboard-fetches.jsonl')
            if mode == 'denied':
                self.assertFalse(fetches)
                self.assertIn('SCOREBOARD_NATIVE_GUARD_DENIED', text)
                self.assertNotIn('[NBA scoreboard index:', text)
                return
            self.assertEqual(len(canonical), 1)
            self.assertEqual(canonical[0]['value']['body']['content'], body)
            self.assertEqual(canonical[0]['value']['truncated'], mode == 'truncated')
            self.assertNotIn('[NBA scoreboard index:', json.dumps(canonical[0]['content']))
            self.assertEqual(len(decisions), 1)
            if mode in ('truncated', 'malformed'):
                self.assertNotIn('[NBA scoreboard index:', text)
            full_spills = []
            paths = {Path(match) for match in re.findall(r'Full formatted result stored at: (.*?)\. ', text)}
            for path in paths:
                self.assertTrue(path.is_absolute())
                self.assertTrue(path.parent.parent.name.startswith('dsh-spill-'))
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                full = path.read_text()
                full_spills.append(full)
                # Nested native spills can reference an earlier full spill.
                for nested in re.findall(r'Full formatted result stored at: (.*?)\. ', full):
                    nested_path = Path(nested)
                    if nested_path not in paths:
                        self.assertEqual(nested_path.parent, path.parent)
                        full_spills.append(nested_path.read_text())
                        self.addCleanup(nested_path.unlink, missing_ok=True)
                self.addCleanup(path.unlink, missing_ok=True)
            if mode == 'valid':
                self.assertEqual(len(body), 167749)
                self.assertTrue(any(body in full for full in full_spills), 'Complete source retained in native full spill')
            def normalize(value):
                encoded = json.dumps(value, sort_keys=True)
                encoded = re.sub(r'/[^"\s]*dsh-spill-[^"\s]*?/session-[^/"\s]+/[^"\s]+?\.txt',
                                 'FULL_SPILL_LOCATOR', encoded)
                return json.loads(encoded)
            return {'text': text, 'value': canonical[0]['value'], 'canonical': canonical[0]['content'],
                    'model_text': normalize(text),
                    'blocks': normalize(decisions[0]['content']),
                    'spills': sorted(normalize(full_spills)), 'tools': fixture.requests[0]['tools']}
        finally:
            fixture.doCleanups()

    def compare(self, surface):
        before, after = self.trial(surface, True), self.trial(surface)
        self.assertTrue(before['value'] == after['value'], 'Canonical fetched value changed')
        self.assertTrue(before['canonical'] == after['canonical'], 'Original formatted source changed')
        self.assertTrue(before['spills'] == after['spills'], 'Full native spill contents changed')
        self.assertEqual(before['tools'], after['tools'])
        marker = '[NBA scoreboard index:'
        self.assertNotIn(marker, before['model_text'])
        self.assertIn(marker, after['model_text'])
        prefix, index = after['model_text'].split(marker, 1)
        self.assertTrue(prefix.startswith(before['model_text']), 'Original model-visible preview changed')
        self.assertFalse(prefix[len(before['model_text']):].strip('\n'), 'Only a separator may precede the index')
        index = marker + index
        self.assertLessEqual(len(index), 4096)
        extracted = [json.loads(line) for line in index.splitlines() if line.startswith('{')]
        source = json.loads(after['value']['body']['content'])
        self.assertEqual(len(extracted), 7)
        self.assertEqual([row['eventId'] for row in extracted], [event['id'] for event in source['events']])
        for row, event in zip(extracted, source['events']):
            competition = event['competitions'][0]
            self.assertEqual(row['date'], event['date'])
            self.assertEqual(row['date'], competition['date'])
            self.assertEqual(row.get('competitionId', row['eventId']), competition['id'])
            self.assertEqual(row['status'], {key: event['status']['type'][key]
                                            for key in ('name', 'state', 'completed', 'detail')})
            self.assertEqual([(team['id'], team['homeAway'], team['name'], team['score']) for team in row['competitors']],
                             [(team['id'], team['homeAway'], team['team']['displayName'], team['score'])
                              for team in competition['competitors']])
        self.assertIn('Requested date (URL dates query): 2026-11-08', index)

    def test_headless_complete_source_preview_and_spill_preserved(self):
        self.compare('terminal')

    def test_headless_noneligible_and_native_guard_denial(self):
        for mode in ('malformed', 'truncated', 'denied'):
            with self.subTest(mode=mode):
                self.trial('terminal', mode=mode)

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated Chrome fixture')
    def test_web_complete_source_preview_and_spill_preserved(self):
        self.compare('web')

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated Chrome fixture')
    def test_web_noneligible_and_native_guard_denial(self):
        for mode in ('malformed', 'truncated', 'denied'):
            with self.subTest(mode=mode):
                self.trial('web', mode=mode)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--worker':
        raise SystemExit(web_worker(sys.argv[2], sys.argv[3], sys.argv[4] == '1', sys.argv[5]))
    unittest.main()
