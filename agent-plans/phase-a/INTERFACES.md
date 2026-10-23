# Phase A interface contract

Contract version: A0-1, 2026-10-23. This freezes the interfaces for the three-agent controls batch in [PLAN.md](PLAN.md). It specifies code to implement; it does not claim that code exists. Changes to this contract require coordinator review before dependent workers change their implementations. Future model/tool/event contracts are outside this controls dispatch and must be defined before their later work packages begin.

## Scope and dependency direction

Implement terminal controls, settings persistence, and pure permission decisions using Python 3.10+ and the standard library. The inspected interpreter is Python 3.10.12. No model calls, endpoint probes, inference-service startup, task-file tools, browser changes, or networking changes belong in this batch.

`cli.py` composes `config.py` and `permissions.py`. Configuration and permissions never import one another or the CLI. The data boundary is an ordinary JSON-compatible settings dictionary. A1 owns complete schema validation; A2 owns policy decisions. A3 uses their documented public functions and keeps simulated services in its tests only. No shared production stubs, dependency framework, or package installer is needed.

## Settings schema and defaults

The complete schema is below. Replace the example `task_root` with the normalized absolute Ubuntu working directory supplied by the caller. Missing configuration returns these defaults without creating a file.

```json
{
  "schema_version": 1,
  "backend": "windows_lmstudio",
  "api_base_url": null,
  "model_id": null,
  "auth_env_var": null,
  "request_timeout_seconds": 600,
  "max_output_tokens": 1024,
  "reasoning": "off",
  "task_root": "/example/working/directory",
  "permissions": {
    "read_files": true,
    "plan_mode": true
  }
}
```

Chosen dispatch defaults are plan mode on and the read preference on. The deployed model and endpoint remain unset until the user configures them. These defaults preserve broad readable scope but implement no operations. Do not add stored grants for future write/delete/execute/transmit tools.

Validation rules:

- Require exactly the documented keys, including both permission keys. Reject unknown/missing fields, unsupported versions, and duplicate JSON object keys at any depth. Do not merge an incomplete or damaged saved file with defaults.
- `schema_version` must be the integer 1, excluding `True`. `backend` must equal `windows_lmstudio` in this version.
- `api_base_url` is null or a nonempty HTTP/HTTPS origin with a hostname and optional valid port. Allow no user information, query, fragment, backslash, whitespace/control characters, or API path. An optional final `/` is normalized away. Validate syntax only; do not resolve DNS, probe the host, or treat an address as proof that it belongs to this Windows host. B1 handles connection verification.
- `model_id` is null or a nonempty string with no leading/trailing whitespace or control characters. Preserve its content; do not substitute the old `qwen` alias or a historical benchmark alias.
- `auth_env_var` is null or an environment-variable name matching `[A-Za-z_][A-Za-z0-9_]*`. Store the name only. Neither settings loading nor terminal status reads or prints its value.
- `request_timeout_seconds` is a positive finite integer/float, excluding booleans. `max_output_tokens` is a positive integer, excluding booleans. Reject JSON NaN/Infinity. `reasoning` is `off` or `on`; it is a requested setting whose actual provider support is verified later.
- `task_root` must begin with exactly one `/` and contain no backslashes or control characters. A1 normalizes it with POSIX lexical normalization: collapse repeated internal `/`, `.` and `..`, and remove a trailing slash except for `/` itself. Reject a `//` prefix rather than guessing UNC semantics. Do not check existence, resolve symlinks, enumerate a directory, or change cwd. Windows drive/UNC syntax is outside this phase; use `/mnt/c/...` until B2 implements conversion. A3 joins relative input against current task_root and delegates normalization to A1.
- Permission values must be actual booleans. A1 checks their stored shape; A2 decides what they authorize. Validation returns a detached normalized dictionary and never changes the input.

Saved user configuration is the only persisted source in Phase A. Do not discover repository configuration, read task files for settings, load `.env`, or implement instruction-file loading. Temporary UI changes override the loaded state until exit. An explicit user save persists the complete current settings.

