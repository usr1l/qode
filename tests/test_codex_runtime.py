"""Protocol tests use a fake executable; optional native tests use a fake provider.

CODEX_NATIVE_TEST_EXECUTABLE=/path/to/codex enables native compatibility verification.
Neither test family connects to a model service.
"""

import base64
import http.client
import http.server
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
import select
import socket
import struct
import zlib
from unittest.mock import patch

from local_harness import Runtime, RuntimeConfig
from local_harness.runtime import (
    BusyError, CancelledError, ConfigurationError, DISABLED_FEATURES,
    HarnessError,
)
from local_harness.relay import LocalResponsesAdapter, leading_instructions


def native_test_image():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + chunk(b"IEND", b""))


FAKE_CODEX = r'''#!/usr/bin/python3
import json, os, pathlib, sys, time, uuid
if "--version" in sys.argv:
    print("codex-cli 0.163.0"); sys.exit()
if "features" in sys.argv:
    for name in FEATURES: print(name, "stable", "false")
    sys.exit()
home = pathlib.Path(os.environ["CODEX_HOME"])
def emit(value):
    print(json.dumps(value), flush=True)
def notification(method, params):
    emit({"method": method, "params": params})
for line in sys.stdin:
    value = json.loads(line)
    with (home / "requests.jsonl").open("a") as f: f.write(line)
    method = value.get("method")
    params = value.get("params", {})
    if method == "initialize":
        result = {"userAgent": "fake"}
    elif method is None and value.get("id") == 100:
        if value['result']['decision'] == 'cancel':
            notification("turn/completed", {"threadId": sid, "turn": {"id": turn_id, "status": "interrupted", "items": []}})
            continue
        item = {"id": "answer", "type": "agentMessage", "text": value['result']['decision'], "phase": "final_answer"}
        notification("item/completed", {"threadId": sid, "turnId": turn_id, "item": item})
        notification("turn/completed", {"threadId": sid, "turn": {"id": turn_id, "status": "completed", "items": [item]}})
        continue
    elif method == "thread/start":
        sid = str(uuid.uuid4()); (home / sid).write_text("session")
        result = {"thread": {"id": sid}}
    elif method == "thread/resume":
        sid = params["threadId"]
        if not (home / sid).exists():
            emit({"id": value["id"], "error": {"code": -1, "message": "Session not found"}}); continue
        result = {"thread": {"id": sid}}
    elif method in ("thread/list", "thread/read"):
        def thread(sid):
            return {"id": sid, "preview": "Earlier prompt", "cwd": os.getcwd(), "modelProvider": "local_harness",
                    "turns": [{"status": "completed", "items": [
                        {"type": "userMessage", "content": [{"type": "text", "text": "Earlier prompt"}]},
                        {"type": "agentMessage", "text": "ANSWER"}]}]}
        if method == "thread/list":
            result = {"data": [thread(p.name) for p in home.iterdir() if len(p.name) == 36], "nextCursor": None}
        elif (home / params["threadId"]).exists():
            result = {"thread": thread(params["threadId"])}
        else:
            emit({"id": value["id"], "error": {"message": "Conversation not found"}}); continue
    elif method == "turn/interrupt":
        emit({"id": value["id"], "result": {}})
        notification("turn/completed", {"threadId": sid, "turn": {"id": turn_id, "status": "interrupted", "items": []}})
        continue
    elif method == "turn/start":
        prompt = params["input"][0]["text"]
        turn_id = str(uuid.uuid4())
        if prompt == "START_RACE":
            time.sleep(0.3)
        emit({"id": value["id"], "result": {"turn": {"id": turn_id}}})
        if prompt in ("HANG", "START_RACE"):
            notification("item/agentMessage/delta", {"threadId": sid, "turnId": turn_id, "itemId": "answer", "delta": "Partial answer"})
            continue
        if prompt == "IGNORE_INTERRUPT":
            time.sleep(30); continue
        if prompt == "SLOW":
            time.sleep(0.4)
        if prompt == "BADJSON":
            print("not json", flush=True); continue
        if prompt == "EOF":
            sys.exit()
        if prompt == "DENIED":
            emit({"id": 100, "method": "item/commandExecution/requestApproval", "params": {}}); continue
        if prompt in ("APPROVAL", "FILE_APPROVAL", "WRONG_APPROVAL"):
            emit({"id": 100, "method": "item/fileChange/requestApproval" if prompt == "FILE_APPROVAL" else "item/commandExecution/requestApproval",
                  "params": {"threadId": sid if prompt != "WRONG_APPROVAL" else "other-thread", "turnId": turn_id,
                             "itemId": "proposed", "command": "echo '<untrusted>'", "cwd": os.getcwd(),
                             "grantRoot": "/fixture/outside", "reason": "Fixture request"}})
            continue
        item = {"id": "answer", "type": "agentMessage", "text": "ANSWER", "phase": "final_answer"}
        if prompt == "ACTION":
            item = {"id": "bad", "type": "fileChange"}
        notification("item/completed", {"threadId": sid, "turnId": turn_id, "item": item})
        notification("thread/tokenUsage/updated", {"tokenUsage": {"total": {"totalTokens": 12}}})
        notification("turn/completed", {"threadId": sid, "turn": {
            "id": turn_id, "status": "failed" if prompt == "FAIL" else "completed",
            "error": {"message": "fake provider failure"}, "items": [item]}})
        continue
    else:
        continue
    emit({"id": value["id"], "result": result})
'''


