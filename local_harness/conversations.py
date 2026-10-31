"""Read browser conversation views through the native Codex protocol."""

import re

from .codex_rpc import CodexQueryError as HistoryError, query_native

HISTORY_TIMEOUT_SECONDS = 15
MAX_HISTORY_BYTES = 12 * 1024 * 1024


def query_history(executable, env, workspace, method, params, stop, *, arguments=None):
    """Perform one bounded, read-only RPC without creating or resuming a turn."""
    if method not in {"thread/list", "thread/read"}:
        raise ValueError("Unsupported history operation")
    return query_native(executable, env, workspace, method, params, stop, arguments=arguments,
                        timeout=HISTORY_TIMEOUT_SECONDS, max_bytes=MAX_HISTORY_BYTES)


def thread_summary(thread):
    preview = str(thread.get("preview") or "").strip()
    title = str(thread.get("name") or preview.split("\n", 1)[0] or "Untitled chat")
    return {"id": thread["id"], "title": title[:100], "preview": preview[:200],
            "updated_at": thread.get("updatedAt"), "created_at": thread.get("createdAt")}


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
