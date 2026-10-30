"""Protocol tests use a fake executable; optional native tests use a fake provider.

CODEX_NATIVE_TEST_EXECUTABLE=/path/to/codex enables pinned-native verification.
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
        if prompt == "FILE_LIFECYCLE":
            notification("item/completed", {"threadId": sid, "turnId": turn_id,
                "item": {"type": "fileChange", "id": "proposed", "status": "declined",
                         "changes": [{"path": "/fixture/outside", "kind": {"type": "add"}, "diff": "<untrusted>\n"}]}})
            while not (home / "release-resolution").exists(): time.sleep(.01)
            notification("serverRequest/resolved", {"threadId": sid, "requestId": 100})
            while not (home / "release-finish").exists(): time.sleep(.01)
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
        if prompt in ("APPROVAL", "FILE_APPROVAL", "WRONG_APPROVAL", "FILE_LIFECYCLE"):
            if prompt != "APPROVAL":
                notification("item/started", {"threadId": sid, "turnId": turn_id,
                    "item": {"type": "fileChange", "id": "proposed", "status": "inProgress",
                             "changes": [{"path": "/fixture/outside", "kind": {"type": "add"}, "diff": "<untrusted>\n"}]}})
            emit({"id": 100, "method": "item/fileChange/requestApproval" if prompt != "APPROVAL" else "item/commandExecution/requestApproval",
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
                       {"context_tokens": True}, {"network_mode": "online"},
                       {"context_tokens": 16384}, {"max_output_tokens": True}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                RuntimeConfig(**kwargs)
        self.assertEqual(RuntimeConfig(endpoint="http://172.17.240.1:1234/v1/").endpoint, "http://172.17.240.1:1234/v1")

    def test_output_reserve_and_removed_deadline_settings(self):
        for context, output, expected in ((32768, 16384, 12697), (65536, 16384, 43827),
                                          (131072, 16384, 106086), (8192, 1024, 4710)):
            config = RuntimeConfig(context_tokens=context, max_output_tokens=output)
            self.assertEqual(config.auto_compact_token_limit, expected)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text('{"timeout_seconds": 180}')
            with self.assertRaisesRegex(ValueError, "timeout_seconds"):
                RuntimeConfig.from_env(path)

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
            self.assertTrue(self.runtime.status()['tools_enabled'])

    def test_scoped_approval_decisions_and_cancellation(self):
        self.runtime.start()
        self.runtime.workspaces.select(str(self.base))
        for prompt, decision in [('FILE_APPROVAL', 'accept'), ('FILE_APPROVAL', 'decline'), ('FILE_APPROVAL', 'cancel')]:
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
                    self.assertEqual(requests[0]['changes'][0]['diff'], '<untrusted>\n')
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
        with self.assertRaisesRegex(HarnessError, 'Command execution is disabled'):
            self.runtime.chat('APPROVAL')
        self.runtime.set_permission_mode('full-access')
        self.assertEqual(self.runtime.chat('FILE_APPROVAL')['text'], 'accept')
        with self.assertRaisesRegex(HarnessError, 'Command execution is disabled'):
            self.runtime.chat('APPROVAL')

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
        self.assertEqual(params["cwd"], str(self.runtime._workspace))
        for invalid in ("../../other", "https://example.com", "not-a-uuid"):
            with self.assertRaises(ValueError):
                self.runtime.read_thread(invalid)
        with self.assertRaises(HarnessError):
            self.runtime.read_thread("00000000-0000-0000-0000-000000000000")
        with patch.object(self.runtime, "_history_request", return_value={"thread": {
                "id": first["session_id"], "cwd": "/other", "modelProvider": "local_harness"}}):
            with self.assertRaises(HarnessError):
                self.runtime.read_thread(first["session_id"])

    def test_completed_edits_release_baselines_but_keep_unresolved_approval_review(self):
        self.runtime.start(); self.runtime.workspaces.select(str(self.base))
        results, errors = [], []
        def chat():
            try: results.append(self.runtime.chat('FILE_LIFECYCLE'))
            except Exception as exc: errors.append(exc)
        worker = threading.Thread(target=chat, daemon=True); worker.start()
        def wait_for(predicate):
            deadline = time.monotonic() + 3
            while not predicate() and worker.is_alive() and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue(predicate(), errors)
        try:
            wait_for(lambda: bool(self.runtime.status()['approvals']))
            approval = self.runtime.status()['approvals'][0]
            self.assertTrue(self.runtime._native_reviews)
            self.runtime.resolve_approval(approval['id'], 'decline')
            wait_for(lambda: not self.runtime._native_reviews)
            self.assertIn(approval['id'], self.runtime._approval_reviews)
            self.assertTrue(worker.is_alive())
            (self.runtime._codex_home / 'release-resolution').touch()
            wait_for(lambda: not self.runtime._approval_reviews)
            self.assertTrue(worker.is_alive(), 'Resolution must release baselines before the turn ends')
        finally:
            (self.runtime._codex_home / 'release-resolution').touch()
            (self.runtime._codex_home / 'release-finish').touch()
            worker.join(3)
            if worker.is_alive(): self.runtime.cancel(); worker.join(3)
        self.assertFalse(errors)
        self.assertEqual(results[0]['text'], 'decline')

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

    def test_wrong_version_and_foreign_state_are_rejected(self):
        self.executable.write_text(self.executable.read_text().replace("0.163.0", "0.164.0"))
        with self.assertRaises(ConfigurationError):
            self.runtime.start()
        self.assertFalse(self.runtime.status()["ready"])
        other = self.base / "other"
        other.mkdir()
        (other / "config.toml").write_text("user config")
        with self.assertRaises(ConfigurationError):
            Runtime(RuntimeConfig(executable=str(self.executable), state_dir=str(other))).start()
        self.assertEqual((other / "config.toml").read_text(), "user config")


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


@unittest.skipUnless(os.environ.get("CODEX_NATIVE_TEST_EXECUTABLE"), "Optional pinned-native test against a fake provider")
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
                def png_chunk(kind, data):
                    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
                image_data = (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
                              + png_chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + png_chunk(b"IEND", b""))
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
                    self.assertLessEqual({tool.get("name") for tool in request.get("tools", [])}, {"request_user_input", "mcp__qode_files"})
                    owned = next(t for t in request["tools"] if t.get("name") == "mcp__qode_files")
                    self.assertEqual({t["name"] for t in owned["tools"]}, {"find_files", "read_file", "search_files", "collect_file_result"})
                    self.assertEqual(request["max_output_tokens"], 16384)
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
