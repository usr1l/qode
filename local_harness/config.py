"""Validated model settings and harness configuration with legacy migration."""

from dataclasses import asdict, dataclass, field, fields
import ipaddress
import json
import math
import os
from pathlib import Path
import time
import uuid
from contextlib import contextmanager
from urllib.parse import urlsplit

from .permissions import validate_mode
from .executables import default_deepseek_executable


MIN_CONTEXT_TOKENS = 1024
MAX_CONTEXT_TOKENS = 262144
MIN_OUTPUT_TOKENS = 1
MAX_OUTPUT_TOKENS = 16384


@dataclass(frozen=True)
class RuntimeConfig:
    schema_version: int = 3
    executable: str = "dsh"
    endpoint: str = "http://127.0.0.1:1234/v1"
    model: str = "qwen"
    default_model_key: str = ""
    terminal_harness: str = "deepseek"
    harnesses: dict = field(default_factory=dict)
    legacy_codex_executable: str = ""
    deployment: str = "linux"
    lms_executable: str = "lms"
    lms_server_bind: str = ""
    model_load_options: dict = field(default_factory=dict)
    model_profiles: dict = field(default_factory=dict)
    state_dir: str = "~/.local/state/local-llm-harness/runtime"
    web_port: int = 8765
    web_search_provider: str = "bing-rss"
    context_tokens: int = 32768
    reasoning_effort: str = "medium"
    network_mode: str = "auto"
    instruction_policy: str = "leading"
    max_output_tokens: int = 4096
    temperature: float = 0.1
    permission_mode: str = "full-access"
    model_aliases: dict = field(default_factory=dict)
    model_load_presets: dict = field(default_factory=dict)
    model_service_node: str = "node"
    model_host_probe: dict = field(default_factory=dict)
    model_load_timeout: float = 180
    model_cancel_grace: float = 30
    model_ram_reserve_mb: int = 2048
    model_vram_reserve_mb: int = 512
    model_critical_ram_mb: int = 1024

    def __post_init__(self):
        if type(self.web_port) is not int or not 1 <= self.web_port <= 65535:
            raise ValueError('web_port must be between 1 and 65535')
        if self.web_search_provider not in ("bing-rss", "purili"):
            raise ValueError("web_search_provider must be bing-rss or purili")
        validate_mode(self.permission_mode)
        if type(self.schema_version) is not int or self.schema_version != 3:
            raise ValueError("Unsupported configuration schema_version")
        if self.deployment not in ("linux", "wsl-windows"):
            raise ValueError("deployment must be linux or wsl-windows")
        for name in ("default_model_key", "legacy_codex_executable", "lms_executable"):
            value = getattr(self, name)
            if not isinstance(value, str) or any(c in value for c in "\x00\r\n") or len(value) > 4096:
                raise ValueError("Invalid " + name)
        if not isinstance(self.lms_server_bind, str):
            raise ValueError("lms_server_bind must be an IP address or empty")
        if self.lms_server_bind:
            try:
                address = ipaddress.ip_address(self.lms_server_bind)
            except ValueError as exc:
                raise ValueError("lms_server_bind must be an IP address or empty") from exc
            if address.is_unspecified or address.is_multicast:
                raise ValueError("Choose a specific server interface, not a wildcard or multicast bind")
        if not isinstance(self.model_load_options, dict):
            raise ValueError("model_load_options must be an object")
        # The SDK validates individual load fields. Reject non-JSON/oversized values here.
        try:
            options = json.dumps(self.model_load_options, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("Invalid model_load_options") from exc
        if len(options) > 16384 or "contextLength" in self.model_load_options:
            raise ValueError("Set context_tokens separately from model_load_options")
        if "gpu" in self.model_load_options and not isinstance(self.model_load_options["gpu"], dict):
            raise ValueError("model_load_options.gpu must be an object")
        from .harness_profiles import validate_profiles
        validate_profiles(self.terminal_harness, self.harnesses)
        for name in ("executable", "endpoint", "model", "state_dir", "reasoning_effort", "network_mode"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or "\x00" in value:
                raise ValueError(f"{name} must be a nonempty string")
        if len(self.model) > 256 or any(c in self.model for c in "\r\n"):
            raise ValueError("model must be a single identifier of at most 256 characters")
        if not isinstance(self.model_aliases, dict) or len(self.model_aliases) > 64:
            raise ValueError("model_aliases must be an object of at most 64 descriptor-to-model mappings")
        for alias, base in self.model_aliases.items():
            if any(not isinstance(value, str) or not value.strip() or len(value) > 256
                   or any(c in value for c in "\r\n\x00") for value in (alias, base)):
                raise ValueError("model_aliases must map valid model identifiers")
            if base in self.model_aliases:
                raise ValueError("model_aliases must point directly to base models without chains or cycles")
        if not isinstance(self.model_load_presets, dict) or len(self.model_load_presets) > 64:
            raise ValueError("model_load_presets must map base models to their native presets")
        for base, preset in self.model_load_presets.items():
            if (not isinstance(base, str) or not isinstance(preset, str)
                    or any(not value or len(value) > 256 or any(c in value for c in "\r\n\x00") for value in (base, preset))
                    or self.model_aliases.get(preset, preset) != base):
                raise ValueError("Each load preset must belong to its configured model alias group")
        if not isinstance(self.model_service_node, str) or not self.model_service_node or "\x00" in self.model_service_node:
            raise ValueError("model_service_node must name the Linux Node executable")
        if (not isinstance(self.model_host_probe, dict)
                or set(self.model_host_probe) - {"endpoint", "node", "nvidia_smi"}
                or any(not isinstance(v, str) or not v or "\x00" in v for v in self.model_host_probe.values())):
            raise ValueError("Invalid model_host_probe configuration")
        if self.model_host_probe and not {"endpoint", "node"} <= set(self.model_host_probe):
            raise ValueError("Bind model_host_probe to its endpoint and Windows Node executable")
        for name in ("model_load_timeout", "model_cancel_grace"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 1 <= value <= 3600:
                raise ValueError(name + " must be between 1 and 3600 seconds")
        for name in ("model_ram_reserve_mb", "model_vram_reserve_mb", "model_critical_ram_mb"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 65536:
                raise ValueError(name + " must be an integer from 0 through 65536")
        try:
            endpoint = urlsplit(self.endpoint)
            host = endpoint.hostname
            endpoint.port  # Validate malformed port syntax.
        except ValueError as exc:
            raise ValueError("Invalid local model endpoint") from exc
        if (endpoint.scheme not in ("http", "https") or not host
                or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment):
            raise ValueError("endpoint must be a local HTTP(S) URL without credentials or query")
        if host != "localhost":
            try:
                address = ipaddress.ip_address(host)
            except ValueError as exc:
                raise ValueError("endpoint must use localhost or a private IP address") from exc
            private_ranges = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")
            if not (address.is_loopback or any(address in ipaddress.ip_network(n) for n in private_ranges)):
                raise ValueError("Remote model endpoints are disabled")
        if (isinstance(self.context_tokens, bool) or not isinstance(self.context_tokens, int)
                or not MIN_CONTEXT_TOKENS <= self.context_tokens <= MAX_CONTEXT_TOKENS):
            raise ValueError(f"context_tokens must be an integer from {MIN_CONTEXT_TOKENS} through {MAX_CONTEXT_TOKENS}")
        if self.reasoning_effort not in ("none", "minimal", "low", "medium", "high", "xhigh"):
            raise ValueError("Unsupported reasoning_effort")
        if self.network_mode not in ("auto", "offline"):
            raise ValueError("network_mode must be auto or offline")
        if self.instruction_policy not in ("leading", "preserve"):
            raise ValueError("instruction_policy must be leading or preserve")
        if (isinstance(self.max_output_tokens, bool) or not isinstance(self.max_output_tokens, int)
                or not MIN_OUTPUT_TOKENS <= self.max_output_tokens <= MAX_OUTPUT_TOKENS):
            raise ValueError(f"max_output_tokens must be an integer from {MIN_OUTPUT_TOKENS} through {MAX_OUTPUT_TOKENS}")
        if self.max_output_tokens >= self.context_tokens:
            raise ValueError("context_tokens must exceed max_output_tokens")
        if isinstance(self.temperature, bool) or not isinstance(self.temperature, (int, float)) or not math.isfinite(self.temperature) or not 0 <= self.temperature <= 2:
            raise ValueError("temperature must be a finite number from 0 through 2")
        object.__setattr__(self, "state_dir", str(Path(self.state_dir).expanduser().absolute()))
        object.__setattr__(self, "endpoint", self.endpoint.rstrip("/"))
        from .model_profiles import validate_model_profiles
        validate_model_profiles(self)

    @classmethod
    def from_env(cls, config_path=None):
        """Read defaults, one JSON file, then environment overrides; never write."""
        explicit = config_path or os.environ.get("LOCAL_HARNESS_CONFIG")
        path = configuration_path(config_path)
        values = {}
        if explicit or path.exists():
            try:
                values = read_values(path)
            except (OSError, ValueError) as exc:
                raise ValueError(f"Cannot read runtime configuration: {path}") from exc
            values = migrate_values(values)
        env_names = {
            "executable": "DSH_EXECUTABLE", "endpoint": "LOCAL_LLM_ENDPOINT",
            "model": "LOCAL_LLM_MODEL", "state_dir": "LOCAL_HARNESS_STATE_DIR",
            "web_port": "LOCAL_HARNESS_WEB_PORT",
            "web_search_provider": "LOCAL_HARNESS_WEB_SEARCH_PROVIDER",
            "context_tokens": "LOCAL_LLM_CONTEXT_TOKENS",
            "network_mode": "LOCAL_HARNESS_NETWORK_MODE",
            "instruction_policy": "LOCAL_LLM_INSTRUCTION_POLICY", "max_output_tokens": "LOCAL_LLM_MAX_OUTPUT_TOKENS",
            "temperature": "LOCAL_LLM_TEMPERATURE",
            "permission_mode": "LOCAL_HARNESS_PERMISSION_MODE",
        }
        for key, env_name in env_names.items():
            if env_name in os.environ:
                value = os.environ[env_name]
                try:
                    values[key] = (float(value) if key == "temperature"
                                   else int(value) if key in ("context_tokens", "max_output_tokens", "web_port") else value)
                except ValueError as exc:
                    raise ValueError(f"Invalid {env_name}") from exc
        if "executable" not in values:
            values["executable"] = default_deepseek_executable()
        from .model_profiles import reasoning_overrides
        reasoning_overrides()  # Validate the execution-only value independently of legacy settings.
        config = cls(**values)
        object.__setattr__(config, "_source_path", str(path.absolute()))
        return config


def configuration_path(path=None):
    return Path(path or os.environ.get("LOCAL_HARNESS_CONFIG") or
                "~/.config/local-llm-harness/config.json").expanduser()


def read_values(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate configuration key: " + key)
            result[key] = value
        return result
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError("Configuration must be a regular JSON file of at most 64 KiB")
    value = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    if not isinstance(value, dict):
        raise ValueError("Runtime configuration must be a JSON object")
    return value


def migrate_values(values):
    values = dict(values)
    version = values.get("schema_version", 1)
    if type(version) is not int or version not in (1, 2, 3):
        raise ValueError("Unsupported configuration schema_version")
    if version == 1:
        values.pop("timeout_seconds", None)
        if "deployment" not in values and isinstance(values.get("model_host_probe"), dict):
            node = values["model_host_probe"].get("node", "")
            if isinstance(node, str) and node.lower().endswith(".exe"):
                values["deployment"] = "wsl-windows"
        executable = values.get("executable", "")
        if isinstance(executable, str) and "-qode." in executable:
            values["legacy_codex_executable"] = values.pop("executable")
        values["schema_version"] = 2
    if version in (1, 2):
        values["legacy_codex_executable"] = values.get("executable", values.get("legacy_codex_executable", ""))
        values["executable"] = default_deepseek_executable()
        values["terminal_harness"] = "deepseek"
        values["schema_version"] = 3
    unknown = set(values) - {item.name for item in fields(RuntimeConfig)}
    if unknown:
        raise ValueError("Unknown runtime settings: " + ", ".join(sorted(unknown)))
    return values


@contextmanager
def settings_lock(path=None):
    import fcntl
    target = configuration_path(path)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (target.parent / (target.name + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield target


def _write_settings(config, target):
    from .state import atomic_write
    validated = RuntimeConfig(**asdict(config))
    text = json.dumps(asdict(validated), indent=2, allow_nan=False) + "\n"
    if len(text.encode()) > 65536:
        raise ValueError("Configuration exceeds 64 KiB")
    if target.exists() or target.is_symlink():
        read_values(target)
        previous = target.read_bytes()
        if previous == text.encode():
            return None
        backup = target.with_name(target.name + ".before-setup-" + time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
        descriptor = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as output:
            output.write(previous)
            output.flush()
            os.fsync(output.fileno())
    else:
        backup = None
    atomic_write(target, text)
    return backup


def save_settings(config, path=None):
    """Validate, back up original bytes, then atomically replace saved settings."""
    with settings_lock(path) as target:
        return _write_settings(config, target)


def update_settings(edit, path=None):
    """Read, edit and atomically save while holding the shared configuration lock."""
    with settings_lock(path) as target:
        config = edit(saved_settings(target))
        backup = _write_settings(config, target)
        return config, backup


def saved_settings(path=None):
    """Load saved defaults for editing, independently of session overrides."""
    target = configuration_path(path)
    values = migrate_values(read_values(target)) if target.exists() or target.is_symlink() else {}
    if "executable" not in values:
        values["executable"] = default_deepseek_executable()
    return RuntimeConfig(**values)
