"""Inline image projection checks with controlled native providers only."""
import json
import base64
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import struct
import sys
import time
import unittest
import zlib
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.deepseek_launch import launch, launch_patch
from local_harness.executables import linux_node
import test_tool_discovery as discovery_fixture
from test_deepseek import fixture_manager

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'https://example.test/boxscore/2026-11-07'
PROMPT = 'Fetch ' + SOURCE + ', then reply DISCOVERY_DONE.'


class WebImageProjectionTests(unittest.TestCase):
    def test_controlled_logo_is_a_valid_png(self):
        fixture = (ROOT / 'tests/fixtures/web_images.mjs').read_text()
        raw = base64.b64decode(re.search(r"data:image/png;base64,([^']+)'", fixture).group(1), validate=True)
        self.assertEqual(raw[:8], b'\x89PNG\r\n\x1a\n')
        offset, compressed = 8, b''
        while offset < len(raw):
            size = struct.unpack('!I', raw[offset:offset + 4])[0]
            kind, data = raw[offset + 4:offset + 8], raw[offset + 8:offset + 8 + size]
            crc = struct.unpack('!I', raw[offset + 8 + size:offset + 12 + size])[0]
            self.assertEqual(crc, zlib.crc32(kind + data))
            if kind == b'IDAT':
                compressed += data
            offset += 12 + size
        self.assertEqual(zlib.decompress(compressed), b'\x00\x18\x92\xd4\xff')

    @unittest.skipUnless(shutil.which('node'), 'Node unavailable')
    def test_projection_and_exclusions(self):
        subprocess.run([linux_node(), str(ROOT / 'tests/test_web_images.mjs')],
                       capture_output=True, check=True, timeout=15)


def overlay(root, baseline):
    def apply(*args, **kwargs):
        entries = launch_patch(*args, **kwargs)
        if baseline:
            # Matched test-only copy omits just the candidate projection.
            original = ROOT / 'scripts/deepseek_runtime/retrieval-policy'
            target = root / 'baseline'
            target.mkdir(exist_ok=True)
            code = (original / 'index.mjs').read_text()
            for line in ["import {applyWebImageProjection} from './web-images.mjs';\n",
                         '  applyWebImageProjection(ctx, local);\n']:
                assert code.count(line) == 1
                code = code.replace(line, '')
            (target / 'index.mjs').write_text(code)
            # Resolve each helper at its real location so its transitive imports
            # match the current plugin, including shared research-plan modules.
            for module in original.glob('*.mjs'):
                link = target / module.name
                if module.name != 'index.mjs' and not link.exists():
                    link.symlink_to(module)
            for entry in entries:
                for plugin in entry.get('insert', []):
                    if plugin['id'] == 'qode-retrieval-policy':
                        plugin['name'] = str(target / 'index.mjs')
        return entries + [
            {'id': 'web', 'config': {'fetchProvider': 'qode-fixture-images'}},
            {'insert': [{'id': 'fixture-web-images', 'name': str(ROOT / 'tests/fixtures/web_images.mjs'),
                         'config': {'path': str(root / 'canonical.jsonl')}}]}]
    return apply


def web_worker(config_path, port, baseline):
    config = RuntimeConfig.from_env(config_path)
    with patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(config)), \
            patch('local_harness.deepseek_launch.launch_patch', side_effect=overlay(Path(config_path).parent, baseline)):
        return launch(config, web=True, port=int(port), no_open=True)


