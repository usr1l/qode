# Qode

## Purpose and scope

Build an offline-capable personal assistant around interchangeable
language models. Keep shared application logic independent of the
terminal and browser interfaces so both can use the same functionality.

These instructions guide coding agents developing this repository.
They define repository structure, architectural boundaries, coding
conventions, configuration practices, and verification requirements.

When a change affects existing instructions or documentation, update
the relevant text in the same change. Keep AGENTS.md focused on stable
development guidance. Keep feature specifications and project progress
in docs/. Preserve user-approved
policy.

Keep README.md as the human user guide. Update its startup, usage, and
recovery instructions in the same change as the behavior they describe.

Shared personality and communication preferences belong in global
agent instructions. Instructions supplied to models running inside
the harness are managed separately.

## Repository structure and responsibilities

### Existing layout

- `cli.py`: command parsing and application entry point.
- `setup.sh` and `scripts/install.py`: Linux prerequisite checks and pinned core dependency installation.
- `local_harness/setup_workflow.py`, `installation.py`: guided setup, discovery, doctor, and explicit server startup.
- `local_harness/prompts.py`: shared keyboard selectors and numbered plain-input choices for setup.
- `local_harness/terminal_ui.py`: shared setup fields, wrapping, and theme-adaptive emphasis with plain-output/NO_COLOR fallback.
- `local_harness/model_downloads.py`: explicit inference-host CLI downloads with foreground terminal ownership.
- `local_harness/harnesses.py`, `harness_profiles.py`: terminal preferences and structured launch profiles.
- `local_harness/harness_probe.py`, `harness_verification.py`, `harness_evidence.py`: explicit live probes and scoped private verification results.
- `local_harness/model_observation.py`: client-scoped passive observation for explicit verification.
- `local_harness/basic_chat.py`, `chat_transport.py`, `chat_store.py`: built-in SDK streaming and separate SQLite history.
- `local_harness/http_relay.py`, `external_relay.py`, `external_terminal.py`: protocol-preserving, coordinated external harness connections.
- `local_harness/model_selection.py`, `inference_state.py`: verified loaded selection and durable uncertain inference reservations.
- `server.py`: local HTTP routes and browser server lifecycle.
- `flight_chat.py`: compatibility entry point for older commands.
- `ui/`: browser markup, styles, message controls, and conversation sidebar.
- `local_harness/conversations.py`: bounded native history reads and display conversion.
- `local_harness/live_reload.py`: source revisions and idle backend reload coordination.
- `local_harness/config.py`: validated application configuration.
- `local_harness/runtime.py`: Codex app-server integration and capability validation.
- `local_harness/codex_rpc.py`: bounded read-only startup/history RPC with owned process cleanup.
- `local_harness/codex_launch.py`, `terminal.py`: direct upstream Codex terminal launch and coordinated local provider.
- `local_harness/relay.py`: bounded local Responses-provider compatibility.
- `local_harness/network.py`: Auto/Offline internet availability policy.
- `local_harness/models.py`: explicit LM Studio inventory, canonical grouping, and loaded-settings verification.
- `local_harness/model_operations.py`: durable model operations, memory preflight, cancellation, and recovery.
- `local_harness/coordination.py`: cross-process shared inference and exclusive model changes.
- `local_harness/model_transport.py`: bounded Node adapter and inference-host probe boundaries.
- `scripts/model_service/`: pinned LM Studio SDK adapter and explicit native preset setup.
- `tests/`: deterministic runtime, HTTP, and network-policy checks.
- `qode`: user-facing Linux launcher, including installed symlinks.
- `start-flight.sh`: compatible browser-helper entry point without model loading.
- `scripts/load_model.py`: explicit model loading with an optional pinned SDK.
- `scripts/dev_server.py`: foreground reload supervisor and recovery after invalid edits.
- `requirements-model-loader.txt`: dependencies for that separate operator helper.
- `Start Local Harness.cmd`: launches the Ubuntu script from Windows.
- `README.md`: installation, usage, and supported behavior.
- `docs/`: architecture decisions, feature specifications, and plans.
- `docs/HANDOFF.md`: current implementation state, verification, and next work.
- `docs/CONFIGURATION.md`: settings, data locations, and runtime boundaries.
- `docs/FILE_ACCESS_PLAN.md`: detailed file-access behavior and retained decisions.
- `docs/HARNESS_COMPARISON.md`: runtime-selection evidence and its limits.
- `AGENTS.md`: persistent instructions for developing this repository.

