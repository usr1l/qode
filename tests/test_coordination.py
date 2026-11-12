"""Cross-process model access, crash recovery, and relay request lifetimes."""

import fcntl
import http.server
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
from urllib.request import Request, urlopen

from local_harness.coordination import ModelAccessBusy, model_access
from local_harness.http_relay import LocalHTTPRelay
from local_harness.state import browser_server_lease


PROBE = '''
import sys
from local_harness.coordination import ModelAccessBusy, model_access
try:
    with model_access(sys.argv[1], exclusive=sys.argv[2] == "exclusive"):
        print("ready", flush=True)
        if sys.argv[3] == "hold":
            sys.stdin.readline()
except ModelAccessBusy as exc:
    print(str(exc), flush=True)
    sys.exit(3)
'''


class CoordinationTests(unittest.TestCase):
    def probe(self, directory, mode="shared", hold=False):
        arguments = [sys.executable, "-c", PROBE, str(directory), mode, "hold" if hold else "once"]
        if not hold:
            return subprocess.run(arguments, capture_output=True, text=True, timeout=5)
        process = subprocess.Popen(arguments, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.stop_probe, process)
        self.assertTrue(select.select([process.stdout], [], [], 5)[0], "Model-lock probe did not start")
        self.assertEqual(process.stdout.readline().strip(), "ready")
        return process

    @staticmethod
    def stop_probe(process):
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=5)

    def test_shared_clients_overlap_and_exclude_model_changes(self):
        with tempfile.TemporaryDirectory() as directory, browser_server_lease(directory):
            with model_access(directory):
                reader = self.probe(directory, hold=True)
                self.assertIsNone(reader.poll())
                self.assertEqual(self.probe(directory).returncode, 0)
                denied = self.probe(directory, "exclusive")
                self.assertEqual(denied.returncode, 3)
                self.assertIn("in use by another request", denied.stdout)
            # The other process still owns its reader even after this one exits.
            self.assertEqual(self.probe(directory, "exclusive").returncode, 3)
            self.stop_probe(reader)
            self.assertEqual(self.probe(directory, "exclusive").returncode, 0)

    def test_writer_excludes_requests_and_crash_releases_os_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            writer = self.probe(directory, "exclusive", hold=True)
            self.assertEqual(self.probe(directory).returncode, 3)
            self.assertEqual(self.probe(directory, "exclusive").returncode, 3)
            self.stop_probe(writer)
            self.assertEqual(self.probe(directory).returncode, 0)

    def test_durable_unknown_or_corrupt_record_blocks_after_process_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            record = Path(directory) / "model-operation.json"
            for content in ('{"id":"pending", "phase":"unknown"}', '{broken', '{"id":"pending","phase":"invalid"}'):
                with self.subTest(content=content):
                    record.write_text(content)
                    self.assertEqual(self.probe(directory).returncode, 3)
                    with model_access(directory, exclusive=True, recovery=True):
                        record.write_text('{"id":"pending", "phase":"cancelled"}')
                    self.assertEqual(self.probe(directory).returncode, 0)

    def test_legacy_interface_requires_restart_only_while_still_running(self):
        with tempfile.TemporaryDirectory() as directory:
            with (Path(directory) / ".frontend.lock").open("a") as stream:
                fcntl.flock(stream, fcntl.LOCK_EX)
                denied = self.probe(directory)
                self.assertEqual(denied.returncode, 3)
                self.assertIn("older Qode interface", denied.stdout)
            self.assertEqual(self.probe(directory).returncode, 0)

    def test_simultaneous_legacy_checks_allow_both_current_clients(self):
        with tempfile.TemporaryDirectory() as directory:
            legacy = Path(directory) / ".frontend.lock"
            legacy.touch()
            flock = fcntl.flock
            concurrent = []

            def overlap(stream, operation):
                result = flock(stream, operation)
                descriptor = stream if isinstance(stream, int) else stream.fileno()
                if operation != fcntl.LOCK_UN and Path(os.readlink(f"/proc/self/fd/{descriptor}")) == legacy:
                    # Keep the first compatibility probe locked while another
                    # process enters normal shared model access. No legacy UI
                    # owns this lock, so both current clients must be admitted.
                    concurrent.append(self.probe(directory))
                return result

            with mock.patch("fcntl.flock", side_effect=overlap), model_access(directory):
                self.assertEqual(len(concurrent), 1)
                self.assertEqual(concurrent[0].returncode, 0, concurrent[0].stdout)

    def test_relay_holds_shared_access_until_upstream_response_ends(self):
        entered, release = threading.Event(), threading.Event()

        class Provider(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(b'data: {"type":"response.created"}\n\n')
                self.wfile.flush()
                entered.set()
                release.wait(5)
                self.wfile.write(b'data: {"type":"response.completed"}\n\n')

        with tempfile.TemporaryDirectory() as directory:
            provider = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Provider)
            server_thread = threading.Thread(target=provider.serve_forever, daemon=True)
            server_thread.start()
            adapter = LocalHTTPRelay(f"http://127.0.0.1:{provider.server_port}/v1",
                                            routes={("POST", "/v1/responses")}, request_context=lambda payload: model_access(directory))
            results = []

            def request():
                try:
                    with urlopen(Request(adapter.endpoint + "/responses", data=b'{"input":[],"stream":true}',
                                         headers={"Content-Type": "application/json"}), timeout=5) as response:
                        results.append(response.read())
                except Exception as exc:
                    results.append(exc)

            client = threading.Thread(target=request)
            try:
                client.start()
                self.assertTrue(entered.wait(3))
                with self.assertRaises(ModelAccessBusy):
                    with model_access(directory, exclusive=True):
                        self.fail("A streaming request must exclude model mutation")
                self.assertEqual(self.probe(directory).returncode, 0)
                release.set()
                client.join(3)
                self.assertFalse(client.is_alive())
                self.assertEqual(len(results), 1)
                self.assertIsInstance(results[0], bytes)
                with model_access(directory, exclusive=True):
                    pass
            finally:
                release.set()
                client.join(5)
                adapter.close()
                provider.shutdown()
                provider.server_close()
                server_thread.join(2)


if __name__ == "__main__":
    unittest.main()
