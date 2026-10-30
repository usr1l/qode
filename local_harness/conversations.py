"""Read browser conversation views through the pinned native Codex protocol."""

import json
import queue
import re
import subprocess
import threading
import time

from .native_edits import native_file_activity

HISTORY_TIMEOUT_SECONDS = 15
MAX_HISTORY_BYTES = 12 * 1024 * 1024


class HistoryError(RuntimeError):
    pass


def query_history(executable, env, workspace, method, params, stop):
    """Perform one bounded, read-only RPC without creating or resuming a turn."""
    if method not in {"thread/list", "thread/read"}:
        raise ValueError("Unsupported history operation")
    process = subprocess.Popen(
        [executable, "--no-daemon", "--strict-config", "app-server", "--listen", "stdio://"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        env=env, cwd=workspace, start_new_session=True,
    )
    messages = queue.Queue(maxsize=16)

    def read():
        try:
            while True:
                line = process.stdout.readline(MAX_HISTORY_BYTES + 1)
                if not line:
                    messages.put(None, timeout=1)
                    break
                if len(line) > MAX_HISTORY_BYTES:
                    raise HistoryError("Conversation exceeds the 12 MiB display limit. Native history is unchanged.")
                value = json.loads(line)
                if not isinstance(value, dict):
                    raise ValueError()
                messages.put(value, timeout=1)
        except (OSError, ValueError, HistoryError) as exc:
            try:
                messages.put(exc, timeout=1)
            except queue.Full:
                pass
        except queue.Full:
            pass

    reader = threading.Thread(target=read, daemon=True)
    reader.start()

    def send(value):
        process.stdin.write((json.dumps(value) + "\n").encode())
        process.stdin.flush()

    def request(identifier, operation, arguments):
        send({"id": identifier, "method": operation, "params": arguments})
        deadline = time.monotonic() + HISTORY_TIMEOUT_SECONDS
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise HistoryError("Reading conversation history timed out. Try again.")
            try:
                value = messages.get(timeout=remaining)
            except queue.Empty as exc:
                raise HistoryError("Reading conversation history timed out. Try again.") from exc
            if isinstance(value, HistoryError):
                raise value
            if isinstance(value, Exception):
                raise HistoryError("Codex returned invalid conversation history.") from value
            if value is None:
                raise HistoryError("Codex closed while reading conversation history.")
            if "method" in value and "id" in value:
                raise HistoryError("Codex requested an action during a read-only history operation.")
            if value.get("id") != identifier:
                continue
            if "error" in value:
                raise HistoryError("Cannot read conversation: " + str(value["error"].get("message", "Unknown error"))[:500])
            return value.get("result", {})

    try:
        request(1, "initialize", {"clientInfo": {"name": "local_llm_harness", "version": "0.1.0"},
                                  "capabilities": {"experimentalApi": True}})
        send({"method": "initialized"})
        return request(2, method, params)
    finally:
        stop(process, graceful=True)
        reader.join(timeout=2)
        process.stdin.close()
        process.stdout.close()


def thread_summary(thread):
    preview = str(thread.get("preview") or "").strip()
    title = str(thread.get("name") or preview.split("\n", 1)[0] or "Untitled chat")
    return {"id": thread["id"], "title": title[:100], "preview": preview[:200],
            "updated_at": thread.get("updatedAt"), "created_at": thread.get("createdAt")}


def thread_file_activity(thread):
    """Reconstruct tool display from native history without opening any source."""
    jobs = {}
    for turn in thread.get("turns", []):
        for item in turn.get("items", []):
            if item.get("type") == "fileChange":
                try:
                    activity = native_file_activity(item)
                except ValueError as exc:
                    activity = {"handle": str(item.get("id") or "saved-edit-" + str(len(jobs)))[:200], "tool": "apply_patch",
                                "status": "display unavailable", "error": str(exc)[:500]}
                if activity:
                    jobs[("native", activity["handle"])] = activity
                continue
            if item.get("type") != "mcpToolCall" or item.get("server") != "qode_files":
                continue
            result = item.get("result") or {}
            for part in result.get("content", []):
                if part.get("type") != "text":
                    continue
                try:
                    value = json.loads(part.get("text", ""))
                    if isinstance(value, dict) and isinstance(value.get("handle"), str):
                        previous = jobs.get(value["handle"], {})
                        jobs[value["handle"]] = {**previous, "tool": previous.get("tool", item.get("tool")), **value}
                except (ValueError, TypeError):
                    pass
    return list(jobs.values())[-32:]


def thread_messages(thread):
    """Return text and embedded images only; never open paths or remote URLs."""
    messages = []
    for turn in thread.get("turns", []):
        for item in turn.get("items", []):
            kind = item.get("type")
            if kind == "userMessage":
                text, image = [], None
                for part in item.get("content", []):
                    if part.get("type") == "text":
                        text.append(part.get("text", ""))
                    elif part.get("type") in {"image", "localImage"}:
                        url = part.get("url", "")
                        if re.fullmatch(r"data:image/(?:png|jpeg|webp);base64,[A-Za-z0-9+/=\r\n]+", url):
                            image = url
                        else:
                            text.append("[Previously attached image is unavailable in this view.]")
                messages.append({"role": "user", "text": "\n".join(text), "image": image})
            elif kind == "agentMessage":
                messages.append({"role": "assistant", "text": item.get("text", ""),
                                 "interrupted": turn.get("status") == "interrupted"})
        if turn.get("status") in {"failed", "interrupted"}:
            error = turn.get("error") or {}
            messages.append({"role": "notice", "text": str(error.get("message") or
                             ("Reply interrupted." if turn["status"] == "interrupted" else "This turn did not finish."))})
    return messages