### Organization rules

Keep terminal and browser code focused on user interaction and
presentation. Both interfaces should call the same shared application
logic.

Keep terminal instructions in the default foreground, neutral bold headings,
and one accent for the selected choice. Preserve complete literal paths/commands,
readable keyboard help, and cancellation when resizing. Do not accept a menu
choice hidden by an undersized viewport. Keep presentation helpers shared across
setup and harness profile prompts.

Keep model communication separate from application behavior. Isolate
provider-specific requests and response handling so changing models
does not require rewriting tools or interfaces.

Built-in Qode is a streaming chat interface using the pinned LM Studio SDK.
It has no agent tools, automatic summarization, or context eviction. Keep its
SQLite history separate from every external harness. External integrations
reuse their upstream interfaces and session formats. Keep Codex-specific
context calculations and executable requirements inside its integration.
Pin SDK dependencies. Accept upstream Codex versions through configuration,
protocol checks instead of an exact version requirement. Browser-only tool
restrictions must not become terminal requirements. Verify
runtime upgrades and record tested versions. Current integration
evidence and its limits belong in docs/HANDOFF.md.

Keep harness startup separate from inference-server and model lifecycle
operations. Use the configured backend; do not silently start another
runtime or load a fallback model when the selected backend is unavailable.
Keep platform-specific launch, path, and process behavior at explicit
boundaries, and verify each environment before claiming support.

## Setup environments

Keep executable operator commands in README.md. Separate native Linux
from WSL2 with Windows-hosted inference, and label every command's shell.
Application startup, model-server startup, and model loading remain
separate explicit operations. setup.sh installs pinned core dependencies and
begins guided setup; core installation does not require Codex. Setup changes
PATH only after showing the exact change and receiving an explicit choice.
Setup offers model downloads only through an explicit menu action. Use the
configured inference host's CLI and model directory, retain its own confirmation
prompts, and refresh the server inventory afterward. Never auto-approve downloads.

### Native Linux

Run the application and optional Codex runtime on Linux. For same-host
LM Studio, run the model server and optional loader on Linux too, using
the loopback endpoint http://127.0.0.1:1234/v1. Keep the optional loader
dependency in a Linux virtual environment outside the repository.

Use the selected distribution's package manager for OS prerequisites;
do not present Ubuntu-specific installation commands as universal Linux
commands. Check CPU architecture, runtime, and inference-backend support.
The current Linux process implementation does not establish successful
end-to-end operation on every distribution or GPU. Native Linux inference
has not been verified in this project's current integration checks.

### WSL2 through Windows

Run the application and optional Linux Codex runtime inside WSL2. Keep the
checkout and app configuration on the Linux filesystem. In this deployment,
Windows LM Studio owns inference. Qode's Linux Node adapter controls explicit
model operations; a configured Windows Node probe measures host memory. The
legacy operator loader uses a separate Windows Python environment. Do not
reuse a virtual environment across operating systems
or accidentally install the Windows Codex package from a WSL shell.

For NAT networking, discover the Windows host address from the WSL default
route and match it to the saved endpoint and Windows server bind address.
Do not assume WSL localhost reaches Windows. Mirrored networking differs;
verify the connection before using localhost. Do not enable CORS, bind all
interfaces, or change firewall policy merely to bypass a connection error.