class ConfigTests(unittest.TestCase):
    def test_file_env_precedence_and_no_write(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            original = json.dumps({"model": "file-model", "max_output_tokens": 8192, "permission_mode": "read-only"})
            path.write_text(original)
            with patch.dict(os.environ, {"LOCAL_LLM_MODEL": "env-model", "LOCAL_LLM_MAX_OUTPUT_TOKENS": "16384", "LOCAL_HARNESS_PERMISSION_MODE": "default"}, clear=True):
                config = RuntimeConfig.from_env(path)
            self.assertEqual(config.model, "env-model")
            self.assertEqual(config.max_output_tokens, 16384)
            self.assertEqual(config.permission_mode, "default")
            self.assertEqual(path.read_text(), original)

    def test_reject_unknown_remote_and_invalid(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text('{"unknown": true}')
            with self.assertRaises(ValueError):
                RuntimeConfig.from_env(path)
        for kwargs in ({"endpoint": "https://api.openai.com/v1"}, {"endpoint": "http://8.8.8.8/v1"},
                       {"endpoint": "http://localhost:1234/v1?key=x"}, {"max_output_tokens": 16385},
                       {"context_tokens": True}, {"context_tokens": 262145}, {"network_mode": "online"},
                       {"context_tokens": 512}, {"max_output_tokens": True}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                RuntimeConfig(**kwargs)
        self.assertEqual(RuntimeConfig(endpoint="http://172.17.240.1:1234/v1/").endpoint, "http://172.17.240.1:1234/v1")

    def test_output_reserve_and_removed_deadline_settings(self):
        self.assertEqual(RuntimeConfig().max_output_tokens, 4096)
        from local_harness.runtime import codex_context
        self.assertEqual(codex_context(RuntimeConfig())[1], 24985)
        for context, output, expected in ((32768, 16384, 12697), (65536, 16384, 43827),
                                          (131072, 16384, 106086), (262144, 16384, 230604),
                                          (8192, 1024, 4710)):
            config = RuntimeConfig(context_tokens=context, max_output_tokens=output)
            self.assertEqual(codex_context(config)[1], expected)
        with self.assertRaises(ConfigurationError):
            codex_context(RuntimeConfig(context_tokens=8192))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text('{"timeout_seconds": 180}')
            self.assertEqual(RuntimeConfig.from_env(path).max_output_tokens, 4096)
            self.assertIn("timeout_seconds", path.read_text())

    def test_qwen_instruction_normalization_preserves_history_and_order(self):
        payload = {"instructions": "Original instructions", "input": [
            {"type": "message", "role": "developer", "content": [{"type": "input_text", "text": "Original policy"}]},
            {"type": "message", "role": "user", "content": "Remember a code"},
            {"type": "reasoning", "content": [{"type": "reasoning_text", "text": "Reasoning history"}]},
            {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "READY"}]},
            {"type": "message", "role": "developer", "content": [{"type": "input_text", "text": "Updated policy"}]},
            {"type": "message", "role": "user", "content": "Recall it"},
        ]}
        original = json.dumps(payload)
        normalized = leading_instructions(payload)
        self.assertEqual(normalized["instructions"], "Original instructions\n\nOriginal policy\n\nUpdated policy")
        self.assertEqual(normalized["input"], [payload["input"][i] for i in (1, 2, 3, 5)])
        self.assertEqual(json.dumps(payload), original)
        self.assertEqual(leading_instructions(normalized), normalized)
        with self.assertRaises(ValueError):
            leading_instructions({"input": [{"role": "developer", "content": [{"type": "input_image"}]}]})


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.executable = self.base / "codex"
        self.executable.write_text(FAKE_CODEX.replace("if \"--version\"", "FEATURES = " + repr(DISABLED_FEATURES) + "\nif \"--version\""))
        self.executable.chmod(0o700)
        self.runtime = Runtime(RuntimeConfig(executable=str(self.executable), state_dir=str(self.base / "state"), permission_mode="read-only"))

    def requests(self):
        return [json.loads(line) for line in (self.base / "state/codex/requests.jsonl").read_text().splitlines()]

    def test_start_does_not_start_turn_and_session_resume_is_native(self):
        self.assertTrue(self.runtime.start()["ready"])
        self.assertFalse(any(row["method"] == "turn/start" for row in self.requests()))
        first = self.runtime.chat("hello", instructions="Be brief")
        self.runtime.set_model("another-q4")
        self.runtime.set_reasoning_effort("none")
        second = self.runtime.chat("again", session_id=first["session_id"])
        self.assertEqual(first["text"], "ANSWER")  # Item snapshots are not duplicated.
        self.assertEqual(second["session_id"], first["session_id"])
        turns = [row["params"] for row in self.requests() if row["method"] == "turn/start"]
        self.assertEqual(len(turns), 2)
        self.assertEqual(turns[1]["collaborationMode"]["settings"]["model"], "another-q4")
        self.assertEqual(turns[1]["effort"], "none")
        self.assertEqual(self.runtime.status()["reasoning_effort"], "none")
        with self.assertRaises(ValueError):
            self.runtime.set_model("invalid-effort-model", reasoning_effort="")
        self.assertEqual(self.runtime.status()["model"], "another-q4")
        self.assertTrue(all(row["environments"] == [] for row in turns))
        self.assertTrue(all(row["sandboxPolicy"] == {"type": "readOnly", "networkAccess": False} for row in turns))
        self.assertTrue(any(row["method"] == "thread/resume" for row in self.requests()))
        self.assertEqual(self.runtime.status()["session_id"], first["session_id"])

    def test_failure_malformed_protocol_and_actions_fail_closed(self):
        for prompt in ("FAIL", "BADJSON", "EOF", "DENIED", "ACTION"):
            with self.subTest(prompt=prompt):
                with self.assertRaises(HarnessError) as raised:
                    self.runtime.chat(prompt)
                self.assertTrue(raised.exception.session_id)
                self.assertFalse(self.runtime.status()["busy"])
                self.assertIsNone(self.runtime._process)
        self.assertEqual(self.runtime.chat("recovered")["text"], "ANSWER")

    def test_permission_presets_reach_new_and_resumed_native_turns(self):
        self.assertEqual(RuntimeConfig().permission_mode, "full-access")
        for invalid in ("full", None, [], "workspace-write"):
            with self.assertRaises(ValueError):
                RuntimeConfig(permission_mode=invalid)
        sid = None
        for mode, sandbox, approval, policy_type in [
                ("full-access", "danger-full-access", "never", "dangerFullAccess"),
                ("default", "workspace-write", "on-request", "workspaceWrite"),
                ("read-only", "read-only", "on-request", "readOnly")]:
            self.runtime.set_permission_mode(mode)
            sid = self.runtime.chat("hello", session_id=sid)["session_id"]
            rows = self.requests()
            thread = [row['params'] for row in rows if row.get('method') in ('thread/start', 'thread/resume')][-1]
            turn = [row['params'] for row in rows if row.get('method') == 'turn/start'][-1]
            self.assertEqual((thread['sandbox'], thread['approvalPolicy']), (sandbox, approval))
            self.assertEqual((turn['sandboxPolicy']['type'], turn['approvalPolicy']), (policy_type, approval))
            self.assertEqual(turn['environments'], [], 'Permission changes must not enable tools')
            self.assertEqual(self.runtime.status()['permission_mode'], mode)
            self.assertFalse(self.runtime.status()['tools_enabled'])

    def test_scoped_approval_decisions_and_cancellation(self):
        for prompt, decision in [('APPROVAL', 'accept'), ('FILE_APPROVAL', 'decline'), ('APPROVAL', 'cancel')]:
            with self.subTest(prompt=prompt, decision=decision):
                results, errors = [], []
                def chat():
                    try:
                        results.append(self.runtime.chat(prompt))
                    except HarnessError as exc:
                        errors.append(exc)
                worker = threading.Thread(target=chat, daemon=True); worker.start()
                try:
                    deadline = time.monotonic() + 3
                    while not self.runtime.status()['approvals'] and time.monotonic() < deadline:
                        time.sleep(.01)
                    requests = self.runtime.status()['approvals']
                    self.assertTrue(requests)
                    self.assertTrue(worker.is_alive(), 'Approval must wait for an explicit decision')
                    with self.assertRaises(BusyError):
                        self.runtime.set_permission_mode('full-access')
                    with self.assertRaises(BusyError):
                        self.runtime.resolve_approval('stale-id', 'accept')
                    self.runtime.resolve_approval(requests[0]['id'], decision)
                finally:
                    worker.join(3)
                    if worker.is_alive():
                        self.runtime.cancel(); worker.join(3)
                self.assertFalse(worker.is_alive())
                if decision == 'cancel':
                    self.assertIsInstance(errors[0], CancelledError)
                else:
                    self.assertFalse(errors)
                    self.assertEqual(results[0]['text'], decision)
                self.assertEqual(self.runtime.status()['approvals'], [])
                with self.assertRaises(BusyError):
                    self.runtime.resolve_approval(requests[0]['id'], 'accept')
        with self.assertRaises(HarnessError):
            self.runtime.chat('WRONG_APPROVAL')
        self.runtime.set_permission_mode('full-access')
        self.assertEqual(self.runtime.chat('APPROVAL')['text'], 'accept')

    def test_history_lists_and_reads_native_messages_without_new_turns(self):
        first = self.runtime.chat("hello")
        before = len([row for row in self.requests() if row["method"] == "turn/start"])
        result = self.runtime.list_threads()
        self.assertEqual(result["threads"][0]["id"], first["session_id"])
        restored = self.runtime.read_thread(first["session_id"])
        self.assertEqual([message["text"] for message in restored["messages"]], ["Earlier prompt", "ANSWER"])
        self.assertEqual(before, len([row for row in self.requests() if row["method"] == "turn/start"]))
        params = next(row["params"] for row in self.requests() if row["method"] == "thread/list")
        self.assertEqual(params["modelProviders"], ["local_harness"])
        self.assertNotIn("cwd", params)  # Include native terminals opened in other projects.
        for invalid in ("../../other", "https://example.com", "not-a-uuid"):
            with self.assertRaises(ValueError):
                self.runtime.read_thread(invalid)
        with self.assertRaises(HarnessError):
            self.runtime.read_thread("00000000-0000-0000-0000-000000000000")
        with patch.object(self.runtime, "_history_request", return_value={"thread": {
                "id": first["session_id"], "cwd": "/other", "modelProvider": "local_harness"}}):
            self.assertEqual(self.runtime.read_thread(first["session_id"])["id"], first["session_id"])
        with patch.object(self.runtime, "_history_request", return_value={"thread": {
                "id": first["session_id"], "cwd": "/other", "modelProvider": "openai"}}):
            with self.assertRaises(HarnessError):
                self.runtime.read_thread(first["session_id"])

    def test_generation_outlives_startup_timeout(self):
        self.runtime.start()
        with patch("local_harness.runtime.STARTUP_TIMEOUT_SECONDS", 0.15):
            self.assertEqual(self.runtime.chat("SLOW")["text"], "ANSWER")

    def test_cancel_and_concurrency(self):
        errors = []
        def turn():
            try:
                self.runtime.chat("HANG")
            except Exception as exc:
                errors.append(exc)
        worker = threading.Thread(target=turn)
        worker.start()
        deadline = time.monotonic() + 3
        while (self.runtime.status().get("active_progress") or {}).get("events", 0) < 1 and time.monotonic() < deadline:
            time.sleep(0.01)
        with self.assertRaises(BusyError):
            self.runtime.chat("overlap")
        with self.assertRaises(BusyError):
            self.runtime.set_network_access(True)
        # Advance elapsed time past both retired 180/600-second limits.
        clock = time.monotonic
        with patch("local_harness.runtime.time.monotonic", side_effect=lambda: clock() + 7200):
            time.sleep(0.2)
            self.assertTrue(worker.is_alive())
            self.assertTrue(self.runtime.status()["busy"])
        self.assertTrue(self.runtime.cancel())
        worker.join(timeout=3)
        self.assertFalse(worker.is_alive())
        self.assertIsInstance(errors[0], CancelledError)
        self.assertEqual(errors[0].interruption, "native")
        self.assertEqual(errors[0].partial_text, "Partial answer")
        self.assertTrue(errors[0].session_id)
        self.assertFalse(self.runtime.cancel())
        resumed = self.runtime.chat("continue", session_id=errors[0].session_id)
        self.assertEqual(resumed["session_id"], errors[0].session_id)
        interrupts = [row for row in self.requests() if row["method"] == "turn/interrupt"]
        self.assertEqual(len(interrupts), 1)
        self.assertEqual(interrupts[0]["params"]["threadId"], errors[0].session_id)

    def test_cancel_during_turn_start_and_unresponsive_fallback(self):
        for prompt, expected in (("START_RACE", "native"), ("IGNORE_INTERRUPT", "terminated")):
            with self.subTest(prompt=prompt), patch("local_harness.runtime.INTERRUPT_GRACE_SECONDS", 0.6):
                errors = []
                def turn():
                    try:
                        self.runtime.chat(prompt)
                    except Exception as exc:
                        errors.append(exc)
                worker = threading.Thread(target=turn)
                worker.start()
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    if (self.base / "state/codex/requests.jsonl").exists() and any(
                        r.get("method") == "turn/start" and r["params"]["input"][0]["text"] == prompt
                        for r in self.requests()
                    ):
                        break
                    time.sleep(0.01)
                self.runtime.cancel()
                worker.join(3)
                self.assertFalse(worker.is_alive())
                self.assertIsInstance(errors[0], CancelledError)
                self.assertEqual(errors[0].interruption, expected)
                self.assertFalse(self.runtime.status()["busy"])

    def test_close_waits_for_native_interruption(self):
        errors = []
        def turn():
            try:
                self.runtime.chat("HANG")
            except Exception as exc:
                errors.append(exc)
        worker = threading.Thread(target=turn)
        worker.start()
        deadline = time.monotonic() + 3
        while (self.runtime.status().get("active_progress") or {}).get("events", 0) < 1 and time.monotonic() < deadline:
            time.sleep(0.01)
        self.runtime.close()
        worker.join(1)
        self.assertFalse(worker.is_alive())
        self.assertEqual(errors[0].interruption, "native")
        self.assertIsNone(self.runtime._process)
        self.assertFalse(self.runtime.status()["busy"])

    def test_pre_cancelled_external_event_prevents_startup_and_turn(self):
        cancelled = threading.Event()
        cancelled.set()
        with patch.object(self.runtime, "start") as start:
            with self.assertRaises(CancelledError) as raised:
                self.runtime.chat("Do not submit", cancel_event=cancelled)
        start.assert_not_called()
        self.assertEqual(raised.exception.status_code, 409)
        self.assertTrue(cancelled.is_set())
        self.assertFalse(self.runtime.status()["busy"])
        self.assertIsNone(self.runtime._process)
        self.assertFalse((self.base / "state/codex/requests.jsonl").exists())
        self.assertEqual(self.runtime.chat("next ordinary turn")["text"], "ANSWER")
        self.assertTrue(cancelled.is_set())

    def test_supplied_image_and_network_policy(self):
        image = b"\x89PNG\r\n\x1a\n" + b"fake"
        self.runtime.set_network_access(True)
        self.runtime.chat("Describe", images=["data:image/png;base64," + base64.b64encode(image).decode()])
        turn = [row["params"] for row in self.requests() if row["method"] == "turn/start"][-1]
        self.assertEqual(turn["input"][1]["type"], "image")
        self.assertTrue(turn["sandboxPolicy"]["networkAccess"])
        for images in (["https://example.com/image.png"], ["data:image/jpeg;base64," + base64.b64encode(image).decode()]):
            with self.assertRaises(ValueError):
                self.runtime.chat("invalid", images=images)

    def test_other_codex_release_is_accepted_and_reported(self):
        self.executable.write_text(self.executable.read_text().replace("0.163.0", "0.166.0"))
        status = self.runtime.start()
        self.assertTrue(status["ready"])
        self.assertEqual(status["version"], "0.166.0")
        self.assertFalse(any(row["method"] == "turn/start" for row in self.requests()))

    def test_wrong_executable_identity_is_rejected(self):
        self.executable.write_text(self.executable.read_text().replace("codex-cli 0.163.0", "other-cli 0.166.0"))
        with self.assertRaises(ConfigurationError):
            self.runtime.start()
        self.assertFalse(self.runtime.status()["ready"])

    def test_foreign_state_is_rejected(self):
        other = self.base / "other"
        other.mkdir()
        (other / "config.toml").write_text("user config")
        with self.assertRaises(ConfigurationError):
            Runtime(RuntimeConfig(executable=str(self.executable), state_dir=str(other))).start()
        self.assertEqual((other / "config.toml").read_text(), "user config")

    def test_removed_feature_can_report_true_but_active_feature_cannot(self):
        original = self.executable.read_text()
        statement = 'for name in FEATURES: print(name, "stable", "false")'
        retired = 'for name in FEATURES: print(name, "removed" if name == "worktrees" else "stable", "true" if name == "worktrees" else "false")'
        self.executable.write_text(original.replace(statement, retired))
        self.assertTrue(self.runtime.start()["ready"])
        incompatible = Runtime(RuntimeConfig(executable=str(self.executable), state_dir=str(self.base / "incompatible")))
        try:
            self.executable.write_text(original.replace(statement, retired.replace('"removed"', '"stable"')))
            with self.assertRaisesRegex(ConfigurationError, "disabled action features: worktrees"):
                incompatible.start()
            self.assertFalse(incompatible.status()["ready"])
        finally:
            incompatible.close()

    def test_missing_feature_is_not_treated_as_removed(self):
        self.executable.write_text(self.executable.read_text().replace(
            'for name in FEATURES: print(name, "stable", "false")',
            'for name in FEATURES:\n        if name != "shell_tool": print(name, "stable", "false")'))
        with self.assertRaisesRegex(ConfigurationError, "disabled action features: shell_tool"):
            self.runtime.start()

    def test_failed_initialize_is_rejected_even_if_process_exits_successfully(self):
        self.executable.write_text(self.executable.read_text().replace(
            'result = {"userAgent": "fake"}',
            'emit({"id": value["id"], "error": {"message": "incompatible initialization"}}); continue'))
        with self.assertRaisesRegex(ConfigurationError, "initialization could not be verified"):
            self.runtime.start()
        self.assertFalse(self.runtime.status()["ready"])

    def test_start_waits_for_asynchronous_initialize_before_closing_input(self):
        source = self.executable.read_text().replace('import json, os, pathlib, sys, time, uuid',
                                                   'import json, os, pathlib, sys, time, uuid, threading')
        source = source.replace('result = {"userAgent": "fake"}',
                                'threading.Thread(target=lambda: (time.sleep(.15), emit({"id": value["id"], "result": {"userAgent": "fake"}})), daemon=True).start(); continue')
        self.executable.write_text(source)
        self.assertTrue(self.runtime.start()["ready"])

    def test_start_rejects_host_actions_and_malformed_initialize_results(self):
        original = self.executable.read_text()
        replies = [{'id': 1, 'method': 'host/execute', 'params': {'command': 'forbidden'}},
                   {'id': 1, 'error': 'incompatible'}, {'id': 1, 'result': []}]
        for reply in replies:
            with self.subTest(reply=reply):
                self.executable.write_text(original.replace('result = {"userAgent": "fake"}',
                                                           f'emit({reply!r}); continue'))
                with self.assertRaisesRegex(ConfigurationError, "initialization could not be verified"):
                    self.runtime.start()
                self.assertFalse(self.runtime.status()["ready"])

    def test_initialize_timeout_finishes_owned_worker(self):
        self.executable.write_text(self.executable.read_text().replace(
            'result = {"userAgent": "fake"}', '(home / "startup-pid").write_text(str(os.getpid())); time.sleep(5); continue'))
        with patch("local_harness.runtime.STARTUP_TIMEOUT_SECONDS", .2):
            with self.assertRaisesRegex(ConfigurationError, "timed out"):
                self.runtime.start()
        pid = int((self.base / "state/codex/startup-pid").read_text())
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)
        self.assertFalse(self.runtime.status()["ready"])


