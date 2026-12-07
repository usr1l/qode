"""A real terminal must see the first native text chunk before the second exists."""
import errno
import http.server
import json
import os
from pathlib import Path
import pty
import select
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import cli

from local_harness.config import RuntimeConfig, save_settings
from local_harness.executables import default_deepseek_executable

ROOT = Path(__file__).resolve().parents[1]


class TutorStreamDispatchTests(unittest.TestCase):
    def test_json_tty_and_noninteractive_pipes_keep_the_native_output_contract(self):
        for flags, stdin, stdout, stderr in [(['--json'], True, True, True),
                                             ([], False, True, True), ([], True, False, True), ([], True, True, False)]:
            with self.subTest(flags=flags, stdin=stdin, stdout=stdout, stderr=stderr), patch.object(
                    cli.RuntimeConfig, 'from_env', return_value=RuntimeConfig()), patch.object(
                    sys.stdin, 'isatty', return_value=stdin), patch.object(sys.stdout, 'isatty', return_value=stdout), patch.object(
                    sys.stderr, 'isatty', return_value=stderr), patch('local_harness.deepseek_launch.launch',
                    return_value=0) as native, patch('local_harness.terminal_chat.run_streaming_tutor') as streamed:
                self.assertEqual(cli.main(['tutor', *flags, 'What is binary search?']), 0)
                streamed.assert_not_called()
                self.assertEqual(native.call_args.kwargs['json_events'], bool(flags))
                self.assertNotIn('output', native.call_args.kwargs)


@unittest.skipUnless(os.environ.get("QODE_TEST_DEEPSEEK") == "1", "requires installed native runtime")
class TutorStreamingTests(unittest.TestCase):
    launcher = ROOT / "qode"

    def test_real_pty_streams_one_copy_and_preserves_native_sessions(self):
        release = threading.Event()
        second_sent = threading.Event()
        requests = []
        self.timings = []

        class Controlled(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append(request)
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                for text, finish in [("CONTROLLED_FIRST_", None), ("SECOND", None), ("", "stop")]:
                    if text == "SECOND":
                        release.wait(15)
                        second_sent.set()
                    data = {"id": "tutor-stream", "object": "chat.completion.chunk", "created": 1,
                            "model": request["model"], "choices": [{"index": 0, "finish_reason": finish,
                            "delta": {"role": "assistant", "content": text}}]}
                    self.wfile.write(("data: " + json.dumps(data) + "\n\n").encode())
                    self.wfile.flush()
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()

        with tempfile.TemporaryDirectory() as temporary, http.server.ThreadingHTTPServer(("127.0.0.1", 0), Controlled) as server:
            folder = Path(temporary)
            config_path = folder / "config.json"
            config = RuntimeConfig(model="fixture", executable=default_deepseek_executable(), state_dir=str(folder / "state"),
                                   endpoint=f"http://127.0.0.1:{server.server_port}/v1")
            save_settings(config, config_path)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                # The actual shell launcher, model binding and native runtime run in a new process.
                # The shim substitutes an in-memory model inventory and leaves HTTP pointed at this fixture.
                (folder / "sitecustomize.py").write_text(
                    "import os,sys\n"
                    "if os.path.basename(sys.argv[0]) == 'cli.py':\n"
                    "    from test_deepseek import fixture_manager\n"
                    "    import local_harness.model_relay as relay\n"
                    "    relay.ModelManager = fixture_manager\n")
                env = {**os.environ, "PYTHONPATH": os.pathsep.join(map(str, (folder, ROOT, ROOT / "tests")))}
                for options in ([], ["--answer"], ["--hint"]):
                    with self.subTest(options=options):
                        release.clear()
                        second_sent.clear()
                        master, slave = pty.openpty()
                        process = subprocess.Popen([str(self.launcher), "--config", str(config_path), "tutor",
                                                    *options, "Give a controlled response."], cwd=folder, env=env,
                                                   stdin=slave, stdout=slave, stderr=slave)
                        os.close(slave)
                        data = bytearray()
                        first_seen = None
                        try:
                            began = time.monotonic()
                            while time.monotonic() - began < 25:
                                if not select.select([master], [], [], .15)[0]:
                                    continue
                                try:
                                    chunk = os.read(master, 65536)
                                except OSError as exc:
                                    if exc.errno == errno.EIO:
                                        break
                                    raise
                                if not chunk:
                                    break
                                data.extend(chunk)
                                if first_seen is None and b"CONTROLLED_FIRST_" in data:
                                    first_seen = time.monotonic() - began
                                    self.assertIsNone(process.poll())
                                    self.assertFalse(second_sent.is_set())
                                    self.assertNotIn(b"SECOND", data)
                                    # Block delivery of the second piece until the first is visibly on this PTY.
                                    release.set()
                            self.assertEqual(process.wait(timeout=5), 0, data[-3000:])
                            self.assertIsNotNone(first_seen, data[-3000:])
                            self.assertEqual(data.count(b"CONTROLLED_FIRST_"), 1, data[-3000:])
                            self.assertEqual(data.count(b"SECOND"), 1, data[-3000:])
                            self.assertIn(b"CONTROLLED_FIRST_SECOND", data)
                            self.timings.append({"mode": options[0] if options else "default",
                                                 "first_visible_seconds":round(first_seen,3),
                                                 "complete_seconds":round(time.monotonic()-began,3),
                                                 "second_piece_was_withheld":True,
                                                 "first_piece_copies":data.count(b"CONTROLLED_FIRST_"),
                                                 "second_piece_copies":data.count(b"SECOND")})
                        finally:
                            release.set()
                            if process.poll() is None:
                                process.terminate()
                                process.wait(timeout=10)
                            os.close(master)
                self.assertEqual(len(requests), 3)
                logs = list((folder / "state/deepseek/sessions").rglob("session.v*.jsonl*"))
                self.assertEqual(len(logs), 3)
            finally:
                release.set()
                server.shutdown()