For these validation rules, control characters mean U+0000 through U+001F and U+007F through U+009F. Apply the same range consistently in string/path checks and make such characters inert when displaying collaborator errors.

## A1 public API: local_harness/config.py

```python
from pathlib import Path

class ConfigError(ValueError):
    # Construct with (code: str, message: str); expose .code.
    # str(error) is the readable message, without file contents or secrets.
    ...

def default_config_path() -> Path: ...
def default_settings(*, cwd: str) -> dict: ...
def validate_settings(data: object) -> dict: ...
def load_settings(path: Path, *, cwd: str) -> dict: ...
def save_settings(path: Path, settings: dict) -> None: ...
```

`ConfigError.code` is `invalid_config`, `read_failed`, or `write_failed`. Use `invalid_config` for invalid data, format, or default-path input; use the I/O codes for read/save failures. Errors may identify the setting name and selected configuration path, but must not echo rejected values or the complete document.

`default_config_path()` returns `$XDG_CONFIG_HOME/local-llm-harness/settings.json` when XDG_CONFIG_HOME is nonempty and absolute; otherwise use `~/.config/local-llm-harness/settings.json`. A nonempty relative XDG_CONFIG_HOME is invalid. This function only chooses a path and creates nothing. The terminal's explicit `--config PATH` overrides that location. Tests must redirect the path/environment into temporary storage.

`default_settings(cwd=...)` and `validate_settings(...)` are pure and return fresh dictionaries, including a fresh nested permissions mapping. Normalize absolute POSIX paths lexically. Reject a relative `cwd` rather than guessing a working directory.

`load_settings(...)` reads only the explicitly selected settings file. A missing file returns defaults. A non-regular file, final-path symlink, or inaccessible file raises `read_failed`; invalid UTF-8/JSON, oversized input, or invalid schema raises `invalid_config`. It must not silently reset or write anything. Cap settings input at 64 KiB, reading at most that limit plus one byte. Accept UTF-8 with or without a BOM. The existing parent directories need not be rejected merely because an ancestor is a symlink.

`save_settings(...)` validates before touching the destination and enforces the same 64 KiB serialized limit. Reject an existing final-path symlink or non-regular target. Create missing configuration directories only during an explicit save. Use a temporary file in the destination directory, flush its contents, and atomically replace the destination. Use private file permissions where supported without changing unrelated existing directory permissions. Write UTF-8 JSON with a final newline. A validation, serialization, temporary-write, or replacement failure preserves the previous destination and raises an appropriate `ConfigError`; clean up the temporary file. Do not truncate the destination in place. Do not claim protection against every crash or hostile filesystem race.

The API has no generic permission-changing setter. A3 constructs a candidate copy, uses A2 for policy changes, and validates the complete candidate through A1 before adopting it. This avoids a second settings validator or authority rule in the CLI.

## A2 public API: local_harness/permissions.py

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Policy:
    read_files: bool
    plan_mode: bool

@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str

class PolicyError(ValueError):
    # Construct with (code: str, message: str); expose .code.
    ...

