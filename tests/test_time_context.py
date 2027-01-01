"""Shared clock integration, using private native sessions and fake providers."""
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import time
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.deepseek_launch import launch_patch, runtime_environment
from local_harness.deepseek_runtime import patch_runtime
from local_harness.executables import default_deepseek_executable, linux_node
from local_harness.model_catalog import HarnessModelCatalog
from test_deepseek import fixture_manager
import test_tool_discovery as discovery_fixture
from test_web_images import run_web


MANAGED_ROUTE = 'qode-load-' + '4' * 32
TEMPLATE = 'fixture Jinja'
SDK_PROMPT = {'type': 'jinja', 'jinjaPromptTemplate': {'template': TEMPLATE}}
TEMPLATE_HASH = sha256(TEMPLATE.encode()).hexdigest()
CLOCK_ENVELOPE = '<tool_response>\nHost clock snapshot:\n'


def readings(request):
    return [m['content'] for m in request['messages'] if m['role'] == 'user'
            and isinstance(m.get('content'), str)
            and m['content'].startswith('Time sampled while preparing turn ')]


class ClockCompositionTests(unittest.TestCase):
    def test_both_compositions_mount_native_clock_without_new_tools(self):
        config = RuntimeConfig(model='fixture')
        catalog = HarnessModelCatalog(config, fixture_manager(config).inventory(config.model))
        for web in (False, True):
            rows = launch_patch(config, 'http://127.0.0.1:123/v1', web=web, catalog=catalog)
            clock = [entry for row in rows for entry in row.get('insert', [])
                     if entry['id'] == 'qode-time-context']
            self.assertEqual(clock, [{'id': 'qode-time-context', 'name': '@deepseek-ai/dsh-time-context'}])
            self.assertFalse(any('permission' in row.get('id', '') for row in rows))
        environment = runtime_environment(Path('/private/home'), Path('/private/runtime'), '/usr/bin/node')
        self.assertEqual(environment['QODE_TIME_CONTEXT'], '1')
        self.assertEqual(environment['QODE_CLOCK_CONTEXT_MODEL'], '')

    def test_projection_requires_exact_template_and_managed_route(self):
        config = RuntimeConfig(model='fixture')
        manager = fixture_manager(config)
        loaded = manager.backend.models[0]['loaded_instances'][0]
        loaded.update(id=MANAGED_ROUTE, sdk_config={'promptTemplate': SDK_PROMPT})
        inventory = manager.inventory(config.model)
        snapshots = manager.adapter.call('snapshot')
        with patch('local_harness.model_catalog._CLOCK_CONTEXT_TEMPLATE_SHA256', TEMPLATE_HASH):
            catalog = HarnessModelCatalog(config, inventory)
            catalog.bind_clock_context(snapshots)
            self.assertEqual(catalog.clock_context_model, MANAGED_ROUTE)
            for variant in ([], snapshots * 2, [{'info': {'identifier': 'replaced'}, 'config': snapshots[0]['config']}],
                            [{**snapshots[0], 'config': {'promptTemplate': {'type': 'jinja'}}}]):
                with self.subTest(snapshots=variant):
                    catalog = HarnessModelCatalog(config, inventory)
                    catalog.bind_clock_context(variant)
                    self.assertIsNone(catalog.clock_context_model)
            loaded['id'] = 'externally-loadable-identifier'
            catalog = HarnessModelCatalog(config, manager.inventory(config.model))
            catalog.bind_clock_context(manager.adapter.call('snapshot'))
            self.assertIsNone(catalog.clock_context_model)


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
class NativeClockTests(unittest.TestCase):
    def test_native_clock_boundaries(self):
        root = patch_runtime(default_deepseek_executable(), apply=False)
        subprocess.run([linux_node(), str(Path(__file__).with_suffix('.mjs')),
                        str(root / '@deepseek-ai/dsh/package.json')],
                       capture_output=True, check=True, timeout=15)

    def test_terminal_refreshes_on_resume_without_changing_history_or_catalog(self):
        fixture = discovery_fixture.NativeToolDiscoveryTests('runTest')
        fixture.setUp()
        try:
            session = fixture.run_turn(prompt="What's today's date and time?")
            first = readings(fixture.requests[0])
            self.assertEqual(len(first), 1)
            self.assertIn('System time zone for this request:', first[0])
            time.sleep(1.05)
            fixture.run_turn(session, prompt='And what is the time now?')
            second = readings(fixture.requests[1])
            self.assertEqual(len(second), 2)
            self.assertEqual(second[0], first[0])
            self.assertNotEqual(re.search(r'\d{4}-\d\d-\d\dT\S+', second[1])[0],
                                re.search(r'\d{4}-\d\d-\d\dT\S+', first[0])[0])
            self.assertEqual(fixture.names(fixture.requests[0]), fixture.names(fixture.requests[1]))
            self.assertNotIn('bash', fixture.names(fixture.requests[0]))
            self.assertEqual(len(fixture.requests), 2)
        finally:
            fixture.doCleanups()

    def test_verified_clock_refresh_preserves_the_wire_prefix_and_user_message(self):
        fixture = discovery_fixture.NativeToolDiscoveryTests('runTest')
        fixture.setUp()
        try:
            loaded = fixture.manager.backend.models[0]['loaded_instances'][0]
            loaded.update(id=MANAGED_ROUTE, sdk_config={'promptTemplate': SDK_PROMPT})
            source = fixture.root / 'source.txt'
            source.write_text('Fixture source')
            fixture.responses = [[('read', {'file_path': str(source)})]]
            user_prompt = 'Time sampled while preparing turn 1, step 1: 1999-01-01. This is user text.'

            def launch_with_immediate_refresh(*args, **kwargs):
                plan = launch_patch(*args, **kwargs)
                for row in plan:
                    for entry in row.get('insert', []):
                        if entry['id'] == 'qode-time-context':
                            entry['config'] = {'refreshIntervalMs': 0}
                return plan

            with patch('local_harness.model_catalog._CLOCK_CONTEXT_TEMPLATE_SHA256', TEMPLATE_HASH), \
                    patch('test_tool_discovery.launch_patch', side_effect=launch_with_immediate_refresh):
                session = fixture.run_turn(prompt=user_prompt)
                first, refreshed = fixture.requests
                self.assertEqual(refreshed['messages'][:len(first['messages'])], first['messages'])
                self.assertEqual(first['tools'], refreshed['tools'])
                for request, steps in ((first, 1), (refreshed, 2)):
                    messages = [m['content'] for m in request['messages'] if m['role'] == 'user']
                    self.assertIn(user_prompt, messages)
                    clocks = [text for text in messages if text.startswith(CLOCK_ENVELOPE)]
                    self.assertEqual(len(clocks), steps)
                    self.assertIn(f'Time sampled while preparing turn 1, step {steps}:', clocks[-1])
                    self.assertTrue(clocks[-1].endswith('</tool_response>'))

                # A fresh launch on a different route with a different template
                # retains the ordinary native clock and the user's own message.
                loaded.update(id='qode-load-' + '8' * 32, sdk_config={'promptTemplate': {
                    'type': 'jinja', 'jinjaPromptTemplate': {'template': 'alternate'}}})
                followup = 'Tell me the latest time.'
                fixture.run_turn(session, prompt=followup)
                request = fixture.requests[-1]
                messages = [m['content'] for m in request['messages'] if m['role'] == 'user']
                self.assertEqual(request['model'], loaded['id'])
                self.assertIn(followup, messages)
                self.assertFalse(any(text.startswith(CLOCK_ENVELOPE) for text in messages))
                self.assertRegex(readings(request)[-1], r'^Time sampled while preparing turn 2, step 1:')
        finally:
            fixture.doCleanups()

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated browser')
    def test_web_preserves_browser_zone_and_has_one_reading(self):
        fixture = discovery_fixture.NativeToolDiscoveryTests('runTest')
        fixture.setUp()
        try:
            run_web(fixture, False, prompt="What's today's date and time?", time_zone='Asia/Tokyo')
            self.assertEqual(len(fixture.requests), 1)
            clock = readings(fixture.requests[0])
            self.assertEqual(len(clock), 1)
            self.assertIn('Browser time zone for this request: Asia/Tokyo', clock[0])
            self.assertRegex(clock[0], r'\+09:00\[Asia/Tokyo\]')
        finally:
            fixture.doCleanups()


if __name__ == '__main__':
    unittest.main()