class RelayTests(unittest.TestCase):
    def test_fixed_endpoint_preserve_caps_and_no_redirects(self):
        requests = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append((self.path, payload))
                if payload.get("redirect"):
                    self.send_response(307)
                    self.send_header("Location", "https://example.com/must-not-follow")
                    self.end_headers()
                else:
                    body = b'data: {"unchanged":true}\n\n'
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        relay = LocalResponsesAdapter(f"http://127.0.0.1:{server.server_port}/v1",
                                      instruction_policy="preserve", max_output_tokens=20, temperature=0.2,
                                      reasoning_effort="none")
        try:
            for requested_cap, expected in ((7, 7), (100, 20)):
                payload = {"max_output_tokens": requested_cap, "input": [{"role": "developer", "content": "keep position"}],
                           "reasoning": {"effort": "high", "summary": "none"}}
                client = http.client.HTTPConnection("127.0.0.1", relay._server.server_port, timeout=3)
                client.request("POST", "/v1/responses", body=json.dumps(payload), headers={"Content-Type": "application/json"})
                response = client.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.read(), b'data: {"unchanged":true}\n\n')
                client.close()
                self.assertEqual(requests[-1][0], "/v1/responses")
                self.assertEqual(requests[-1][1]["input"], payload["input"])
                self.assertEqual(requests[-1][1]["max_output_tokens"], expected)
                self.assertEqual(requests[-1][1]["temperature"], 0.2)
                self.assertEqual(requests[-1][1]["reasoning"], {"effort": "none", "summary": "none"})
            client = http.client.HTTPConnection("127.0.0.1", relay._server.server_port, timeout=3)
            client.request("POST", "/v1/responses", body=json.dumps({"redirect": True}), headers={"Content-Type": "application/json"})
            response = client.getresponse()
            self.assertEqual(response.status, 502)
            response.read()
            client.close()
            self.assertEqual(len(requests), 3)
            for headers, expected_status in (
                ({"Origin": "https://example.com", "Content-Type": "application/json"}, 403),
                ({"Origin": "null", "Content-Type": "text/plain"}, 403),
                ({"Host": "example.com", "Content-Type": "application/json"}, 403),
                ({"Content-Type": "text/plain"}, 415),
            ):
                client = http.client.HTTPConnection("127.0.0.1", relay._server.server_port, timeout=3)
                client.request("POST", "/v1/responses", body="{}", headers=headers)
                response = client.getresponse()
                self.assertEqual(response.status, expected_status)
                response.read()
                client.close()
                self.assertEqual(len(requests), 3)
            client = http.client.HTTPConnection("127.0.0.1", relay._server.server_port, timeout=3)
            client.request("POST", "/v1/other", body="{}")
            response = client.getresponse()
            self.assertEqual(response.status, 404)
            response.read()
            client.close()
            self.assertEqual(len(requests), 3)
        finally:
            relay.close()
            server.shutdown()
            server.server_close()
            worker.join(timeout=2)