def policy_from_saved(data: dict) -> Policy: ...
def policy_to_saved(policy: Policy) -> dict: ...
def change_policy(policy: Policy, *, field: str, value: bool, source: str) -> Policy: ...
def decide(policy: Policy, operation: str, *, implemented: frozenset[str]) -> Decision: ...
```

`Policy` is a plain frozen dataclass; its direct constructor does not perform validation. `policy_from_saved` requires exactly `read_files` and `plan_mode`, both actual booleans. It is called only for the selected user configuration already loaded by A1 and does not make arbitrary dictionaries trustworthy. `policy_to_saved` returns a fresh two-key mapping. These conversion functions reject invalid input with `PolicyError(code="invalid_policy", ...)`. Functions accepting Policy require an actual Policy instance with two actual booleans. `decide` returns a denial for invalid policy rather than raising; the rules below define that exception explicitly.

`change_policy` checks in this order: invalid existing Policy raises `invalid_policy`; any source other than the string `user_control` raises `unauthorized_source`; an unsupported field or nonboolean value raises `invalid_change`. Accepted fields are `read_files` and `plan_mode`. Return a new immutable Policy; preserve the original on success and failure. The trusted terminal handler supplies the constant source marker. A future model/tool payload must never be allowed to assert its own source. This marker is provenance within the application, not OS isolation or standalone authentication.

Known operation names are `read`, `write`, `delete`, `execute`, and `transmit_remote`. A configured same-machine Windows model connection is handled separately by B1; it does not grant arbitrary remote transmission. Config saves are explicit harness operations, not model file-edit tools.

`decide` never performs an operation. Apply these rules in order:

1. Invalid Policy fields deny with `invalid_policy`. Invalid operation/implemented argument types or unknown members of `implemented` deny with `invalid_request`.
2. An unknown operation string denies with `unknown_operation`.
3. A known operation absent from `implemented` denies with `unavailable`.
4. With plan mode on, `write`, `delete`, and `execute` deny with `plan_mode`.
5. `read` allows only when `read_files` is true, returning `allowed`; otherwise deny with `permission_denied`.
6. All other operations deny with `permission_denied` in this phase, even when plan mode is off. There are no stored grants for them.

The trusted runtime supplies capability availability. Phase A always passes `frozenset()` in production. A2 tests may supply implemented operations to test future consumption of these pure decisions; that does not implement or expose a tool. There are no filesystem, environment, subprocess, or networking dependencies in this module.

## A3 public API: local_harness/cli.py and entry point

```python
from pathlib import Path

def run_cli(config_api, policy_api, *, config_path: Path, cwd: str,
            stdin, stdout, stderr) -> int: ...

def main(argv: list[str] | None = None) -> int: ...
```

The injected APIs expose exactly the functions/classes above. `cli.py` must be importable without config.py or permissions.py installed. Import the real modules inside `main`, after argument parsing; tests inject fakes into `run_cli`. `__main__.py` delegates to `main`. A3 owns `__init__.py`, which may contain a package docstring but must not eagerly import unfinished modules.

`main` accepts optional `--config PATH`, uses the actual Ubuntu startup directory as `cwd`, and supplies standard input/output/error streams. Resolve a relative `--config` against that startup directory. Do not change cwd. Support normal `--help`. Running the complete production entry point is verified at A4 after all three modules are assembled; A3 must not add substitute production modules just to make its isolated branch run.

At startup, load settings, construct Policy from the saved permission mapping, and retain a detached baseline for unsaved-change tracking. A startup configuration/policy error goes to stderr and returns 2 without entering the command loop or writing configuration. An empty line does nothing. A malformed/unknown command reports an error and leaves current settings unchanged; continue accepting commands. Non-command input explains that chat is unavailable in this phase.

Parse POSIX-style quoted tokens with `shlex.split`. For `/folders set`, reject a backslash in the raw path argument before tokenization so POSIX unescaping cannot disguise Windows syntax; use quotes for spaces rather than backslash escaping. Keep command names/options case-sensitive. Do not expand shell variables, glob patterns, execute substitutions, or interpret input as shell code. Unmatched quoting is a command error. Enforce the following grammar; additional commands require coordinator review.

```text
/help
/status
/plan
/plan on|off
/permissions
/permissions read on|off
/folders
/folders set PATH
/config
/config show
/config set KEY VALUE
/config save
/exit
```

Command behavior:

- `/help` documents every command, explicit saving, unavailable chat/tools, and the WSL-path requirement.
- `/status` reports backend, configured endpoint/model, task root, policy preferences, implemented operations, and whether session settings differ from the last loaded/default/successfully saved baseline. Endpoint or model missing means `not_configured`; otherwise connection status is `unverified`. Never claim connected/loaded/GPU-active from configuration. Dirty=false means no changes since baseline, not proof that a settings file exists.
- `/plan` and `/permissions` show current preferences. Their modifying forms call `change_policy(..., source="user_control")`, serialize the result, and validate the full candidate before replacing state. Other permission names/forms report unsupported input without storing future grants. All implemented-operation displays remain empty; read preference can be on while usable file tools remain unavailable.
- `/folders` shows task_root. `/folders set PATH` accepts one nonempty absolute or relative POSIX path token, including a quoted path with spaces. Reject a leading Windows drive prefix (`[A-Za-z]:`), `//`/UNC syntax, any backslash/control, or a leading `~` before joining so unsupported input cannot be disguised as a relative path. Join relative input against current task_root without `chdir`, then let A1 normalize and validate the candidate. Do not maintain a separate normalization algorithm, stat/read the target, or treat it as an allowlist. Explain that an explicit WSL path is required for unsupported forms.
- `/config` and `/config show` show the settings, including only the authentication environment-variable name. They must not read its value.
- `/config set` permits only `api_base_url`, `model_id`, `auth_env_var`, `request_timeout_seconds`, `max_output_tokens`, and `reasoning`. The first three accept the literal token `null` to clear the setting. Numeric fields parse JSON numbers and then use A1 validation. String fields use the parsed token verbatim. `schema_version`, `backend`, `task_root`, and `permissions` cannot be changed through this command; use their dedicated controls where available.
- `/config save` persists the complete current state to the selected file. On success update the baseline. On failure preserve session changes as unsaved and leave the previous baseline intact. Never save implicitly on another command, on exit, or on interruption.
- `/exit` or EOF returns 0. Ctrl+C returns 130 without an implicit save. If there are unsaved changes, report that they were not saved. Command errors go to stderr but do not make a later normal exit fail.

