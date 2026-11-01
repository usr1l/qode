"""Optional real Codex TUI checks against an isolated fake local provider.

Set CODEX_NATIVE_TEST_EXECUTABLE to the Linux Codex executable under test.
No downloaded models, personal configuration, or external services are used.
"""

import http.server
import base64
from dataclasses import replace
import json
import os
from pathlib import Path
import re
import select
import signal
import shlex
import struct
import sys
import tempfile
import threading
import time
import traceback
import unittest
from unittest.mock import patch
from test_codex_runtime import native_test_image

if sys.platform == "linux":
    import fcntl
    import pty
    import termios

from local_harness import Runtime, RuntimeConfig
from local_harness.network import NetworkPolicy
from local_harness.state import browser_server_lease
from server import HarnessServer


class FakeTerminalProvider:
    """Serve deterministic turns, including a stream that only cancellation ends."""

    def __init__(self, canary, *, interrupt=False, answer=None):
        self.requests = []
        self.canary = canary
        self.interrupt = interrupt
        self.answer = answer
        self.streaming = threading.Event()
        self.disconnected = threading.Event()
        self.closed = threading.Event()
        owner = self

        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                owner.requests.append(request)
                tools = {tool.get("name") for tool in request.get("tools", [])}
                previous = [item for item in request.get("input", [])
                            if item.get("type") == "function_call_output"]
                if owner.interrupt and tools and not owner.streaming.is_set():
                    self.stream_until_cancelled()
                    return
                if not tools:
                    outputs = [owner.message("Fake session title")]
                elif callable(owner.answer):
                    outputs = owner.answer(request, tools, previous)
                elif owner.answer is not None:
                    outputs = [owner.message(owner.answer)]
                elif owner.interrupt:
                    outputs = [owner.message("QODE_AFTER_INTERRUPT_OK")]
                elif previous:
                    outputs = [owner.message("QODE_NATIVE_TOOLS_OK")]
                else:
                    outputs = owner.native_command_call(tools)
                events = owner.events(outputs)
                body = b"".join(owner.encode(event) for event in events)
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def stream_until_cancelled(self):
                item = owner.message("")
                item["status"] = "in_progress"
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                try:
                    for event in [
                        {"type": "response.created", "response": {
                            "id": "resp_stream", "object": "response",
                            "status": "in_progress", "output": [],
                        }},
                        {"type": "response.output_item.added", "output_index": 0, "item": item},
                        {"type": "response.output_text.delta", "item_id": item["id"],
                         "output_index": 0, "content_index": 0, "delta": "QODE_INTERRUPT_PARTIAL"},
                    ]:
                        self.wfile.write(owner.encode(event))
                    self.wfile.flush()
                    owner.streaming.set()
                    while not owner.closed.wait(0.05):
                        self.wfile.write(b": waiting for native cancellation\n\n")
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    owner.disconnected.set()

        self.server = Server(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.endpoint = f"http://127.0.0.1:{self.server.server_port}/v1"

    @staticmethod
    def message(text):
        return {"id": "msg_fake", "type": "message", "role": "assistant", "status": "completed",
                "content": [{"type": "output_text", "text": text, "annotations": []}]}

    @staticmethod
    def encode(event):
        return ("event: " + event["type"] + "\ndata: " + json.dumps(event) + "\n\n").encode()

    @staticmethod
    def events(outputs):
        response = {"id": "resp_fake", "object": "response", "status": "completed", "output": outputs,
                    "usage": {"input_tokens": 10, "output_tokens": 4, "total_tokens": 14}}
        events = [{"type": "response.created", "response": dict(response, status="in_progress", output=[])}]
        for index, item in enumerate(outputs):
            events.extend([
                {"type": "response.output_item.added", "output_index": index, "item": item},
                {"type": "response.output_item.done", "output_index": index, "item": item},
            ])
        events.append({"type": "response.completed", "response": response})
        return events

    def native_command_call(self, tools):
        command = "printf QODE_NATIVE_TOOL_OUTPUT > " + shlex.quote(str(self.canary)) + "; pwd"
        return self.command_call(tools, command)

    @staticmethod
    def command_call(tools, command):
        if "exec_command" in tools:
            name, arguments = "exec_command", {"cmd": command}
        elif "shell_command" in tools:
            name, arguments = "shell_command", {"command": command}
        else:
            name, arguments = "shell", {"command": ["/bin/sh", "-c", command]}
        return [{"id": "fc_exec", "type": "function_call", "call_id": "call_exec",
                 "name": name, "arguments": json.dumps(arguments)}]

    def close(self):
        self.closed.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


@unittest.skipUnless(sys.platform == "linux" and os.environ.get("CODEX_NATIVE_TEST_EXECUTABLE"),
                     "Optional Linux native TUI test against a fake provider")
class NativeTerminalTests(unittest.TestCase):
    def config(self, directory, endpoint):
        return RuntimeConfig(executable=os.environ["CODEX_NATIVE_TEST_EXECUTABLE"],
                             state_dir=str(Path(directory) / "state"), endpoint=endpoint,
                             network_mode="offline")

    def read_single_history(self, config):
        runtime = Runtime(config)
        try:
            threads = runtime.list_threads()["threads"]
            self.assertEqual(len(threads), 1)
            restored = runtime.read_thread(threads[0]["id"])
            return "\n".join(message["text"] for message in restored["messages"])
        finally:
            runtime.close()

    def run_tui(self, config, prompt, driver, *, ready_check=None, verify_tools=False, **terminal_options):
        """Launch the application wrapper with a controlling PTY and mocked readiness."""
        pid, master = pty.fork()
        if pid == 0:
            try:
                from local_harness.terminal import run_terminal

                os.environ.update(TERM="xterm-256color", COLUMNS="110", LINES="35")
                base = Path(config.state_dir).parent
                native_home = base / "fixture-home"
                native_home.mkdir(exist_ok=True)
                os.environ["HOME"] = str(native_home)
                os.chdir(base)
                from local_harness.state import prepare_state_directory
                codex_home = prepare_state_directory(config.state_dir) / "codex"
                codex_home.mkdir(exist_ok=True)
                native_config = codex_home / "config.toml"
                if not native_config.exists():
                    # Native user choices for this controlled tool fixture.
                    native_config.write_text('approval_policy = "never"\nsandbox_mode = "danger-full-access"\n'
                                             + '[projects.' + json.dumps(str(base)) + ']\ntrust_level = "trusted"\n')
                ready = {"configured": config.model, "identifier": config.model,
                         "connected": True, "loaded": True, "ready": True, "verified": True,
                         "context_tokens": config.context_tokens}
                with patch("local_harness.terminal.ModelManager.state", return_value=ready,
                           side_effect=ready_check):
                    if verify_tools:
                        from local_harness.harness_verification import verify_harness
                        result = verify_harness(config, "codex", tools=True)
                    else:
                        result = run_terminal(config, prompt=prompt, no_alt_screen=True, **terminal_options)
                sys.stdout.flush()
                sys.stderr.flush()
                os._exit(result or 0)
            except BaseException:
                traceback.print_exc()
                sys.stderr.flush()
                os._exit(1)
        fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", 35, 110, 0, 0))
        output = b""
        status = None
        finished = False
        deadline = time.monotonic() + 30  # Test cleanup only, not a generation deadline.
        try:
            while time.monotonic() < deadline:
                readable, _, _ = select.select([master], [], [], 0.1)
                if readable:
                    try:
                        chunk = os.read(master, 65536)
                    except OSError:
                        break
                    if not chunk:
                        break
                    output += chunk
                    for query, response in (
                        (b"\x1b[6n", b"\x1b[1;1R"),
                        (b"\x1b[?u", b"\x1b[?0u"),
                        (b"\x1b]11;?", b"\x1b]11;rgb:0000/0000/0000\x1b\\"),
                        (b"\x1b]10;?", b"\x1b]10;rgb:ffff/ffff/ffff\x1b\\"),
                    ):
                        if query in chunk:
                            os.write(master, response)
                driver(master, output)
                child, status = os.waitpid(pid, os.WNOHANG)
                if child:
                    finished = True
                    break
            if not finished:
                child, status = os.waitpid(pid, os.WNOHANG)
                finished = bool(child)
        finally:
            if not finished:
                # Stop this isolated PTY session, including any failed-test child runtime.
                try:
                    os.killpg(pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                _, status = os.waitpid(pid, 0)
            os.close(master)
        self.assertEqual(status, 0, output.decode(errors="replace")[-12000:])
        plain = re.sub(rb"\x1b\[[0-?]*[ -/]*[@-~]", b"", output)
        self.assertIn(b"OpenAI Codex", plain)
        self.assertNotIn(b"Ask Qode to do anything", plain)
        return output

    @staticmethod
    def exit_after_answer(marker):
        state = {"quit_at": None, "second_interrupt": False}

        def driver(master, output):
            if marker in output and state["quit_at"] is None:
                os.write(master, b"\x03")
                state["quit_at"] = time.monotonic()
            elif (state["quit_at"] is not None and not state["second_interrupt"]
                  and time.monotonic() - state["quit_at"] > 0.4):
                os.write(master, b"\x03")
                state["second_interrupt"] = True
        return driver

    def test_native_tools_execute_and_keep_shared_history(self):
        with tempfile.TemporaryDirectory(prefix="qode-native-terminal-") as directory:
            canary = Path(directory) / "must-not-exist"
            provider = FakeTerminalProvider(canary)
            self.addCleanup(provider.close)
            config = self.config(directory, provider.endpoint)
            output = self.run_tui(config, "QODE_NATIVE_TOOLS_PROMPT",
                                  self.exit_after_answer(b"QODE_NATIVE_TOOLS_OK"))
            self.assertIn(b"QODE_NATIVE_TOOLS_OK", output)
            self.assertEqual(canary.read_text(), "QODE_NATIVE_TOOL_OUTPUT")
            self.assertTrue(provider.requests)
            for request in provider.requests:
                self.assertEqual(request["model"], config.model)
                self.assertEqual(request["temperature"], config.temperature)
                self.assertLessEqual(request["max_output_tokens"], config.max_output_tokens)
            results = {item["call_id"]: item["output"] for request in provider.requests
                       for item in request.get("input", []) if item.get("type") == "function_call_output"}
            self.assertIn(directory, results["call_exec"])
            tools = {tool.get("name") for request in provider.requests for tool in request.get("tools", [])}
            self.assertTrue(tools.intersection({"exec_command", "shell_command", "shell"}))

            history = self.read_single_history(config)
            self.assertIn("QODE_NATIVE_TOOLS_PROMPT", history)
            self.assertIn("QODE_NATIVE_TOOLS_OK", history)

    def test_native_image_attachment_reaches_provider(self):
        with tempfile.TemporaryDirectory(prefix="qode-native-image-") as directory:
            image = Path(directory) / "supplied image.png"
            image.write_bytes(native_test_image())
            provider = FakeTerminalProvider(Path(directory) / "must-not-exist", answer="QODE_IMAGE_OK")
            self.addCleanup(provider.close)
            self.run_tui(self.config(directory, provider.endpoint), "Describe the supplied image.",
                         self.exit_after_answer(b"QODE_IMAGE_OK"), images=[image])
            images = [part["image_url"] for request in provider.requests for item in request.get("input", [])
                      if isinstance(item, dict) for part in item.get("content", [])
                      if isinstance(part, dict) and part.get("type") == "input_image"]
            self.assertTrue(images)
            self.assertTrue(all(base64.b64decode(url.split(",", 1)[1]) == image.read_bytes() for url in images))

    def test_explicit_verification_records_native_generation_and_file_tool_round_trip(self):
        with tempfile.TemporaryDirectory(prefix="qode-native-verify-") as directory:
            provider = FakeTerminalProvider(Path(directory) / "unused")
            self.addCleanup(provider.close)
            fixtures = []

            def answer(request, tools, previous):
                body = json.dumps(request)
                marker = re.search(r"QODE_VERIFY_[a-f0-9]{32}", body).group()
                secret = re.search(r"QODE_FILE_[a-f0-9]{32}", json.dumps(previous))
                if secret:
                    return [provider.message(marker + " " + secret.group() + " QODE_VERIFICATION_FINISHED")]
                path = re.search(r"/tmp/qode-harness-probe-[^\s\\\"]+/read-probe.txt", body).group()
                fixtures.append(Path(path))
                return provider.command_call(tools, "cat " + shlex.quote(path))

            provider.answer = answer
            config = self.config(directory, provider.endpoint)
            output = self.run_tui(config, None, self.exit_after_answer(b"QODE_VERIFICATION_FINISHED"), verify_tools=True)
            self.assertIn(b"Live probe passed", output)
            from local_harness.harness_evidence import read_evidence
            evidence = read_evidence(config, "codex")
            self.assertEqual(evidence["status"], "passed")
            self.assertEqual(evidence["capabilities"]["generation"], "passed")
            self.assertEqual(evidence["capabilities"]["tools"], "passed")
            self.assertTrue(fixtures)
            self.assertTrue(all(not path.exists() for path in fixtures))
            self.assertNotIn("QODE_FILE_", json.dumps(evidence))

    def test_two_terminals_and_browser_share_history_without_lifetime_lock(self):
        with tempfile.TemporaryDirectory(prefix="qode-native-multiclient-") as directory:
            provider = FakeTerminalProvider(Path(directory) / "must-not-exist", answer="QODE_MULTICLIENT_OK")
            self.addCleanup(provider.close)
            config = self.config(directory, provider.endpoint)
            runtime = Runtime(config)
            self.addCleanup(runtime.close)
            with browser_server_lease(config.state_dir):
                runtime.start()
                browser = HarnessServer(("127.0.0.1", 0), runtime, NetworkPolicy("offline"))
                worker = threading.Thread(target=browser.serve_forever, daemon=True)
                worker.start()
                state = {"second_started": False, "browser_completed": False}
                exit_first = self.exit_after_answer(b"QODE_MULTICLIENT_OK")
                exit_second = self.exit_after_answer(b"QODE_MULTICLIENT_OK")

                def second_driver(master, output):
                    if b"QODE_MULTICLIENT_OK" in output and not state["browser_completed"]:
                        # Both native terminals remain open while the HTTP client
                        # completes a third native session against the same state.
                        state["browser_completed"] = True
                        import urllib.request
                        origin = f"http://127.0.0.1:{browser.server_port}"
                        request = urllib.request.Request(origin + "/chat",
                            data=json.dumps({"prompt": "QODE_BROWSER_THIRD_SESSION"}).encode(),
                            headers={"Content-Type": "application/json", "Origin": origin})
                        with urllib.request.urlopen(request, timeout=15) as response:
                            result = json.load(response)
                        self.assertEqual(result["text"], "QODE_MULTICLIENT_OK")
                    exit_second(master, output)

                def first_driver(master, output):
                    if b"QODE_MULTICLIENT_OK" in output and not state["second_started"]:
                        state["second_started"] = True
                        second_config = replace(config, context_tokens=65536, max_output_tokens=16384)
                        self.run_tui(second_config, "QODE_SECOND_TERMINAL", second_driver)
                    exit_first(master, output)

                try:
                    self.run_tui(config, "QODE_FIRST_TERMINAL", first_driver)
                    self.assertTrue(state["second_started"])
                    self.assertTrue(state["browser_completed"])
                    threads = runtime.list_threads()["threads"]
                    self.assertEqual(len(threads), 3)
                    histories = [runtime.read_thread(thread["id"]) for thread in threads]
                    joined = "\n".join(message["text"] for history in histories for message in history["messages"])
                    for prompt in ("QODE_FIRST_TERMINAL", "QODE_SECOND_TERMINAL", "QODE_BROWSER_THIRD_SESSION"):
                        self.assertIn(prompt, joined)
                    self.assertEqual({request["max_output_tokens"] for request in provider.requests}, {4096, 16384})
                    self.assertEqual(list((Path(config.state_dir) / "tmp").glob("qode-models-*.json")), [])
                finally:
                    browser.shutdown()
                    browser.server_close()
                    worker.join(2)

    def test_native_ctrl_c_cancels_provider_and_continues_same_session(self):
        with tempfile.TemporaryDirectory(prefix="qode-native-interrupt-") as directory:
            provider = FakeTerminalProvider(Path(directory) / "must-not-exist", interrupt=True)
            self.addCleanup(provider.close)
            config = self.config(directory, provider.endpoint)
            state = {"interrupt_at": None, "typed_at": None, "continued": False}
            exit_driver = self.exit_after_answer(b"QODE_AFTER_INTERRUPT_OK")

            def driver(master, output):
                if b"QODE_INTERRUPT_PARTIAL" in output and state["interrupt_at"] is None:
                    os.write(master, b"\x03")
                    state["interrupt_at"] = time.monotonic()
                if (state["interrupt_at"] is not None and state["typed_at"] is None
                        and time.monotonic() - state["interrupt_at"] > 0.6
                        and provider.disconnected.is_set()):
                    from local_harness.coordination import model_access
                    from local_harness.inference_state import reconcile_inference
                    with model_access(config.state_dir, exclusive=True, inference_recovery=True):
                        reconcile_inference(config.state_dir, confirm_stopped=True)
                    os.write(master, b"QODE_CONTINUE_AFTER_INTERRUPT")
                    state["typed_at"] = time.monotonic()
                if (state["typed_at"] is not None and not state["continued"]
                        and time.monotonic() - state["typed_at"] > 0.3):
                    # Separate Enter from the text burst so native paste detection
                    # treats it as submission, not a newline within pasted text.
                    os.write(master, b"\r")
                    state["continued"] = True
                exit_driver(master, output)

            output = self.run_tui(config, "QODE_START_INTERRUPT", driver)
            self.assertTrue(provider.disconnected.is_set(), "Native interruption must cancel the upstream stream")
            self.assertTrue(state["continued"], "The same terminal must accept another prompt")
            self.assertIn(b"QODE_AFTER_INTERRUPT_OK", output)
            chat_requests = [request for request in provider.requests if request.get("tools")]
            self.assertEqual(len(chat_requests), 2)
            self.assertIn("QODE_CONTINUE_AFTER_INTERRUPT", json.dumps(chat_requests[-1]["input"]))
            history = self.read_single_history(config)
            self.assertIn("QODE_START_INTERRUPT", history)
            self.assertIn("QODE_CONTINUE_AFTER_INTERRUPT", history)
            self.assertIn("QODE_AFTER_INTERRUPT_OK", history)

    def test_native_cancel_during_readiness_does_not_start_upstream_turn(self):
        with tempfile.TemporaryDirectory(prefix="qode-native-readiness-") as directory:
            provider = FakeTerminalProvider(Path(directory) / "must-not-exist",
                                            answer="QODE_READINESS_CONTINUE_OK")
            self.addCleanup(provider.close)
            config = self.config(directory, provider.endpoint)
            # File markers survive a fixture child being interrupted or killed;
            # a multiprocessing condition can retain a dead child's lock.
            entered = Path(directory) / "readiness-entered"
            release = Path(directory) / "readiness-release"
            state = {"interrupted": False, "released_at": None, "typed_at": None,
                     "submitted": False, "before_continue": None}
            exit_driver = self.exit_after_answer(b"QODE_READINESS_CONTINUE_OK")

            def readiness(*args, **kwargs):
                if not entered.exists():
                    entered.touch()
                    deadline = time.monotonic() + 20
                    while not release.exists():
                        if time.monotonic() >= deadline:
                            raise AssertionError("Test did not release the readiness check")
                        time.sleep(.01)
                return {"ready": True}

            def driver(master, output):
                if entered.exists() and not state["interrupted"]:
                    os.write(master, b"\x03")
                    state["interrupted"] = True
                if (b"Conversation interrupted" in output and state["released_at"] is None):
                    release.touch()
                    state["released_at"] = time.monotonic()
                if (state["released_at"] is not None and state["typed_at"] is None
                        and time.monotonic() - state["released_at"] > 0.5):
                    state["before_continue"] = list(provider.requests)
                    os.write(master, b"QODE_CONTINUE_AFTER_READINESS")
                    state["typed_at"] = time.monotonic()
                if (state["typed_at"] is not None and not state["submitted"]
                        and time.monotonic() - state["typed_at"] > 0.3):
                    os.write(master, b"\r")
                    state["submitted"] = True
                exit_driver(master, output)

            try:
                output = self.run_tui(config, "QODE_CANCEL_DURING_READINESS", driver,
                                      ready_check=readiness)
            finally:
                release.touch()
            self.assertTrue(state["interrupted"])
            self.assertTrue(state["submitted"])
            self.assertIsNotNone(state["before_continue"])
            # Native Codex can independently generate a local session title.
            # This assertion concerns cancellation of the agent turn itself.
            self.assertFalse([request for request in state["before_continue"] if request.get("tools")],
                             "A cancelled readiness check must not start an agent turn")
            self.assertIn(b"QODE_READINESS_CONTINUE_OK", output)
            chat_requests = [request for request in provider.requests if request.get("tools")]
            self.assertEqual(len(chat_requests), 1)
            self.assertIn("QODE_CONTINUE_AFTER_READINESS", json.dumps(chat_requests[0]["input"]))

    def test_native_resumes_browser_created_conversation_by_id(self):
        with tempfile.TemporaryDirectory(prefix="qode-native-resume-") as directory:
            provider = FakeTerminalProvider(Path(directory) / "must-not-exist",
                                            answer="QODE_BROWSER_SEED_OK")
            self.addCleanup(provider.close)
            config = self.config(directory, provider.endpoint)
            runtime = Runtime(config)
            try:
                seed = runtime.chat("QODE_BROWSER_SEED_PROMPT")
            finally:
                runtime.close()
            provider.answer = "QODE_NATIVE_RESUMED_OK"
            resume_choice = {"seen_at": None, "answered": False}
            exit_driver = self.exit_after_answer(b"QODE_NATIVE_RESUMED_OK")

            def driver(master, output):
                if b"Working directory" in output and resume_choice["seen_at"] is None:
                    resume_choice["seen_at"] = time.monotonic()
                if (resume_choice["seen_at"] is not None and not resume_choice["answered"]
                        and time.monotonic() - resume_choice["seen_at"] > 0.3):
                    os.write(master, b"\r")  # Native Codex asks which directory to resume in.
                    resume_choice["answered"] = True
                exit_driver(master, output)

            output = self.run_tui(config, "QODE_TERMINAL_RESUME_PROMPT",
                                  driver,
                                  resume=True, session_id=seed["session_id"])
            self.assertIn(b"QODE_NATIVE_RESUMED_OK", output)
            history = self.read_single_history(config)
            self.assertIn("QODE_BROWSER_SEED_PROMPT", history)
            self.assertIn("QODE_TERMINAL_RESUME_PROMPT", history)
            chat_requests = [request for request in provider.requests if request.get("tools")]
            self.assertEqual(len(chat_requests), 2)
            self.assertIn("QODE_BROWSER_SEED_PROMPT", json.dumps(chat_requests[-1]["input"]))
            self.assertIn("QODE_TERMINAL_RESUME_PROMPT", json.dumps(chat_requests[-1]["input"]))


if __name__ == "__main__":
    unittest.main()