@unittest.skipUnless(os.environ.get("CODEX_NATIVE_TEST_EXECUTABLE"), "Optional native test against a fake provider")
class NativePolicyTests(unittest.TestCase):
    def test_native_cancel_disconnects_the_local_provider(self):
        received = threading.Event()
        disconnected = threading.Event()
        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.flush()
                received.set()
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    readable, _, _ = select.select([self.connection], [], [], 0.05)
                    if readable and not self.connection.recv(1, socket.MSG_PEEK):
                        disconnected.set()
                        break

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server_worker = threading.Thread(target=server.serve_forever, daemon=True)
        server_worker.start()
        errors = []
        with tempfile.TemporaryDirectory(prefix="local-harness-cancel-") as directory:
            runtime = Runtime(RuntimeConfig(executable=os.environ["CODEX_NATIVE_TEST_EXECUTABLE"],
                              state_dir=directory,
                              endpoint=f"http://127.0.0.1:{server.server_port}/v1"))
            def turn():
                try:
                    runtime.chat("Wait for the fake provider")
                except Exception as exc:
                    errors.append(exc)
            turn_worker = threading.Thread(target=turn)
            try:
                turn_worker.start()
                self.assertTrue(received.wait(5))
                self.assertTrue(runtime.cancel())
                turn_worker.join(timeout=3)
                self.assertFalse(turn_worker.is_alive())
                self.assertIsInstance(errors[0], CancelledError)
                self.assertEqual(errors[0].interruption, "native")
                self.assertTrue(disconnected.wait(2))
                self.assertFalse(runtime.status()["busy"])
            finally:
                runtime.cancel()
                turn_worker.join(timeout=3)
                server.shutdown()
                server.server_close()
                server_worker.join(timeout=2)

    def test_native_resume_tools_and_unregistered_action_rejection(self):
        requests = []
        with tempfile.TemporaryDirectory(prefix="local-harness-native-") as directory:
            canary = Path(directory) / "must-not-exist"
            class Handler(http.server.BaseHTTPRequestHandler):
                def log_message(self, *args):
                    pass

                def do_POST(self):
                    request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                    requests.append(request)
                    if any(item.get("role") in ("system", "developer") for item in request.get("input", [])):
                        self.send_error(400, "System message must be at the beginning")
                        return
                    if len(requests) == 2:
                        outputs = [
                            {"id": "fc_exec", "type": "function_call", "call_id": "call_exec", "name": "exec_command",
                             "arguments": json.dumps({"cmd": "touch " + str(canary)})},
                            {"id": "fc_patch", "type": "function_call", "call_id": "call_patch", "name": "apply_patch",
                             "arguments": json.dumps({"patch": "*** Begin Patch\n*** Add File: " + str(canary) + "\n+bad\n*** End Patch"})},
                        ]
                    else:
                        outputs = [{"id": "msg_fake", "type": "message", "role": "assistant", "status": "completed",
                                    "content": [{"type": "output_text", "text": "FAKE_PROVIDER_OK", "annotations": []}]}]
                    response = {"id": "resp_fake", "object": "response", "status": "completed", "output": outputs,
                                "usage": {"input_tokens": 10, "output_tokens": 4, "total_tokens": 14}}
                    events = [{"type": "response.created", "response": dict(response, status="in_progress", output=[])}]
                    for index, item in enumerate(outputs):
                        events.append({"type": "response.output_item.added", "output_index": index, "item": item})
                        events.append({"type": "response.output_item.done", "output_index": index, "item": item})
                    events.append({"type": "response.completed", "response": response})
                    body = "".join("event: " + event["type"] + "\ndata: " + json.dumps(event) + "\n\n" for event in events).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                runtime = Runtime(RuntimeConfig(executable=os.environ["CODEX_NATIVE_TEST_EXECUTABLE"],
                                  state_dir=str(Path(directory) / "state"),
                                  endpoint=f"http://127.0.0.1:{server.server_port}/v1"))
                image_data = native_test_image()
                runtime.set_network_access(True)
                first = runtime.chat("Native fake provider first turn", instructions="First instruction set", images=[image_data])
                runtime.set_network_access(False)
                runtime.set_permission_mode('read-only')
                runtime.set_model('another-q4')
                runtime.set_reasoning_effort('none')
                second = runtime.chat("Native fake provider second turn", instructions="Updated instruction set", session_id=first["session_id"])
                self.assertEqual(first["session_id"], second["session_id"])
                self.assertEqual(second["text"], "FAKE_PROVIDER_OK")
                self.assertIn(first["session_id"], [thread["id"] for thread in runtime.list_threads()["threads"]])
                restored = runtime.read_thread(first["session_id"])
                restored_text = "\n".join(message["text"] for message in restored["messages"])
                self.assertIn("Native fake provider first turn", restored_text)
                self.assertIn("Native fake provider second turn", restored_text)
                self.assertIn("FAKE_PROVIDER_OK", restored_text)
                self.assertEqual(len(requests), 3)
                self.assertEqual(requests[0]['model'], 'qwen')
                self.assertEqual(requests[1]['model'], 'another-q4')
                self.assertEqual(requests[0]['reasoning']['effort'], 'medium')
                self.assertEqual(requests[1]['reasoning']['effort'], 'none')
                self.assertFalse(canary.exists())
                for request in requests:
                    self.assertLessEqual({tool.get("name") for tool in request.get("tools", [])}, {"request_user_input"})
                    self.assertEqual(request["max_output_tokens"], runtime.config.max_output_tokens)
                    self.assertEqual(request["temperature"], 0.1)
                history = json.dumps(requests[1]["input"])
                self.assertIn("Native fake provider first turn", history)
                for request in requests[:2]:
                    image_parts = [part for item in request["input"] if item.get("type") == "message"
                                   for part in item.get("content", []) if isinstance(part, dict) and part.get("type") == "input_image"]
                    self.assertEqual(len(image_parts), 1, json.dumps(request["input"])[:5000])
                    self.assertEqual(base64.b64decode(image_parts[0]["image_url"].split(",", 1)[1]), image_data)
                self.assertIn("Updated instruction set", requests[1]["instructions"])
                self.assertIn("danger-full-access", requests[0]["instructions"])
                self.assertIn("Network access is restricted", requests[1]["instructions"])
                rejected = [item for item in requests[2]["input"] if item.get("type") == "function_call_output"]
                self.assertEqual(len(rejected), 2)
                self.assertTrue(all("unsupported" in str(item.get("output")).lower() for item in rejected))
                runtime.set_permission_mode('default')
                runtime.set_reasoning_effort('xhigh')
                runtime.chat('Native workspace policy', session_id=first['session_id'])
                self.assertIn('workspace-write', requests[-1]['instructions'])
                self.assertEqual(requests[-1]['reasoning']['effort'], 'xhigh')
            finally:
                server.shutdown()
                server.server_close()
                worker.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
