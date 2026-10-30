"""Application-owned state and exclusive frontend lifetime on Linux."""

from contextlib import contextmanager
import os
from pathlib import Path
import tempfile

FRONTEND_BUSY_EXIT_CODE = 73


class FrontendBusyError(ValueError):
    """A running interface owns this application's state directory."""


def prepare_state_directory(path):
    path = Path(path)
    marker = path / ".local-harness-state"
    if path.exists() and not marker.is_file() and any(path.iterdir()):
        raise ValueError("state_dir must be empty or belong to this application")
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    marker.touch(mode=0o600, exist_ok=True)
    return path


def atomic_write(path, text):
    """Replace an owned text file without sharing a temporary filename."""
    path = Path(path)
    descriptor, name = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


@contextmanager
def frontend_lease(state_dir):
    """Use one UI per state directory while model control is process-local."""
    if os.name != "posix":
        raise ValueError("Qode currently requires Linux or WSL")
    import fcntl

    path = prepare_state_directory(state_dir) / ".frontend.lock"
    with path.open("a", encoding="utf-8") as stream:
        path.chmod(0o600)
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise FrontendBusyError("Qode is already open for this state directory. Close its terminal or browser server first.") from exc
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)
