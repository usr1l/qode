"""Explicit server startup validates the configured endpoint without fallback."""

from contextlib import redirect_stdout, redirect_stderr
import http.server
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from local_harness.config import RuntimeConfig, saved_settings, save_settings
from local_harness.installation import server_command, server_start_command

import cli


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
                executable.write_text(f"#!{sys.executable}\nimport json,sys\nfrom pathlib import Path\nPath({str(arguments)!r}).write_text(json.dumps(sys.argv[1:]))\nsys.exit({exit_status})\n")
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
                command.assert_not_called()
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(saved_settings(path).lms_server_bind, "127.0.0.1")

    def test_unreachable_after_start_does_not_restart_or_retry(self):
        manager = Mock()
        manager._catalog.side_effect = ValueError("unreachable")
        with patch("local_harness.installation.inference_host_cli", return_value="lms"), \
             patch("local_harness.installation.subprocess.run") as launch, \
             patch("local_harness.installation.ModelManager", return_value=manager), \
             redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, "did not stop or restart"):
                server_command(RuntimeConfig(), "start")
            launch.assert_called_once_with(["lms", "server", "start", "--port", "1234", "--bind", "127.0.0.1"],
                                           check=True, timeout=30)
            manager.adapter.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
