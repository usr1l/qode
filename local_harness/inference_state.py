"""Durable reservations for predictions whose completion could not be verified.

Callers hold model_access while creating and completing a reservation. A dropped
HTTP connection is not confirmation that the inference server stopped computing.
"""

import json
import os
from pathlib import Path
import time
import uuid

from .state import atomic_write


class InferenceUnresolved(ValueError):
    status_code = 409


def _process_start(pid):
    try:
        # comm may contain spaces and parentheses; fields after its last ')' start
        # at field 3, and starttime is field 22.
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        return None


def _owner_alive(record):
    pid = record.get("pid")
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    expected = record.get("process_start")
    return expected is None or expected == _process_start(pid)


def _records(state_dir):
    directory = Path(state_dir) / "inference-requests"
    if not directory.exists():
        return []
    records = []
    for path in sorted(directory.glob("*.json")):
        try:
            if path.stat().st_size > 16384:
                raise ValueError("Oversized reservation")
            record = json.loads(path.read_text(encoding="utf-8"))
            if (not isinstance(record, dict) or record.get("id") != path.stem or not isinstance(record.get("phase"), str)
                    or record.get("phase") not in {"active", "unknown"}):
                raise ValueError("Invalid reservation")
        except (OSError, ValueError):
            record = {"id": path.stem, "phase": "unknown", "corrupt": True,
                      "reason": "Inference recovery record cannot be read."}
        record["owner_alive"] = _owner_alive(record)
        records.append(record)
    return records


def check_inference_recovery(state_dir, *, exclusive=False):
    """Check under the common model lease; do not mutate another owner's record."""
    records = _records(state_dir)
    if any(exclusive or record["phase"] == "unknown" or not record["owner_alive"]
           for record in records):
        raise InferenceUnresolved(
            "A previous inference request has an unverified outcome. Check LM Studio, "
            "then run qode model recover before changing models or sending another request.")


def reconcile_inference(state_dir, *, confirm_stopped=False):
    """Inspect reservations, or clear unresolved ones after explicit confirmation.

    The caller must hold exclusive model_access with inference_recovery=True.
    A live active owner is never cleared. Unknown records can belong to a live
    launcher after its request workers have already finished.
    """
    records = _records(state_dir)
    if confirm_stopped:
        if any(record["phase"] == "active" and record["owner_alive"] for record in records):
            raise InferenceUnresolved("An inference owner is still active; stop its request first.")
        for record in records:
            (Path(state_dir) / "inference-requests" / (record["id"] + ".json")).unlink(missing_ok=True)
        return []
    return records


class InferenceReservation:
    def __init__(self, state_dir, endpoint, model):
        self.path = Path(state_dir) / "inference-requests" / (uuid.uuid4().hex + ".json")
        self.record = {"id": self.path.stem, "phase": "active", "pid": os.getpid(),
                       "process_start": _process_start(os.getpid()), "endpoint": endpoint,
                       "model": model, "started": time.time()}
        self.started = False

    def begin(self):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._save()
        self.started = True
        return self

    def _save(self):
        atomic_write(self.path, json.dumps(self.record, ensure_ascii=False))
        self.path.chmod(0o600)

    def complete(self):
        self.path.unlink(missing_ok=True)

    def unknown(self, reason):
        if not self.started:
            return
        self.record.update(phase="unknown", reason=str(reason)[:1200], updated=time.time())
        self._save()
