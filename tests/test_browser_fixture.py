"""Owned fixture processes must not survive a timed-out browser driver."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest

import measure_efficiency


class BrowserFixtureTests(unittest.TestCase):
    def test_driver_preserves_output_and_nonzero_exit(self):
        result = measure_efficiency.browser_driver([sys.executable, '-c',
            'import sys; print(sys.stdin.read()); print("failure", file=sys.stderr); sys.exit(4)'], {'value': 7})
        self.assertEqual(result.returncode, 4)
        self.assertEqual(json.loads(result.stdout), {'value': 7})
        self.assertEqual(result.stderr.strip(), 'failure')

    def test_timeout_stops_a_descendant_and_releases_its_listener(self):
        with tempfile.TemporaryDirectory() as directory:
            ready = Path(directory) / 'ready.json'
            source = ('import json,os,socket,sys,time; from pathlib import Path; '
                      's=socket.socket(); s.bind(("127.0.0.1",0)); s.listen(); '
                      'Path(sys.argv[1]).write_text(json.dumps({"pid":os.getpid(),"port":s.getsockname()[1]})); '
                      'time.sleep(60)')
            parent = ('import subprocess,sys,time; '
                      'subprocess.Popen([sys.executable,"-c",sys.argv[1],sys.argv[2]]); time.sleep(60)')
            with self.assertRaises(subprocess.TimeoutExpired):
                measure_efficiency.browser_driver([sys.executable, '-c', parent, source, str(ready)], {}, timeout=1)
            state = json.loads(ready.read_text())
            with socket.socket() as connection:
                connection.settimeout(1)
                self.assertNotEqual(connection.connect_ex(('127.0.0.1', state['port'])), 0)
            status = Path(f'/proc/{state["pid"]}/stat')
            if status.exists():
                self.assertIn(status.read_text().split(') ', 1)[1].split()[0], ('Z', 'X'))

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated Chrome')
    def test_timeout_allows_puppeteer_to_close_its_detached_browser(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ready = root / 'ready.json'
            source = ('const fs=require("node:fs"); '
                'const puppeteer=require("node:module").createRequire(process.argv[1])("puppeteer-core"); '
                '(async()=>{const browser=await puppeteer.launch({executablePath:process.argv[2],'
                'headless:true,userDataDir:process.argv[3]});'
                'fs.writeFileSync(process.argv[4],JSON.stringify({pid:browser.process().pid}));'
                'setInterval(()=>{},1000);})().catch(error=>{console.error(error);process.exit(1)});')
            command = [measure_efficiency.linux_node(), '-e', source,
                str(measure_efficiency.runtime_directory() / 'package.json'),
                measure_efficiency.executable(), str(root / 'profile'), str(ready)]
            with self.assertRaises(subprocess.TimeoutExpired):
                measure_efficiency.browser_driver(command, {}, timeout=3)
            pid = json.loads(ready.read_text())['pid']
            status = Path(f'/proc/{pid}/stat')
            if status.exists():
                self.assertIn(status.read_text().split(') ', 1)[1].split()[0], ('Z', 'X'))


if __name__ == '__main__': unittest.main()
