import tempfile
import json
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import unittest
from urllib.request import urlopen

from local_harness.live_reload import LiveReload
from local_harness.conversations import thread_messages


class LiveReloadTests(unittest.TestCase):
    def test_supervised_server_restarts_and_recovers_after_invalid_python(self):
        self.exercise_supervisor(legacy=False)

    def test_legacy_supervisor_keeps_browser_workers_across_reloads(self):
        self.exercise_supervisor(legacy=True)

    def exercise_supervisor(self, *, legacy):
        from test_codex_runtime import FAKE_CODEX, DISABLED_FEATURES
        source = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "checkout"
            root.mkdir()
            for name in ("local_harness", "ui", "scripts"):
                shutil.copytree(source / name, root / name, ignore=shutil.ignore_patterns("__pycache__"))
            for name in ("cli.py", "qode", "start-flight.sh"):
                shutil.copy2(source / name, root / name)
            if legacy:
                supervisor = root / "scripts/dev_server.py"
                current = supervisor.read_text()
                invocation = 'str(ROOT / "cli.py"), "web", *arguments'
                self.assertIn(invocation, current)
                supervisor.write_text(current.replace(invocation, 'str(ROOT / "cli.py"), *arguments'))
            backend = root / "server.py"
            original = (source / "server.py").read_text()
            backend.write_text(original)
            executable = Path(directory) / "codex"
            executable.write_text(FAKE_CODEX.replace('if "--version"', 'FEATURES = ' + repr(DISABLED_FEATURES) + '\nif "--version"'))
            executable.chmod(0o700)
            config = Path(directory) / "config.json"
            config.write_text(json.dumps({"executable": str(executable), "state_dir": str(Path(directory) / "state"), "network_mode": "offline"}))
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
            log_path = Path(directory) / "server.log"
            with log_path.open("w") as log:
                process = subprocess.Popen([str(root / "qode"), "web",
                                            "--config", str(config), "--port", str(port)],
                                           stdout=log, stderr=log, start_new_session=True)
            def version():
                with urlopen(f"http://127.0.0.1:{port}/version", timeout=1) as response:
                    return json.load(response)["revision"]
            def wait_for(condition):
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline:
                    try:
                        value = condition()
                        if value:
                            return value
                    except OSError:
                        pass
                    time.sleep(0.1)
                self.fail("Reload did not complete: " + log_path.read_text()[-2000:])
            try:
                first = wait_for(version)
                backend.write_text(original + "\n# valid backend change\n")
                second = wait_for(lambda: (current := version()) != first and current)
                backend.write_text(original + "\nthis is invalid python !\n")
                wait_for(lambda: "Waiting for a Python code change" in log_path.read_text())
                self.assertIsNone(process.poll())
                backend.write_text(original + "\n# fixed backend change\n")
                third = wait_for(lambda: (current := version()) != second and current)
                cli = root / "cli.py"
                cli.write_text(cli.read_text() + "\n# CLI source change\n")
                wait_for(lambda: version() != third)
                requests = (Path(directory) / "state/codex/requests.jsonl").read_text()
                self.assertNotIn('"turn/start"', requests)
            finally:
                process.send_signal(signal.SIGINT)
                process.wait(timeout=8)

    def test_frontend_changes_are_visible_and_backend_reload_waits_until_idle(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "ui").mkdir()
            (root / "local_harness").mkdir()
            backend, frontend = root / "server.py", root / "ui/app.js"
            backend.write_text("# first")
            frontend.write_text("// first")
            reload = LiveReload(root)
            first = reload.version()
            frontend.write_text("// updated")
            self.assertNotEqual(first["revision"], reload.version()["revision"])
            backend_before = reload.backend_revision()
            busy, stopped = threading.Event(), threading.Event()
            busy.set()
            class Server:
                def begin_reload(self):
                    return not busy.is_set()
                def shutdown(self):
                    stopped.set()
            reload.start(Server())
            try:
                backend.write_text("# updated")
                self.assertNotEqual(backend_before, reload.backend_revision())
                self.assertFalse(stopped.wait(1.2))
                busy.clear()
                self.assertTrue(stopped.wait(2))
                self.assertTrue(reload.restarting)
            finally:
                reload.close()

    def test_history_never_fetches_remote_images_or_opens_local_paths(self):
        thread = {"turns": [{"status": "interrupted", "items": [
            {"type": "userMessage", "content": [{"type": "image", "url": "https://example.com/private"},
                                                {"type": "localImage", "path": "/private/file.png"}]},
            {"type": "agentMessage", "text": "<script>unsafe</script>"},
            {"type": "commandExecution", "command": "must not execute"}]}]}
        messages = thread_messages(thread)
        self.assertIsNone(messages[0]["image"])
        self.assertIn("unavailable", messages[0]["text"])
        self.assertTrue(messages[1]["interrupted"])
        self.assertEqual(messages[1]["text"], "<script>unsafe</script>")
        self.assertEqual(messages[-1]["role"], "notice")
