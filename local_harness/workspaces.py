"""Task-folder bindings, independent of Codex cwd and conversation history."""

import json
import os
from pathlib import Path
import re
import stat
import threading
import uuid


def resolve_path(value, workspace=None, *, strict=True):
    if not isinstance(value, str) or not value.strip() or len(value) > 4096 or "\x00" in value:
        raise ValueError("Specify a filesystem path of at most 4096 characters.")
    value = value.strip()
    if re.match(r"^[A-Za-z]:[\\/]", value):
        if not strict and not Path("/mnt/" + value[0].lower()).is_dir():
            raise ValueError("The Windows drive is not mounted.")
        value = "/mnt/" + value[0].lower() + "/" + value[3:].replace("\\", "/")
    elif value.startswith("\\\\") or value.startswith("//"):
        parts = value.replace("\\", "/").lstrip("/").split("/")
        if len(parts) < 3 or parts[0].lower() not in ("wsl$", "wsl.localhost") or parts[1] != os.environ.get("WSL_DISTRO_NAME", "Ubuntu"):
            raise ValueError("Only this WSL distribution's UNC paths are supported; mount other locations first.")
        value = "/" + "/".join(parts[2:])
    path = Path(value).expanduser()
    if not path.is_absolute():
        if not workspace:
            raise ValueError("Choose workspace or provide an absolute path.")
        path = Path(workspace) / path
    return path.resolve(strict=strict)


def checked_directory(value):
    path = resolve_path(value)
    if not path.is_dir():
        raise ValueError("Choose a directory.")
    # Validate listing permission without scanning its contents.
    with os.scandir(path):
        pass
    return str(path)


def open_source(path):
    """Open only an OS-readable regular file and retain that exact inode."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Only regular files can be read.")
        if info.st_size > 50 * 1024 * 1024:
            raise ValueError("Input exceeds the 50 MiB limit.")
        return descriptor, (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    except BaseException:
        os.close(descriptor)
        raise


class WorkspaceStore:
    def __init__(self, state_dir):
        self.path = Path(state_dir) / "task-workspaces.json"
        self._lock = threading.RLock()
        self._value = {"version": 1, "last": None, "threads": {}}
        if self.path.exists():
            value = json.loads(self.path.read_text(encoding="utf-8"))
            if (not isinstance(value, dict) or value.get("version") != 1
                    or not isinstance(value.get("threads"), dict)
                    or value.get("last") is not None and not isinstance(value["last"], str)
                    or any(not isinstance(k, str) or v is not None and not isinstance(v, str)
                           for k, v in value["threads"].items())):
                raise ValueError("Invalid workspace bindings; previous data was preserved.")
            self._value = value

    def get(self, session_id=None):
        with self._lock:
            path = self._value["threads"].get(session_id) if session_id else self._value["last"]
            return {"path": path, "label": Path(path).name if path else "Choose workspace"}

    def _save(self, value):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temporary = self.path.with_name(self.path.name + "." + uuid.uuid4().hex)
        try:
            with temporary.open("x", encoding="utf-8") as stream:
                os.chmod(temporary, 0o600)
                json.dump(value, stream, ensure_ascii=False)
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(self.path)
        finally:
            temporary.unlink(missing_ok=True)
        self._value = value

    def select(self, path, session_id=None):
        path = checked_directory(path)
        with self._lock:
            value = {**self._value, "last": path, "threads": dict(self._value["threads"])}
            if session_id:
                value["threads"][session_id] = path
            self._save(value)
        return self.get(session_id)

    def bind_new(self, session_id, path):
        with self._lock:
            if session_id in self._value["threads"]:
                return
            value = {**self._value, "threads": {**self._value["threads"], session_id: path}}
            self._save(value)


def browse_directory(path=None, offset=0):
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("Invalid directory continuation.")
    locations = [{"label": "Ubuntu", "path": str(Path.home())}, {"label": "Filesystem", "path": "/"}]
    mount = Path("/mnt")
    if mount.is_dir():
        locations.extend({"label": "Windows " + p.name.upper() + ":", "path": str(p)}
                         for p in sorted(mount.iterdir()) if len(p.name) == 1 and p.is_dir())
    target = resolve_path(path or str(Path.home()))
    if not target.is_dir():
        raise ValueError("Choose a directory.")
    entries, failures, seen = [], [], 0
    with os.scandir(target) as iterator:
        for entry in iterator:
            if seen < offset:
                seen += 1
                continue
            if seen - offset >= 200:
                break
            seen += 1
            try:
                if entry.is_dir():
                    entries.append({"name": entry.name, "path": str(target / entry.name),
                                    "symlink": entry.is_symlink()})
            except OSError as exc:
                failures.append({"path": entry.path, "error": str(exc)})
        else:
            seen = -1
    ancestors = list(reversed(target.parents)) + [target]
    return {"path": str(target), "locations": locations, "directories": entries,
            "breadcrumbs": [{"label": p.name or "/", "path": str(p)} for p in ancestors],
            "next_offset": None if seen == -1 else seen, "failures": failures}
