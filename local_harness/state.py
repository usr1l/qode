"""Application-owned state and one browser backend per state directory."""

from contextlib import contextmanager
import os
from pathlib import Path
import tempfile

FRONTEND_BUSY_EXIT_CODE = 73


class FrontendBusyError(ValueError):
    """A browser backend already owns this application's listening service."""


def prepare_state_directory(path):
    path = Path(path)
    marker = path / ".local-harness-state"
    if path.exists() and not marker.is_file() and any(path.iterdir()) and not marker.is_file():
        # Another initializer may create the owner marker during enumeration.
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
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


@contextmanager
def browser_server_lease(state_dir):
    """Allow many terminal clients and browser windows, with one web backend."""
    if os.name != "posix":
        raise ValueError("Qode currently requires Linux or WSL")
    import fcntl

    path = prepare_state_directory(state_dir) / ".browser.lock"
    with path.open("a", encoding="utf-8") as stream:
        path.chmod(0o600)
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise FrontendBusyError("Qode's web server is already running for this state directory. Use its existing browser address.") from exc
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)
