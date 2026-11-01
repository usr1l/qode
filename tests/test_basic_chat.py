"""Streaming, history, images, interruption and shared model access without Codex."""

from dataclasses import replace
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock
import os
import pty
import re
import select
import signal
import subprocess
import time

from local_harness.basic_chat import BasicChat
from local_harness.chat_store import ChatStore
from local_harness.chat_transport import ChatTransport
from local_harness.config import RuntimeConfig
from local_harness.coordination import ModelAccessBusy, model_access
from local_harness.inference_state import InferenceUnresolved, reconcile_inference

WORKER = '''import json,sys,time
request=json.loads(sys.stdin.readline())
def emit(value):print(json.dumps(value),flush=True)
emit({'event':'ready'})
emit({'event':'submitted'})
emit({'event':'delta','kind':'text','text':'partial answer'})
for line in sys.stdin:
 if json.loads(line).get('action')=='cancel':
  emit({'event':'result','outcome':'interrupted','submitted':True,'settled':True,'content':'partial answer','stats':{'stopReason':'userStopped'}})
  break
'''


class BasicChatTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.config = RuntimeConfig(state_dir=str(self.root / "state"), executable="/absent/codex", model="instance", model_cancel_grace=1)
        self.models = Mock()
        self.models.state.return_value = {"ready": True, "identifier": "instance"}

    def chat(self, transport):
        chat = BasicChat(self.config, models=self.models, transport=transport)
        self.addCleanup(chat.close)
        return chat

    def test_streamed_text_and_interruption_are_saved_and_resumed_with_images(self):
        image = self.root / "user.png"
        image.write_bytes(b'\x89PNG\r\n\x1a\nfixture')
        received, displayed = [], []
        transport = Mock()
        def run(history, model, event, cancel):
            received.append(history)
            with self.assertRaises(ModelAccessBusy):
                with model_access(self.config.state_dir, exclusive=True):
                    pass
            event({"event": "delta", "kind": "text", "text": "partial\x1b[2J"})
            return {"outcome": "interrupted", "submitted": True, "settled": True, "stats": {"stopReason": "userStopped"}}
        transport.run.side_effect = run
        chat = self.chat(transport)
        result = chat.turn("describe", [image], emit=displayed.append)
        identifier = result["session_id"]
        self.assertEqual(result["status"], "interrupted")
        self.assertNotIn("\x1b", "".join(displayed))
        image.unlink()
        thread = chat.resume(identifier)
        self.assertEqual(thread["messages"][-1]["content"], "partial\x1b[2J")
        self.assertEqual(thread["messages"][-1]["status"], "interrupted")
        self.assertTrue(Path(received[0][0]["images"][0]).is_file())
        transport.run.side_effect = lambda history, *args: received.append(history) or {"outcome": "succeeded", "content": "continued", "submitted": True, "settled": True}
        self.assertEqual(chat.turn("continue")["session_id"], identifier)
        self.assertIn("partial\x1b[2J", [item["content"] for item in received[-1]])
        self.assertFalse((Path(self.config.state_dir) / "codex").exists())

    def test_uncertain_worker_outcome_blocks_model_mutation_until_recovery(self):
        transport = Mock()
        transport.run.return_value = {"outcome": "unknown", "submitted": True, "error": "transport lost"}
        chat = self.chat(transport)
        result = chat.turn("hello")
        self.assertEqual(chat.store.read(result["session_id"])["messages"][-1]["status"], "unknown")
        with self.assertRaises(InferenceUnresolved):
            with model_access(self.config.state_dir, exclusive=True):
                pass
        with model_access(self.config.state_dir, exclusive=True, inference_recovery=True):
            self.assertEqual(len(reconcile_inference(self.config.state_dir)), 1)
            reconcile_inference(self.config.state_dir, confirm_stopped=True)
        with model_access(self.config.state_dir, exclusive=True):
            pass

    def test_context_failure_preserves_history_and_no_unresolved_request(self):
        transport = Mock()
        transport.run.return_value = {"outcome": "failed", "submitted": False, "error": "context allowance exceeds window"}
        chat = self.chat(transport)
        chat.turn("keep this")
        self.assertEqual(chat.store.history(chat.session_id)[0]["content"], "keep this")
        self.assertFalse(list((Path(self.config.state_dir) / "inference-requests").glob("*.json")))

    def test_owned_worker_streams_and_confirms_cancellation(self):
        script = self.root / "worker.py"
        script.write_text(WORKER)
        transport = ChatTransport(self.config, command=[sys.executable, str(script)])
        cancel = threading.Event()
        events = []
        def event(value):
            events.append(value)
            if value.get("event") == "delta":
                cancel.set()
        result = transport.run([{"role": "user", "content": "hello"}], "instance", event, cancel)
        self.assertEqual(result["outcome"], "interrupted")
        self.assertTrue(result["settled"])
        self.assertTrue(any(event.get("event") == "delta" for event in events))

    def test_conversation_writer_and_image_validation_prevent_side_effects(self):
        store = ChatStore(self.config.state_dir)
        self.addCleanup(store.close)
        identifier = store.create("instance")
        second = ChatStore(self.config.state_dir)
        self.addCleanup(second.close)
        with store.writer(identifier):
            with self.assertRaisesRegex(ValueError, "active response"):
                with second.writer(identifier):
                    pass
        invalid = self.root / "not-image.txt"
        invalid.write_text("not an image")
        with self.assertRaises(ValueError):
            store.import_image(invalid)
        self.assertEqual(list(store.attachments.iterdir()), [])

    def test_actual_terminal_without_codex_interrupts_and_reopens_saved_partial(self):
        worker = self.root / "worker.py"
        worker.write_text(WORKER)
        configuration = self.root / "config.json"
        configuration.write_text(json.dumps({"state_dir": self.config.state_dir, "model": "instance", "executable": "/absent/codex"}))
        program = '''import sys
from unittest.mock import Mock,patch
from local_harness.chat_transport import ChatTransport
from local_harness.basic_chat import run_chat
from local_harness.config import saved_settings
manager=Mock();manager.state.return_value={'ready':True,'identifier':'instance'}
with patch('local_harness.basic_chat.ModelManager',return_value=manager),patch('local_harness.basic_chat.ChatTransport',side_effect=lambda config:ChatTransport(config,command=[sys.executable,sys.argv[2]])):
 raise SystemExit(run_chat(saved_settings(sys.argv[1])))
'''
        master, slave = pty.openpty()
        process = subprocess.Popen([sys.executable, "-c", program, str(configuration), str(worker)], stdin=slave, stdout=slave, stderr=slave)
        os.close(slave)
        output = b""
        def read_until(marker):
            nonlocal output
            deadline = time.monotonic() + 8
            while marker not in output and time.monotonic() < deadline:
                if select.select([master], [], [], .1)[0]:
                    try:
                        output += os.read(master, 65536)
                    except OSError:
                        break
            self.assertIn(marker, output, output.decode(errors="replace"))
        try:
            read_until(b"you> ")
            os.write(master, b"hello\n")
            read_until(b"partial answer")
            os.kill(process.pid, signal.SIGINT)
            read_until(b"Reply saved as interrupted")
            identifier = re.search(rb"Conversation ([0-9a-f-]{36})", output).group(1)
            os.write(master, b"/resume " + identifier + b"\n")
            read_until(b"assistant (interrupted): partial answer")
            os.write(master, b"/quit\n")
            self.assertEqual(process.wait(timeout=5), 0)
            store = ChatStore(self.config.state_dir)
            try:
                self.assertEqual(store.read(identifier.decode())["messages"][-1]["status"], "interrupted")
            finally:
                store.close()
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)
            os.close(master)


if __name__ == "__main__":
    unittest.main()