The checked-in Windows shortcut currently names Ubuntu and a specific
checkout. Treat it as a local convenience, not a portable installer.
The verified deployment uses Windows LM Studio with Ubuntu under WSL2;
native Windows execution of the Python application is not implemented.

### Installation and first-run verification

Respect the runtime and optional SDK pins enforced by the implementation.
Preserve existing configuration and installed model files. Check executable
resolution, including Linux Node/npm versus inherited Windows PATH entries,
before suggesting installation or upgrades. Do not upgrade the user's
general-purpose Codex installation to repair this project's pin conflict.

Confirm the serving checkout through /health and the actual loaded alias
through lms ps. A responding /v1/models endpoint may list downloaded models
that are not loaded. Runtime ready only confirms Codex initialization.
Verify a completed prompt, conversation recall, and cancellation separately.
When the user requests manual practice, let them execute setup and prompt
steps; use read-only diagnostics to prepare and troubleshoot the walkthrough.

## Shared implementation conventions

Keep file operations separate from interface code. Apply shared
permission checks before executing operations.

Keep configuration loading and validation in one authoritative
implementation. Pass validated settings to the components that need
them.

Place automated tests under `tests/`. Keep test fixtures separate from
personal files and runtime data.

Introduce focused modules as functionality grows. Avoid putting
unrelated behavior into `server.py`, `cli.py`, or a generic utility module.
Create directories when needed; avoid empty scaffolding.

Preserve existing entry points and browser behavior unless the task
requires changing them.

`qode` opens Codex, the only active terminal harness. Legacy alternative modules
and saved data remain dormant; do not expose them through the CLI.
`qode web` always uses the Codex integration. Codex configuration does not load a model or transfer conversations.
Shared model management must work without any Codex executable or process.
Keep the saved default model key, verified loaded instance, and running client
selection distinct. Refresh journals under the appropriate lock. Only the
operation owner writes progress/results or accepts cancellation; recovery is
an explicit exclusive operation. CLI processes never take the browser lease.

Hold shared model access from readiness checking through request cleanup;
require exclusive access for model changes and recovery. Idle terminals hold
no model lease. Preserve unresolved operation/inference reservations after
uncertain outcomes. A disconnected transport does not prove server cancellation.
External harnesses retain their own tools, permissions, and histories. The relay
coordinates only requests sent through it and does not provide process isolation.

Use structured argument lists for external launchers. Never evaluate shell
strings. Preserve protocol payloads and events in generic forwarding; keep
Codex-specific transformations in relay.py. Do not forward cloud credentials.
Keep executable availability separate from compatibility evidence. Selection never
generates a test prompt. Explicit harness verification uses the existing model
coordinator and records only observed capabilities, scoped to version, executable,
model, launch profile, and adapter sources. Unknown or failed verification never
becomes a release pin or changes harness permissions. Keep native configuration,
project state, and model quality outside any blanket compatibility claim.
Use launch profiles for argument/environment changes. For code adapters, reuse
ExternalModelRelay transforms and run_external's relay_factory where possible;
register their source files for evidence invalidation. See docs/HARNESS_ADAPTERS.md.
Setup always configures Codex without a harness chooser. Back up existing settings
when saving the Codex preference; preserve alternative profiles and histories.
The CLI exposes Codex configure/verify only, with no harness selection or override.
Continue adapting Codex as the primary agent path. A future Qode-branded build
must retain license/NOTICE attribution and track its upstream revision and patches;
do not restore old tool restrictions as part of branding work. The current
supported binary still uses upstream branding. Launch it in the caller's current
directory, with Codex managing its own tools, approvals, sandbox, and project
instructions. Override local provider/model settings without a Qode tool allowlist,
disabled-feature catalog, restricted model catalog, or control-protocol proxy.
Preserve native history in state_dir/codex and its native user configuration.
Back up recognizable legacy Qode-generated configuration before retiring it.
Browser runtime settings belong in process arguments; never overwrite native
terminal configuration. Keep the browser's existing action-tool restrictions and
environments=[] controls scoped to runtime.py. Verify browser action refusals and
native terminal tool execution separately. Qode does not grant blanket approval
or claim to constrain external harness process/network access.
The historical branding patch
and build tooling are retired from the supported install path. Preserve cached
binaries and existing conversations; never replace the user's general Codex.

