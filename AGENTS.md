# Local LLM Harness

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

- `flight_chat.py`: browser interface and local HTTP routes.
- `local_harness/config.py`: validated application configuration.
- `local_harness/runtime.py`: pinned Codex app-server integration.
- `local_harness/relay.py`: bounded local Responses-provider compatibility.
- `local_harness/network.py`: Auto/Offline internet availability policy.
- `tests/`: deterministic runtime, HTTP, and network-policy checks.
- `start-flight.sh`: starts this checkout's browser helper without loading a model.
- `scripts/load_model.py`: explicit model loading with an optional pinned SDK.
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

Keep model communication separate from application behavior. Isolate
provider-specific requests and response handling so changing models
does not require rewriting tools or interfaces.

Reuse the selected upstream agent runtime through its supported SDK or
protocol before implementing another agent loop, context manager, or
session store. Keep application controls and presentation outside that
runtime. Pin compatible SDK/runtime versions, verify upgrades, and
document a concrete integration gap before maintaining a core fork.
The selected runtime and comparison evidence belong in docs/HANDOFF.md.

Keep harness startup separate from inference-server and model lifecycle
operations. Use the configured backend; do not silently start another
runtime or load a fallback model when the selected backend is unavailable.
Keep platform-specific launch, path, and process behavior at explicit
boundaries, and verify each environment before claiming support.

Keep file operations separate from interface code. Apply shared
permission checks before executing operations.

Keep configuration loading and validation in one authoritative
implementation. Pass validated settings to the components that need
them.

Place automated tests under `tests/`. Keep test fixtures separate from
personal files and runtime data.

Introduce focused modules as functionality grows. Avoid putting
unrelated behavior into `flight_chat.py` or a generic utility module.
Create directories when needed; avoid empty scaffolding.

Preserve existing entry points and browser behavior unless the task
requires changing them.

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

When embedding an upstream runtime, verify that every enabled native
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

Run applicable commands from the repository root in Ubuntu:

```bash
python3 -m py_compile flight_chat.py
python3 -m unittest discover -s tests -v
bash -n start-flight.sh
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
