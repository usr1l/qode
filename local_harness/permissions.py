"""Permission presets and scoped native approval requests."""

import json
import threading
import uuid

from .native_edits import validate_file_changes


MODES = {"full-access": ("danger-full-access", "never"),
         "default": ("workspace-write", "on-request"),
         "read-only": ("read-only", "on-request")}
APPROVAL_METHODS = {"item/commandExecution/requestApproval": "command",
                    "item/fileChange/requestApproval": "file"}


def validate_mode(mode):
    if not isinstance(mode, str) or mode not in MODES:
        raise ValueError("Permission mode must be full-access, default, or read-only.")
    return mode


def native_policy(mode, workspace, network_access=False):
    sandbox, approval = MODES[validate_mode(mode)]
    if mode == "full-access":
        policy = {"type": "dangerFullAccess"}
    elif mode == "default":
        policy = {"type": "workspaceWrite", "writableRoots": [str(workspace)],
                  "networkAccess": network_access, "excludeSlashTmp": True,
                  "excludeTmpdirEnvVar": True}
    else:
        policy = {"type": "readOnly", "networkAccess": network_access}
    return sandbox, approval, policy


class ApprovalQueue:
    """Only explicit browser decisions may resolve a pending native request."""

    def __init__(self):
        self._lock = threading.Lock()
        self._requests = {}

    def clear(self):
        with self._lock:
            self._requests.clear()

    def add(self, rpc_id, method, params, thread_id, turn_id, workspace, *, changes=None):
        if (method not in APPROVAL_METHODS or not thread_id or not turn_id
                or not isinstance(params, dict) or params.get("threadId") != thread_id
                or params.get("turnId") != turn_id or not isinstance(params.get("itemId"), str)):
            raise ValueError("Approval request does not belong to the active turn.")
        kind = APPROVAL_METHODS[method]
        def bounded(value):
            if isinstance(value, str) and len(value) > 12000:
                raise ValueError("Approval details exceed the display limit.")
            return value if isinstance(value, str) else ""
        network = params.get("networkApprovalContext")
        if network is not None:
            # Network-only and permission-grant prompts need their own review UI.
            raise ValueError("Network approval requests are not supported yet.")
        available = params.get("availableDecisions")
        if available is not None and not isinstance(available, list):
            raise ValueError("Invalid native approval decisions.")
        allowed = [decision for decision in ("accept", "decline", "cancel")
                   if available is None or decision in available]
        request = {"id": str(uuid.uuid4()), "thread_id": thread_id, "turn_id": turn_id,
                   "kind": kind, "command": bounded(params.get("command")),
                   "path": bounded(params.get("grantRoot")),
                   "cwd": bounded(params.get("cwd")) or str(workspace),
                   "reason": bounded(params.get("reason")), "decision": None,
                   "additional_permissions": bounded(json.dumps(params["additionalPermissions"], ensure_ascii=False)
                                                     if params.get("additionalPermissions") else ""),
                   "allowed_decisions": allowed}
        if kind == "file":
            request["changes"] = validate_file_changes(changes)
        with self._lock:
            if len(self._requests) >= 32 or any(row[0] == rpc_id for row in self._requests.values()):
                raise ValueError("Too many or duplicate approval requests.")
            self._requests[request["id"]] = [rpc_id, request, False]

    def snapshot(self):
        with self._lock:
            return [dict(row[1]) for row in self._requests.values()]

    def decide(self, request_id, decision):
        if not isinstance(request_id, str) or decision not in ("accept", "decline", "cancel"):
            raise ValueError("Specify an approval ID and accept, decline, or cancel.")
        with self._lock:
            row = self._requests.get(request_id)
            if row is None or row[1]["decision"] is not None:
                raise LookupError("This approval is no longer pending.")
            if decision not in row[1]["allowed_decisions"]:
                raise ValueError("This decision is unavailable for the native request.")
            row[1]["decision"] = decision

    def responses(self, cancelled=False):
        with self._lock:
            responses = []
            for row in self._requests.values():
                if row[2]:
                    continue
                if cancelled:
                    row[1]["decision"] = "cancel"
                if row[1]["decision"] is not None:
                    responses.append({"id": row[0], "result": {"decision": row[1]["decision"]}})
                    row[2] = True
            return responses

    def resolved(self, rpc_id):
        removed = []
        with self._lock:
            for key, row in list(self._requests.items()):
                if row[0] == rpc_id:
                    del self._requests[key]
                    removed.append(key)
        return removed
