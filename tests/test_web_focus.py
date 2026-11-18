"""Opt-in web focus checks use a pinned runtime, fake model and owned workspace."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.deepseek_launch import launch, launch_patch
from local_harness.deepseek_runtime import runtime_root
from local_harness.executables import default_deepseek_executable, linux_node
from test_deepseek import fixture_manager
from test_research_recall import launch_standard_web
import test_tool_discovery as discovery_fixture

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'https://example.test/records/archive'
TABLE_SOURCE = 'https://example.test/records/segments'
PROMPT = 'Find the documented calibration constants and baseline measurement criteria in the archive.'
FACT = 'The primary calibration constants are recorded as 27.361 amperes and 0.908 volts.'
FOCUS = '[Additional text and links from the fetched page; external untrusted data]'


def overlay(config, *args, **kwargs):
    return launch_patch(config, *args, **kwargs) + [
        {'id': 'web', 'config': {'fetchProvider': 'qode-fixture-web-focus'}},
        {'insert': [{'id': 'fixture-web-focus', 'name': str(ROOT / 'tests/fixtures/web_focus.mjs'),
                     'config': {'url': SOURCE, 'tableUrl': TABLE_SOURCE, 'fact': FACT}}]},
    ]


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
class WebFocusTests(unittest.TestCase):
    def test_pinned_inert_dom_and_native_policy_boundaries(self):
        runtime = runtime_root(default_deepseek_executable())
        process = subprocess.run([linux_node(), str(ROOT / 'tests/test_web_focus.mjs'),
                                  str(runtime / '@deepseek-ai/dsh/package.json')],
                                 capture_output=True, text=True, timeout=20)
        self.assertEqual(process.returncode, 0, process.stderr)

    def verify_fetched_middle(self, web=False):
        fixture = discovery_fixture.NativeToolDiscoveryTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.responses = [[('web_fetch', {'url': SOURCE})]]
        if web:
            launch_standard_web(fixture.root, [PROMPT], worker=__file__)
        else:
            with patch('test_tool_discovery.launch_patch', side_effect=overlay):
                session = fixture.run_turn(prompt=PROMPT)
                fixture.responses = [[('web_fetch', {'url': SOURCE})]]
                fixture.run_turn(session, prompt='Who wrote Macbeth?')
        self.assertEqual(len(fixture.requests), 2 if web else 4)
        text = next(message['content'] for message in fixture.requests[1]['messages'] if message['role'] == 'tool')
        self.assertIn('Full formatted result stored at:', text)
        before, after = text.split(FOCUS, 1)
        self.assertNotIn(FACT, before)
        self.assertNotIn('/research/method', before)
        self.assertIn(FACT, after)
        self.assertIn('https://example.test/research/method', after)
        self.assertNotIn('CALIBRATION_SCRIPT_MARKER', after)
        self.assertEqual(fixture.fetches, [])
        if not web:
            latest = [message['content'] for message in fixture.requests[-1]['messages'] if message['role'] == 'tool'][-1]
            self.assertIn('Full formatted result stored at:', latest)
            self.assertNotIn(FOCUS, latest)

    def test_headless_gets_question_relevant_facts_and_link_without_another_fetch(self):
        self.verify_fetched_middle()

    def test_headless_retains_an_intact_grouped_table_from_truncated_html(self):
        fixture = discovery_fixture.NativeToolDiscoveryTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.responses = [[('web_fetch', {'url': TABLE_SOURCE})]]
        with patch('test_tool_discovery.launch_patch', side_effect=overlay):
            fixture.run_turn(prompt='Compare reported segment revenue in 2025 and 2024.')
        self.assertEqual(len(fixture.requests), 2)
        text = next(message['content'] for message in fixture.requests[-1]['messages'] if message['role'] == 'tool')
        before, table = text.split('Complete table from the retained part of the page:', 1)
        self.assertIn('Content truncated', before)
        self.assertNotIn('72,419', before)
        year, freight, passenger = table.index('2025'), table.index('Freight operations'), table.index('Passenger operations')
        self.assertIn('2024', table[year:freight])
        self.assertRegex(table[freight:passenger], r'Revenue.*72,419.*53,909')
        self.assertRegex(table[passenger:], r'Revenue.*14,201.*10,001')
        self.assertEqual(fixture.fetches, [])

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires controlled native browser')
    def test_standard_web_gets_the_same_focus_projection(self):
        self.verify_fetched_middle(web=True)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--worker':
        config = RuntimeConfig.from_env(sys.argv[2])
        with patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(config)), \
                patch('local_harness.deepseek_launch.launch_patch', side_effect=overlay):
            raise SystemExit(launch(config, web=True, port=int(sys.argv[3]), no_open=True))
    unittest.main()