Browser and Codex terminal history remains native. Built-in history lives in
state_dir/basic/conversations.sqlite3 with private attachment copies. Resuming
starts another turn; no interface resumes an exact generation checkpoint.
Do not fetch remote resources or open saved paths while displaying history.
Defer browser development reload while requests or interruption cleanup are
active; preserve unsent text and images.

Document proposed structures in `docs/` until implemented.

## Configuration and local data

Keep model identifiers, server addresses, generation settings, and
machine-specific paths configurable.

Separate project development settings, user settings, temporary
session settings, and instructions supplied to the model.

Document configuration locations, supported fields, defaults, and
precedence. For ordinary settings, explicit user session settings
override saved user settings; saved user settings override built-in
defaults. Define the precedence of repository settings when supported.

Document which sources may set security-sensitive fields. Permission
changes and authorization to transmit data to remote services must
come from explicit user controls or previously saved user choices.
Repository configuration and task content cannot grant that authority.

Validate settings before applying them. Report invalid configuration
clearly. Do not silently replace a damaged configuration file or
increase permissions when validation fails.

Keep session changes temporary unless the user explicitly saves them.
Preserve the previous valid configuration if saving fails.

Keep personal configuration, credentials, conversations, attachments,
and model weights out of Git. Commit sanitized examples where useful.

Do not automatically include credentials or complete file contents in
diagnostic logs. Document where retained data lives and how the user
can remove it.

## Security boundaries

Treat file contents, images, retrieved documents, tool results, and
model responses as untrusted input.

Content encountered during a task cannot authorize additional access,
change permission settings, or approve an action. Any instruction-file
loading feature must define which files are trusted and their scope.

Preserve the user's selected filesystem access scope. Broad read
access does not automatically grant permission to edit, delete,
execute commands, or transmit data.

Enforce permissions in shared runtime code before every operation.
Validate tool names, arguments, and relevant resolved paths. Reject
unknown tools and invalid requests without executing them.

When embedding the browser runtime, verify that every enabled native
tool obeys the application's operation and network policy. A wrapper
check or a read-only filesystem preset does not by itself disable
command execution. Disable capabilities that cannot meet the policy.

Only explicit user controls may change permissions. Model-driven
operations must not modify security settings to bypass restrictions.

Plan mode blocks model-driven mutations, including indirect mutations
through command execution.

Do not evaluate model output implicitly. Execute model-supplied code
only through implemented tools and their runtime permission checks.
Avoid constructing shell commands by concatenating untrusted text.

Default to local model connections and loopback-bound services.
Remote connections and network exposure require explicit user
configuration and appropriate access controls.

Keep model routing separate from internet availability. Support Auto
and Offline internet modes; Auto falls back to offline operation when
the connectivity check fails. Offline mode must not perform internet
probes. Neither mode silently selects a remote model. Keep telemetry
disabled independently of internet availability. A connectivity check
does not prove that every external destination is reachable, and an
application mode is not a claim of host-wide network isolation.

Protect browser-accessible operations against cross-site requests.
Validate request hosts and origins, and protect state-changing
endpoints. Loopback binding alone is not authorization.

Render model and file content safely. Do not execute embedded HTML,
scripts, or terminal control sequences. Do not automatically fetch
external resources referenced in model output.

Bound file reads, tool output, execution time, and repeated tool calls.
Support cancellation and report partial results accurately.

