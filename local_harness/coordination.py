"""Cross-process model access for Qode's independent native clients."""

from contextlib import contextmanager
import json
from pathlib import Path

ACTIVE_MODEL_PHASES = {"preparing", "unloading", "loading", "cancelling", "verifying", "unknown"}
TERMINAL_MODEL_PHASES = {"succeeded", "failed", "cancelled", "needs_confirmation"}


class ModelAccessBusy(ValueError):
    status_code = 409


def _check_legacy_frontend(directory):
    """Old clients lack request locks; require their restart before model use."""
    import fcntl

    path = directory / ".frontend.lock"
    if not path.exists():
        return
    with path.open("a") as stream:
        try:
            # Legacy interfaces hold an exclusive lock. Shared probes still
            # detect them while allowing current clients to check concurrently.
            fcntl.flock(stream, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ModelAccessBusy("An older Qode interface is still running. Exit and restart it before sending messages or changing models.") from exc
        fcntl.flock(stream, fcntl.LOCK_UN)


def _check_recovery(directory):
    record = directory / "model-operation.json"
    if not record.exists():
        return
    try:
        if record.stat().st_size > 1024 * 1024:
            raise ValueError("Oversized operation record")
        job = json.loads(record.read_text())
        if (not isinstance(job, dict) or not isinstance(job.get("id"), str) or not job["id"] or not isinstance(job.get("phase"), str)
                or job.get("phase") not in ACTIVE_MODEL_PHASES | TERMINAL_MODEL_PHASES):
            raise ValueError()
    except (OSError, ValueError) as exc:
        raise ModelAccessBusy("The model-operation record cannot be read. Run qode model recover before sending messages.") from exc
    if job["phase"] in ACTIVE_MODEL_PHASES:
        raise ModelAccessBusy(f"Model operation {job['phase']} belongs to {job.get('owner_client', 'another client')} (PID {job.get('owner_pid', 'unknown')}). Finish it in that client or run qode model recover after it exits.")


@contextmanager
def model_access(state_dir, *, exclusive=False, recovery=False, inference_recovery=False):
    """Share active inference; exclude model mutations until readers finish.

    The durable operation record keeps an uncertain load reserved after the
    owning process exits. Only explicit model recovery may bypass that record.
    Frontend startup validates ownership of this state directory separately.
    """
    import fcntl

    directory = Path(state_dir)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (directory / ".model-access.lock").open("a") as stream:
        mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
        try:
            fcntl.flock(stream, mode | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            message = ("The model is in use by another request. Finish or stop active responses before changing models."
                       if exclusive else "A model change is running. Wait for it to finish before sending a message.")
            raise ModelAccessBusy(message) from exc
        try:
            _check_legacy_frontend(directory)
            if not inference_recovery:
                from .inference_state import check_inference_recovery
                check_inference_recovery(directory, exclusive=exclusive)
            if not recovery:
                _check_recovery(directory)
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)
