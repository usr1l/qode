"""Shared clock integration, using private native sessions and fake providers."""
import os
from pathlib import Path
import re
import subprocess
import time
import unittest

from local_harness.config import RuntimeConfig
from local_harness.deepseek_launch import launch_patch, runtime_environment
from local_harness.deepseek_runtime import patch_runtime
from local_harness.executables import default_deepseek_executable, linux_node
from local_harness.model_catalog import HarnessModelCatalog
from test_deepseek import fixture_manager
import test_tool_discovery as discovery_fixture
from test_web_images import run_web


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