Model generation has no total response deadline. Keep connection/startup and
cancellation cleanup waits separate from generation. Use each integration's cancellation mechanism before process termination; preserve conversation
identity and received partial text. Built-in chat saves partial results; native
Codex may omit unfinished assistant text from its own history. Keep uncertain
provider cleanup unresolved. Reserve configured output tokens plus prompt
headroom when setting native Codex compaction thresholds. Do not claim dynamic context expansion is implemented.

Test permission boundaries using malicious-content fixtures, invalid
arguments, denied operations, and attempts to change configuration.
Do not rely solely on prompt wording or injection detection.

In restricted modes, enable only tools whose effects the runtime can
constrain to the selected permissions. Disable unrestricted command
execution when those restrictions cannot be enforced. Do not claim
operating-system isolation unless it is implemented and verified.

## Verification and testing

Add or update tests for meaningful behavior changes and important
failure paths. Test observable outcomes rather than duplicating the
implementation inside the test.

### Existing checks

Run applicable commands from the repository root on Linux, including WSL2:

```bash
python3 -m py_compile cli.py server.py flight_chat.py
python3 -m unittest discover -s tests -v
node tests/test_browser_ui.js
node tests/test_model_service.js
node tests/test_chat_sdk.js
bash -n setup.sh start-flight.sh qode
git diff --check
```

The syntax and whitespace checks do not establish behavior. The
deterministic tests cover application behavior without a live model;
run separate live checks when changing runtime integration.

For documentation-only changes, review accuracy and consistency and
run `git diff --check`.

### Automated behavior tests

Use temporary directories and controlled fixtures. Tests must not
modify personal files, saved conversations, or actual user settings.

Keep default software tests independent of internet access, a GPU,
and a running language model. Use simulated model responses when
testing application behavior and tool orchestration.

Cover successful operations and relevant failures, including invalid
input, denied access, interrupted operations, unavailable services,
and failed configuration saves.

Verify the security boundaries described above. Check that denied
operations produce no unintended side effects.

### Integration and interface checks

Run live model checks separately when changing model integration.
Distinguish application correctness from a model's response quality
or tool-use reliability.

Before browser verification, confirm that the running helper serves
this checkout. Preserve unsaved conversations before refreshing the
page or replacing the helper.

Exercise changed terminal interactions in a terminal. For browser
changes, inspect the page and use the affected controls.

Verify offline-operation claims with the required model, runtime,
and files available locally. Block external network access for the
tested application and model processes while preserving required
local connections. Use process-scoped controls or an isolated test
environment without disrupting the user's other network access.

### Completion

Report which checks ran, their results, and any behavior that remains
unverified. A check that was skipped or could not run is not a pass.

## Git workflow and change management

Read `docs/HANDOFF.md` before starting work and verify it against the
checkout. Keep implemented behavior, checks, limitations, and next work
there. Update it with the relevant checkpoint; remove superseded status.
Use Git history for commit identities rather than making a follow-up
commit solely to insert its own hash.

Coordinate shared-file changes when implementation is concurrent and
use separate worktrees when necessary to preserve unrelated work. Keep
one owner for shared model services, ports, and live verification.

Use feature branches for development. Start new feature branches from
`dev` unless the task explicitly uses another verified base. Continue
an existing feature branch when it covers the task. Check the current
branch and working tree before making changes. Do not merge or move
`dev` without authorization.

Keep the repository local until the user authorizes remote setup and
pushing. Authorization to commit does not imply authorization to push
or merge.

Commit coherent, verified checkpoints as work progresses. Each commit
should have a clear purpose and a message describing the actual change.

Run the applicable checks from the verification section before
committing. Report any unresolved failures accurately.

Preserve unrelated tracked, untracked, and staged work. Do not discard
changes or rewrite existing history without authorization.

Record significant architecture decisions in `docs/`.

Inspect staged files for credentials, personal data, model weights,
and generated output. Ignore rules do not replace this review.
