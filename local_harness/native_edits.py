"""Pinned native patch metadata, task environments, and bounded file-change display."""

import hashlib
import json
import os
from pathlib import Path
import stat

from .edit_policy import MAX_EDIT_DIFF_CHARS, MAX_EDIT_FILES, MAX_EDIT_SOURCE_BYTES
from .workspaces import open_source

MAX_CHANGE_DISPLAY_CHARS = 1024 * 1024


def write_native_model_catalog(state_dir, config):
    """Describe the selected local alias without changing its provider or routing."""
    path = Path(state_dir) / "native-model.json"
    model = {
        "slug": config.model, "display_name": config.model,
        "description": "Application-owned capabilities for the selected local model.",
        "support_verbosity": False, "apply_patch_tool_type": "freeform",
        "truncation_policy": {"mode": "tokens", "limit": 10000},
        "default_reasoning_level": config.reasoning_effort,
        "supported_reasoning_levels": [{"effort": effort, "description": effort}
                                       for effort in ("none", "minimal", "low", "medium", "high", "xhigh")],
        "shell_type": "shell_command", "visibility": "list", "supported_in_api": True,
        "priority": 0, "model_messages": {"instructions_template": "You are Qode, a local assistant."},
        "experimental_supported_tools": [], "input_modalities": ["text", "image"],
        "context_window": config.context_tokens, "max_context_window": config.context_tokens,
        "prefer_websockets": False, "supports_parallel_tool_calls": False,
    }
    temporary = path.with_suffix(".json.new")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump({"models": [model]}, stream, ensure_ascii=False)
    temporary.chmod(0o600)
    temporary.replace(path)
    return path


def native_edit_environments(workspace, private_cwd):
    """Keep cwd private; normalized patches use the separately selected write root."""
    if not workspace:
        return []
    path = Path(workspace).resolve(strict=True)
    if not path.is_dir():
        raise ValueError("The selected workspace is not an available directory.")
    return [{"environmentId": "local", "cwd": str(private_cwd), "runtimeWorkspaceRoots": [str(path)]}]


def validate_file_changes(changes):
    """Keep complete reviewable diffs; never silently truncate an approval."""
    if not isinstance(changes, list) or not 1 <= len(changes) <= MAX_EDIT_FILES:
        raise ValueError("Native file changes exceed the review limit or are missing.")
    result, size = [], 0
    for change in changes:
        if not isinstance(change, dict):
            raise ValueError("Invalid native file change.")
        path, kind, diff = change.get("path"), change.get("kind"), change.get("diff")
        if (not isinstance(path, str) or not 1 <= len(path) <= 4096 or "\x00" in path
                or not isinstance(kind, dict) or kind.get("type") not in ("add", "update", "delete")
                or set(kind) - {"type", "move_path"} or not isinstance(diff, str)):
            raise ValueError("Invalid native file change details.")
        move = kind.get("move_path")
        if move is not None and (kind["type"] != "update" or not isinstance(move, str)
                                 or not 1 <= len(move) <= 4096 or "\x00" in move):
            raise ValueError("Invalid native file move destination.")
        size += len(diff)
        if size > MAX_EDIT_DIFF_CHARS:
            raise ValueError("The complete native diff exceeds the review limit.")
        result.append({"path": path, "kind": dict(kind), "diff": diff})
    if len(json.dumps(result, ensure_ascii=False)) > MAX_CHANGE_DISPLAY_CHARS:
        raise ValueError("Native file changes exceed the display limit.")
    return result


def native_file_activity(item):
    if not isinstance(item, dict) or item.get("type") != "fileChange":
        return None
    identifier, status = item.get("id"), item.get("status")
    if (not isinstance(identifier, str) or not 1 <= len(identifier) <= 256
            or status not in ("inProgress", "completed", "failed", "declined")):
        raise ValueError("Invalid native file-change identity or status.")
    return {"handle": identifier, "tool": "apply_patch", "status": status,
            "result": {"changes": validate_file_changes(item.get("changes"))}}


def _review_source(path, cancel):
    if cancel.is_set():
        raise ValueError("File review was cancelled.")
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("Native file review requires an absolute path.")
    parents = []
    for parent in path.parents:
        try:
            info = parent.lstat()
        except FileNotFoundError:
            parents.append((str(parent), None))
            continue
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError("An edit parent changed or became a symbolic link.")
        parents.append((str(parent), (info.st_dev, info.st_ino)))
    try:
        info = path.lstat()
    except FileNotFoundError:
        return {"identity": None, "sha256": None, "parents": parents}
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_EDIT_SOURCE_BYTES:
        raise ValueError("The edit source is no longer a bounded regular text file.")
    descriptor, identity = open_source(path)
    with os.fdopen(descriptor, "rb") as stream:
        data = stream.read(MAX_EDIT_SOURCE_BYTES + 1)
        current = os.fstat(stream.fileno())
        if (identity != (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns, current.st_ctime_ns)
                or len(data) != identity[2] or current.st_nlink != 1):
            raise ValueError("An edit source changed during review.")
    if cancel.is_set():
        raise ValueError("File review was cancelled.")
    return {"identity": identity, "sha256": hashlib.sha256(data).hexdigest(), "parents": parents}


def capture_native_review(changes, cancel):
    """Bind a native approval to source identities and absent create destinations."""
    review = {}
    for change in validate_file_changes(changes):
        kind, path = change["kind"], change["path"]
        source = _review_source(path, cancel)
        if kind["type"] == "add":
            if source["identity"] is not None:
                raise ValueError("The create destination appeared before approval.")
        elif source["identity"] is None:
            raise ValueError("The edit source disappeared before approval.")
        elif kind["type"] == "delete" and source["sha256"] != hashlib.sha256(change["diff"].encode("utf-8")).hexdigest():
            raise ValueError("The file selected for deletion changed before approval.")
        review[path] = source
        if kind.get("move_path"):
            destination = _review_source(kind["move_path"], cancel)
            if destination["identity"] is not None:
                raise ValueError("The move destination appeared before approval.")
            review[kind["move_path"]] = destination
    return review


def verify_native_review(review, cancel):
    for path, expected in review.items():
        if _review_source(path, cancel) != expected:
            raise ValueError("An edit source or destination changed while approval was pending.")