All candidate changes use a detached copy and pass A1 validation before adoption. Rendering must keep control characters from configuration values or error text inert; do not emit terminal escape sequences supplied by input. No fixed color/terminal-control library is needed. Tests should assert behavior and meaningful output, not incidental whitespace.

Examples are fixture-only and must not be used as discovered production defaults:

```text
/config set api_base_url http://192.0.2.10:1234
/config set model_id example-model
/folders set "/tmp/sample files"
/permissions read off
/plan off
/status
/config save
/exit
```

The example endpoint is illustrative. No command above connects to it. Configuring an endpoint does not grant remote-transmission authority or prove that it is the intended Windows service.

## Ownership, tests, and acceptance

A1 owns config.py and its tests; A2 owns permissions.py and its tests; A3 owns cli.py, __main__.py, __init__.py, and CLI tests. Do not create a shared test initializer, shared fixtures, new dependency manifest, or another worker's files. The three [assignment briefs](PLAN.md#the-three-agents) give exact paths and checks. The coordinator owns this contract and later combined tests.

Use `python3 -m unittest discover -s tests -p 'test_<area>*.py' -v` from each assigned worktree. With no package initializer in A1/A2 yet, their flat modules can be imported through Python's namespace-package behavior. Keep test files directly under tests; no test-package initializer is needed for this discovery form. Do not modify personal settings, live services, or browser history.

A4 must run the actual combined configuration, policy, and terminal implementations. It covers defaults without writes, temporary changes, explicit save/restart, changed-back-to-baseline tracking, invalid settings, failed saves, denied permission changes, all commands, EOF/Ctrl+C, and startup without network/subprocess effects. Fake-backed CLI tests alone do not establish integration success.

## References

These contracts and defaults are project decisions. Standard-library behavior is documented in Python 3.10's [JSON hooks](https://docs.python.org/3.10/library/json.html#json.load), [os.replace](https://docs.python.org/3.10/library/os.html#os.replace), and [unittest discovery](https://docs.python.org/3.10/library/unittest.html#test-discovery). Atomic replacement requires a supported filesystem and does not by itself establish full crash durability. The architecture and Windows-runtime constraints remain in [FILE_ACCESS_PLAN.md](../../docs/FILE_ACCESS_PLAN.md#selected-runtime-boundary).
