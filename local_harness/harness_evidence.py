"""Private, configuration-scoped evidence from explicit harness verification."""

import hashlib
import json
from pathlib import Path
import re
import time

from .state import atomic_write, prepare_state_directory

_COMMON = ("harnesses.py", "harness_profiles.py", "http_relay.py", "harness_probe.py", "harness_verification.py",
           "model_observation.py", "harness_evidence.py")
ADAPTER_SOURCES = {
    "codex": ("codex_launch.py", "terminal.py", "relay.py"),
    "qode": ("basic_chat.py", "chat_transport.py", "chat_store.py", "../scripts/model_service/chat.mjs"),
    "external": ("external_terminal.py", "external_relay.py"),
}
_CAPABILITIES = {"generation", "tools", "images", "resume", "interruption"}


def identity(config, row):
    """Hash profile/configuration data without persisting its secrets or paths."""
    executable = row.get("executable")
    stamp = None
    if executable:
        path = Path(executable)
        try:
            value = path.stat()
            stamp = [str(path.resolve()), value.st_size, value.st_mtime_ns]
        except OSError:
            pass
    adapter = row["name"] if row["name"] in ADAPTER_SOURCES else "external"
    source = hashlib.sha256()
    root = Path(__file__).parent
    for name in (*_COMMON, *ADAPTER_SOURCES[adapter]):
        source.update(name.encode())
        source.update((root / name).read_bytes())
    settings = {key: getattr(config, key) for key in (
        "endpoint", "model", "context_tokens", "max_output_tokens", "temperature", "reasoning_effort", "instruction_policy")}
    values = {"settings": settings, "profile": config.harnesses.get(row["name"]),
              "executable": executable, "stamp": stamp, "version": row.get("version"), "adapter": source.hexdigest()}
    digest = hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()
    return {"fingerprint": digest, "harness": row["name"], "version": row.get("version"),
            "model": config.model, "endpoint": config.endpoint, "context_tokens": config.context_tokens,
            "max_output_tokens": config.max_output_tokens}


def _path(config, name):
    if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", name):
        raise ValueError("Invalid harness name")
    return Path(config.state_dir) / "harness-verifications" / (name + ".json")


def read_evidence(config, name):
    path = _path(config, name)
    if not path.exists() and not path.is_symlink():
        return None
    try:
        if path.is_symlink() or not path.is_file():
            raise ValueError("Invalid verification record")
        with path.open("rb") as stream:
            data = stream.read(65537)
        if len(data) > 65536:
            raise ValueError("Oversized verification record")
        value = json.loads(data)
        if (not isinstance(value, dict) or value.get("schema_version") != 1
                or value.get("status") not in {"passed", "failed"}
                or not isinstance(value.get("identity"), dict)
                or value["identity"].get("harness") != name
                or not re.fullmatch(r"[a-f0-9]{64}", str(value["identity"].get("fingerprint", "")))
                or not isinstance(value.get("capabilities"), dict)
                or set(value["capabilities"]) != _CAPABILITIES
                or value["status"] == "passed" and (value["capabilities"].get("generation") != "passed"
                                                    or "failed" in value["capabilities"].values())
                or any(item not in {"passed", "failed", "not-tested"} for item in value["capabilities"].values())):
            raise ValueError("Invalid verification record")
        return value
    except (OSError, ValueError, TypeError):
        return {"status": "unreadable"}


def save_evidence(config, record):
    path = _path(config, record["identity"]["harness"])
    prepare_state_directory(config.state_dir)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    record = {**record, "schema_version": 1, "checked_at": time.time(), "kind": "live-probe"}
    data = json.dumps(record, sort_keys=True) + "\n"
    if len(data.encode()) > 65536:
        raise ValueError("Verification metadata exceeds its limit")
    atomic_write(path, data)
    return record


def verification_status(config, row):
    record = read_evidence(config, row["name"])
    if record is None:
        return "not tested live"
    if record["status"] == "unreadable":
        return "verification record unreadable"
    if record["identity"].get("fingerprint") != identity(config, row)["fingerprint"]:
        return "not tested for this version/model/profile"
    caps = ", ".join(key for key, value in record["capabilities"].items() if value == "passed")
    return ("last live probe passed: " + caps) if record["status"] == "passed" else "last live probe failed"
