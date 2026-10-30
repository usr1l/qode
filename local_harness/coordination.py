"""Cross-process model access for Qode's independent native clients."""

from contextlib import contextmanager
import json
from pathlib import Path

ACTIVE_MODEL_PHASES = {"preparing", "unloading", "loading", "cancelling", "verifying", "unknown"}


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
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ModelAccessBusy("An older Qode interface is still running. Exit and restart it before sending messages or changing models.") from exc
        fcntl.flock(stream, fcntl.LOCK_UN)


def _check_recovery(directory):
    record = directory / "model-operation.json"
    if not record.exists():
        return
    try:
        job = json.loads(record.read_text())
        if not isinstance(job, dict) or not isinstance(job.get("phase"), str):
            raise ValueError()
    except (OSError, ValueError) as exc:
        raise ModelAccessBusy("The model-operation record cannot be read. Resolve it in Qode's web model controls before sending messages.") from exc
    if job["phase"] in ACTIVE_MODEL_PHASES:
        raise ModelAccessBusy("A model change is active or unresolved. Finish or reconcile it in Qode's web model controls.")


@contextmanager
def model_access(state_dir, *, exclusive=False, recovery=False):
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
            if not recovery:
                _check_recovery(directory)
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)
