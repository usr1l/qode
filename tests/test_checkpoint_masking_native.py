"""Exercise the observation mask via real native tools and a controlled provider."""
from functools import partial
import hashlib
import os
import re
import subprocess
import unittest
from unittest.mock import patch

import test_thread_runtime as thread_fixture


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires controlled native runtime')
class CheckpointMaskingTests(unittest.TestCase):
    def test_compaction_projects_stale_verified_check_and_covered_read(self):
        fixture = thread_fixture.NativeThreadSettingsTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.manager.backend.models[0]['key'] = 'qwen3.8-9b-distill'
        workspace = fixture.directory / 'source'
        workspace.mkdir()
        native_launch = patch.object(thread_fixture, 'launch', partial(thread_fixture.launch, workspace=str(workspace)))
        native_launch.start()
        self.addCleanup(native_launch.stop)
        subprocess.run(['git', 'init', '--quiet', workspace], check=True)
        manifest = []
        for index in range(36):
            filename = f'numbered-source-observation-{index:03}.txt'
            body = f'Source observation {index}.\n'.encode()
            (workspace / filename).write_bytes(body)
            manifest.append(hashlib.sha256(body).hexdigest() + '  ' + filename + '\n')
        oid = subprocess.check_output(['git', '-C', workspace, 'hash-object', '-w', '--stdin'],
                                      input=''.join(manifest).encode()).decode().strip()
        manifest[0] = '0' * 64 + manifest[0][64:]
        failed_oid = subprocess.check_output(['git', '-C', workspace, 'hash-object', '-w', '--stdin'],
                                             input=''.join(manifest).encode()).decode().strip()
        listing = workspace / 'line-evidence.txt'
        listing.write_text(''.join(f'Observation {i:02}: numbered inventory data.\n' for i in range(60)))
        fixture.tool_calls = [
            ('bash', {'description': 'Verify the pinned manifest', 'workdir': str(workspace),
                      'command': f'set -o pipefail && git cat-file blob {oid} | sha256sum --check -'}),
            ('bash', {'description': 'Check the disputed inventory', 'workdir': str(workspace),
                      'command': f'set -o pipefail && git cat-file blob {failed_oid} | sha256sum --check -'}),
            ('read', {'file_path': str(listing), 'offset': 3, 'limit': 24}),
            ('read', {'file_path': str(listing), 'offset': 1, 'limit': 45}),
        ]
        self.assertEqual(fixture.run_turn('Check the complete pinned inventory, then inspect its source.'), 0)
        session, = fixture.session_ids()
        before = [m['content'] for m in fixture.requests[-1]['messages'] if m['role'] == 'tool']
        self.assertEqual(len(before), 4)
        self.assertIn('numbered-source-observation-035.txt: OK', before[0])
        self.assertIn('numbered-source-observation-000.txt: FAILED', before[1])
        self.assertIn('Observation 09:', before[3])
        self.assertIn('Observation 09:', before[2])
        self.assertEqual(fixture.run_turn('Next task. ' + 'ordinary detail ' * 700, session), 0)
        active = [m for m in fixture.requests[-1]['messages'] if m['role'] == 'tool']
        self.assertEqual(len(active), len(before))
        self.assertIn('reported OK for all 36 entries', active[0]['content'])
        self.assertIn(oid, active[0]['content'])
        self.assertEqual(active[1]['content'], before[1])
        self.assertIn('lines 3-26 of 60', active[2]['content'])
        self.assertEqual(active[3]['content'], before[3])
        original = re.search(r'Original output: (msg:\d+)', active[0]['content']).group(1)
        self.assertIn('checkpoint_read', [t['function']['name'] for t in fixture.requests[-1]['tools']])
        fixture.tool_calls = [('checkpoint_read', {'ref': original})]
        self.assertEqual(fixture.run_turn('Recover the first entries from the original manifest output.', session), 0)
        recovered = [m for m in fixture.requests[-1]['messages'] if m['role'] == 'tool'][-1]['content']
        self.assertIn('numbered-source-observation-000.txt: OK', recovered)
        self.assertIn(original, recovered)
        fixture.response_text = 'The source checks completed.'
        with patch.object(thread_fixture, 'ROOT', workspace):
            self.assertTrue(fixture.compact_with_control(session)['result']['last_compaction']['durable_progress'])
        after = [m['content'] for m in fixture.requests[-1]['messages'] if m['role'] == 'tool']
        self.assertGreaterEqual(len(after), 4)
        self.assertIn('reported OK for all 36 entries', after[0])
        self.assertIn(oid, after[0])
        self.assertNotIn('numbered-source-observation-035.txt', after[0])
        self.assertEqual(after[1], before[1])
        self.assertIn('lines 3-26 of 60', after[2])
        self.assertEqual(after[3], before[3])
        original = re.search(r'Original output: (msg:\d+)', after[0]).group(1)
        fixture.response_text = 'The original evidence arrived.'
        fixture.tool_calls = [('checkpoint_read', {'ref': original})]
        self.assertEqual(fixture.run_turn('Inspect the previously logged checksum results.', session), 0)
        restored = [m['content'] for m in fixture.requests[-1]['messages'] if m['role'] == 'tool']
        self.assertTrue(any('numbered-source-observation-000.txt: OK' in text and original in text for text in restored))