def run_web(fixture, baseline, *, prompt=PROMPT, time_zone=None):
    from local_harness.browser import executable, runtime_directory
    from measure_efficiency import browser_driver
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = {**os.environ, 'PYTHONPATH': str(ROOT / 'tests') + os.pathsep + str(ROOT)}
    with (fixture.root / 'web.log').open('w') as log:
        process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--worker',
                                    str(fixture.root / 'config.json'), str(port), str(int(baseline))],
                                   env=env, cwd=fixture.root, stdout=log, stderr=log)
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
                raise RuntimeError('Private web fixture did not start')
            options = {'url': url, 'package': str(runtime_directory() / 'package.json'),
                       'executable': executable(), 'profile': str(fixture.root / 'viewer'),
                       'workspace': str(fixture.root), 'prompt': prompt, 'timeZone': time_zone}
            result = browser_driver([linux_node(), str(ROOT / 'tests/measure_efficiency_ui.mjs')], options)
            if result.returncode:
                raise RuntimeError('Private web fixture failed: ' + result.stderr[-1500:])
        finally:
            process.send_signal(signal.SIGTERM)
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise RuntimeError('Private web fixture failed graceful shutdown')


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
class NativeWebImageProjectionTests(unittest.TestCase):
    def test_native_formatter_code_and_source_regressions(self):
        from local_harness.deepseek_runtime import runtime_root
        from local_harness.executables import default_deepseek_executable
        package = runtime_root(default_deepseek_executable()) / '@deepseek-ai/dsh/package.json'
        subprocess.run([linux_node(), str(ROOT / 'tests/test_web_images.mjs'), str(package)],
                       capture_output=True, check=True, timeout=15)

    def trial(self, surface, baseline):
        f = discovery_fixture.NativeToolDiscoveryTests('runTest')
        f.setUp()
        try:
            f.responses = [[('web_fetch', {'url': SOURCE})]]
            if surface == 'web':
                run_web(f, baseline)
            else:
                with patch('test_tool_discovery.launch_patch', side_effect=overlay(f.root, baseline)):
                    f.run_turn(prompt=PROMPT)
            self.assertEqual(len(f.requests), 2)
            canonical = [json.loads(line) for line in (f.root / 'canonical.jsonl').read_text().splitlines()]
            self.assertEqual(len(canonical), 1)
            self.assertFalse(canonical[0]['isError'])
            text = next(m['content'] for m in f.requests[-1]['messages'] if m['role'] == 'tool')
            for i in range(1, 25):
                self.assertRegex(text, rf'\| Player{i:02d} \| {i + 6}\s+\| {(i - 1) % 8}\s+\| {(i - 1) % 5}\s+\|')
            self.assertIn('2026-11-07', text)
            self.assertIn(SOURCE, text)
            self.assertIn('Full formatted result stored at:', text)
            path = Path(re.search(r'Full formatted result stored at: (.*?)\. ', text).group(1))
            self.assertTrue(path.is_absolute())
            self.assertTrue(path.parent.parent.name.startswith('dsh-spill-'))
            full = path.read_text()
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertIn('data:image/png;base64,', full)
            self.assertIn('Team logo 99', full)
            # The native process allocated this private fixture spill directory.
            # Remove only the captured file and its now-empty parents.
            path.unlink()
            for directory in (path.parent, path.parent.parent):
                try:
                    directory.rmdir()
                except OSError:
                    pass
            normalized = text.replace(str(path), 'FULL_SPILL_LOCATOR')
            return {'text': normalized, 'full': full, 'value': canonical[0]['value'],
                    'tools': f.requests[0]['tools'], 'bytes': len(text.encode())}
        finally:
            f.doCleanups()

    def compare(self, surface):
        before, after = self.trial(surface, True), self.trial(surface, False)
        self.assertEqual(before['value'], after['value'])
        self.assertEqual(before['full'], after['full'])
        self.assertEqual(before['tools'], after['tools'])
        self.assertLess(after['bytes'], before['bytes'])
        self.assertIn('inline data omitted', after['text'])
        self.assertIn('data:image/png;base64,', before['text'])
        print(json.dumps({'surface': surface, 'before_bytes': before['bytes'],
                          'after_bytes': after['bytes'], 'all_24_player_rows_preserved': True,
                          'canonical_and_spill_identical': True}), flush=True)

    def test_terminal_preserves_full_roster_date_source_and_canonical(self):
        self.compare('terminal')

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated Chrome fixture')
    def test_web_preserves_full_roster_date_source_and_canonical(self):
        self.compare('web')


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--worker':
        raise SystemExit(web_worker(sys.argv[2], sys.argv[3], sys.argv[4] == '1'))
    unittest.main()
