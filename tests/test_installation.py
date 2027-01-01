"""Explicit LM Studio startup and shutdown on the configured host."""

from contextlib import redirect_stdout, redirect_stderr
import http.server
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from local_harness.config import RuntimeConfig, saved_settings, save_settings
from local_harness.coordination import model_access
from local_harness.installation import server_command, server_start_command

import cli


RUNNING = '{"status":"running","pid":42,"isDaemon":true}'
STOPPED = '{"status":"not-running"}'
SERVING = '{"running":true,"port":1234}'
OFFLINE = '{"running":false}'
IDLE = '[{"status":"idle","queued":0}]'


class ServerCommandTests(unittest.TestCase):
    def exercise(self, exit_status):
        calls = []
        class Provider(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_GET(self):
                calls.append(self.path)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"models":[]}')
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Provider)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                executable = root / "lms"
                arguments = root / "arguments.json"
                executable.write_text(f"""#!{sys.executable}
import json, sys
from pathlib import Path
if sys.argv[1:] == ["daemon", "status", "--json"]:
    print({RUNNING!r})
    sys.exit(0)
Path({str(arguments)!r}).write_text(json.dumps(sys.argv[1:]))
sys.exit({exit_status})
""")
                executable.chmod(0o700)
                configuration = root / "config.json"
                original = json.dumps({"executable": "/absent/codex", "lms_executable": str(executable),
                                       "endpoint": f"http://127.0.0.1:{server.server_port}/v1",
                                       "state_dir": str(root / "unused-state")})
                configuration.write_text(original)
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    result = cli.main(["server", "start", "--config", str(configuration)])
                self.assertEqual(json.loads(arguments.read_text()), ["server", "start", "--port", str(server.server_port), "--bind", "127.0.0.1"])
                self.assertEqual(configuration.read_text(), original)
                self.assertFalse((root / "unused-state").exists())
                return result, calls
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)

    def test_explicit_server_start_checks_chosen_endpoint_and_never_loads(self):
        result, calls = self.exercise(0)
        self.assertEqual(result, 0)
        self.assertEqual(calls, ["/api/v1/models"])

    def test_failed_host_cli_has_no_retry_fallback_or_configuration_write(self):
        result, calls = self.exercise(7)
        self.assertEqual(result, 1)
        self.assertEqual(calls, [])

    def test_bind_resolution_and_host_cli_selection(self):
        cases = [
            ("linux", "lms", "http://127.0.0.1:1234/v1", "", "127.0.0.1"),
            ("linux", "lms", "http://localhost:1234/v1", "", "127.0.0.1"),
            ("linux", "lms", "http://[::1]:1234/v1", "", "::1"),
            ("wsl-windows", "lms.exe", "http://172.20.16.1:1234/v1", "", "172.20.16.1"),
            ("wsl-windows", "lms.exe", "http://127.0.0.1:1234/v1", "", "127.0.0.1"),
            ("wsl-windows", "lms.exe", "http://127.0.0.1:1234/v1", "172.20.16.1", "172.20.16.1"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            for deployment, name, endpoint, bind, expected in cases:
                with self.subTest(endpoint=endpoint):
                    executable = Path(directory) / ("with spaces " + name)
                    executable.write_text("#!/bin/sh\nexit 0\n")
                    executable.chmod(0o700)
                    config = RuntimeConfig(deployment=deployment, lms_executable=str(executable),
                                           endpoint=endpoint, lms_server_bind=bind)
                    self.assertEqual(server_start_command(config),
                                     [str(executable), "server", "start", "--port", "1234", "--bind", expected])
                    other = "linux" if deployment == "wsl-windows" else "wsl-windows"
                    with self.assertRaisesRegex(ValueError, "Choose the"):
                        server_start_command(replace(config, deployment=other))

    def test_invalid_bind_is_rejected_before_startup(self):
        for address in ("0.0.0.0", "::", "224.0.0.1", "host.test", "127.0.0.1;echo bad", 123):
            with self.subTest(address=address), self.assertRaises(ValueError):
                RuntimeConfig(lms_server_bind=address)
        with patch("local_harness.installation.inference_host_cli", return_value="lms"), \
             patch("local_harness.installation.subprocess.run") as launch:
            for endpoint in ("http://host.test:1234/v1", "http://0.0.0.0:1234/v1", "https://localhost/v1"):
                with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                    server_command(RuntimeConfig(endpoint=endpoint), "start")
            launch.assert_not_called()

    def test_cli_bind_override_is_temporary_and_start_only(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            save_settings(RuntimeConfig(lms_server_bind="127.0.0.1"), path)
            before = path.read_bytes()
            with patch("local_harness.installation.server_command", return_value=0) as command:
                self.assertEqual(cli.main(["server", "start", "--config", str(path), "--bind", "172.20.16.1"]), 0)
                self.assertEqual(command.call_args.args[0].lms_server_bind, "172.20.16.1")
                command.reset_mock()
                with redirect_stderr(io.StringIO()):
                    self.assertEqual(cli.main(["server", "status", "--config", str(path), "--bind", "127.0.0.1"]), 1)
                    self.assertEqual(cli.main(["server", "stop", "--config", str(path), "--bind", "127.0.0.1"]), 1)
                command.assert_not_called()
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(saved_settings(path).lms_server_bind, "127.0.0.1")

    def test_unreachable_after_start_does_not_restart_or_retry(self):
        manager = Mock()
        manager._catalog.side_effect = ValueError("unreachable")
        with patch("local_harness.installation.inference_host_cli", return_value="lms"), \
             patch("local_harness.installation.capture", return_value=RUNNING), \
             patch("local_harness.installation.subprocess.run") as launch, \
             patch("local_harness.installation.ModelManager", return_value=manager), \
             redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, "did not stop or restart"):
                server_command(RuntimeConfig(), "start")
            launch.assert_called_once_with(["lms", "server", "start", "--port", "1234", "--bind", "127.0.0.1"],
                                           check=True, timeout=30)
            manager.adapter.close.assert_called_once()

    def test_cold_start_requires_verified_daemon_before_server_start(self):
        for after in (RUNNING, STOPPED):
            with self.subTest(after=after), patch("local_harness.installation.inference_host_cli", return_value="lms"), \
                 patch("local_harness.installation.capture", side_effect=[STOPPED, "", after]) as host, \
                 patch("local_harness.installation.subprocess.run") as launch, \
                 patch("local_harness.installation.ModelManager"), redirect_stdout(io.StringIO()):
                if after == RUNNING:
                    self.assertEqual(server_command(RuntimeConfig(), "start"), 0)
                    launch.assert_called_once()
                else:
                    with self.assertRaisesRegex(ValueError, "startup"):
                        server_command(RuntimeConfig(), "start")
                    launch.assert_not_called()
                self.assertEqual([c.args[0][1:] for c in host.call_args_list],
                                 [["daemon", "status", "--json"], ["daemon", "up"], ["daemon", "status", "--json"]])


class ServerStopTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = RuntimeConfig(state_dir=directory.name, lms_executable=str(self.root / "lms"))

    def stop(self, responses, expected=0):
        path = self.root / "config.json"
        save_settings(self.config, path)
        before = path.read_bytes()
        output = io.StringIO()
        with patch("local_harness.executables.shutil.which", return_value=self.config.lms_executable), \
             patch("local_harness.installation.capture", side_effect=responses) as host, \
             redirect_stdout(output), redirect_stderr(output):
            self.assertEqual(cli.main(["server", "stop", "--config", str(path)]), expected, output.getvalue())
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(host.call_count, len(responses))
        self.assertTrue(all(c.args[0][0] == self.config.lms_executable for c in host.call_args_list))
        return [" ".join(c.args[0][1:]) for c in host.call_args_list], output.getvalue()

    def test_shutdown_on_both_hosts_and_repeat_with_stale_ip(self):
        for deployment, name in (("linux", "lms"), ("wsl-windows", "lms.exe")):
            self.config = replace(self.config, deployment=deployment, lms_executable=str(self.root / name),
                                  endpoint="http://172.20.16.1:1234/v1")
            calls, output = self.stop([RUNNING, SERVING, IDLE, RUNNING, "", OFFLINE, RUNNING,
                                       IDLE, "", "[]", RUNNING, "", STOPPED])
            self.assertEqual(calls, ["daemon status --json", "server status --json", "ps --json",
                                     "daemon status --json", "server stop", "server status --json",
                                     "daemon status --json", "ps --json", "unload --all", "ps --json",
                                     "daemon status --json", "daemon down", "daemon status --json"])
            self.assertIn("daemon stopped", output)
            calls, output = self.stop([STOPPED])
            self.assertIn("already stopped", output)

    def test_desktop_shutdown_requires_manual_exit_even_if_http_already_off(self):
        desktop = RUNNING.replace("true", "false")
        calls, output = self.stop([desktop, OFFLINE, desktop, IDLE, "", "[]", desktop], 1)
        self.assertIn("unload --all", calls)
        self.assertNotIn("daemon down", calls)
        self.assertIn("desktop app manually", output)

    def test_busy_or_uncertain_qode_work_blocks_host_commands(self):
        for exclusive in (False, True):
            with model_access(self.root, exclusive=exclusive):
                self.stop([], 1)
        journal = self.root / "model-operation.json"
        journal.write_text('{"id":"load","phase":"unknown"}')
        self.stop([], 1)
        journal.unlink()
        requests = self.root / "inference-requests"
        requests.mkdir()
        (requests / "unknown.json").write_text('{"phase":"unknown"}')
        self.stop([], 1)

    def test_invalid_host_and_unsafe_state_never_mutate(self):
        for responses in (["{}"], [RUNNING, "{}"], [RUNNING, SERVING.replace("1234", "4321")],
                          [RUNNING, SERVING, IDLE.replace("idle", "generating")],
                          [RUNNING, SERVING, IDLE.replace("0", "1")],
                          [RUNNING, SERVING, IDLE, RUNNING.replace("42", "43")]):
            with self.subTest(responses=responses):
                calls, _ = self.stop(responses, 1)
                self.assertTrue(all(c.endswith("--json") for c in calls))
        self.config = replace(self.config, deployment="wsl-windows")
        self.stop([], 1)

    def test_shutdown_halts_on_partial_failure_without_retry(self):
        start = [RUNNING, SERVING, IDLE, RUNNING]
        for tail in ([subprocess.TimeoutExpired("lms", 30)], [subprocess.CalledProcessError(1, "lms")],
                     ["", SERVING], ["", OFFLINE, RUNNING, IDLE.replace("0", "1")],
                     ["", OFFLINE, RUNNING, IDLE, "", IDLE],
                     ["", OFFLINE, RUNNING, "[]", RUNNING, "", RUNNING]):
            with self.subTest(tail=tail):
                calls, output = self.stop(start + tail, 1)
                self.assertEqual(calls.count("server stop"), 1)
                self.assertNotIn("daemon stopped", output)


if __name__ == "__main__":
    unittest.main()
