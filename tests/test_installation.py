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
                self.assertEqual(json.loads(arguments.read_text()), ["server", "start", "--port", str(server.server_port)])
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


if __name__ == "__main__":
    unittest.main()
