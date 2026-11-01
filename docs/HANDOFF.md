# Qode: current handoff

Updated 2026-11-01. Verify Git and live service state before relying on observations.

## Q6 direct-SDK benchmark checkpoint

The October 31 local-time benchmark batch adds Qwen3.5 9B Q6_K measurements to
[MODEL_TESTS.md](MODEL_TESTS.md) and the [benchmark CSVs](benchmarks/README.md).
It records 11 load profiles, 42 individual request attempts, 14 concurrent
batches and 13 load attempts, including interrupted requests and cancelled loads.
Raw prompts, model files and telemetry remain in local evidence directories.

One request processed all 130,050 input tokens within a 131,072-token window and
passed the synthetic retrieval/arithmetic fixture. Four concurrent requests
passed with 65,536 configured per slot, and three with 131,072 per slot, using
about 8K actual input tokens each. Fully occupied concurrent 64K/128K histories
remain unverified. Five-slot short success was followed by a RAM cancellation
and a separate near-64K transport failure. Six-slot 64K and four-slot 128K loads
were cancelled by the external resource thresholds, not observed OOM errors.

These were standalone LM Studio SDK 2.0.0 requests from WSL to Windows inference.
They do not establish built-in Qode, native Codex, tool, permission or recovery
integration correctness. Client monotonic and wall/SDK timings differ; both
measurements and their limits are retained. GPU ratios varied across profiles,
and sampled host-wide paging is not attributable solely to the model.

The last observed idle instance after the batch was `qwen35-q6-128k-test`, with
three 131,072-token slots, unified KV disabled, Q8 K/V and GPU ratio 0.15. This
snapshot does not change saved application defaults or guarantee current state.
The benchmark-record update is documentation/data only. CSV integrity and links,
preservation of prior rows, fixture answers, usage, timing, sampled memory and
load settings were checked against the saved evidence; whitespace checks passed.
No live inference or application tests were rerun for this record update.

## Current direction

### Claude Messages query routing correction

The installed Claude Code 2.1.258 binary contains `/v1/messages?beta=true`.
The relay previously matched the entire request target against its route list,
rejecting that valid query-bearing route with 404. Routing now validates the
URL path and preserves the query unchanged upstream. Absolute request URLs and
fragments remain rejected; the configured upstream remains fixed. A regression
test covers streamed completion, preserved query/body, and rejected targets.
The full deterministic suite and browser checks passed, together with Python,
Bash, and whitespace checks. The subsequent manual Claude retry reached LM Studio,
whose log rejected a mid-conversation system message with "System message must be
at the beginning." Claude generation remains unverified; that model-template
compatibility issue and the context-window warning remain unresolved.

Fresh setup configures Codex as the primary agent interface without a harness
chooser. Missing Codex offers the existing explicit private-install/path prompt;
declining leaves a clear configuration instruction. Setup reruns preserve saved
alternative interfaces. Advanced harness commands remain available, and the
unconfigured runtime fallback is still built-in Qode. The next adaptation direction
is a Qode-branded Codex derivative with tracked upstream patches and license
attribution. The historical branding patch has not been rebased or reactivated;
native terminal tools and permissions remain intact.

This setup checkpoint passed 216 deterministic tests (228 discovered, 12 optional
native checks skipped), 34 focused setup/download/Codex-selection checks, browser
checks, Python compilation, Bash syntax, and whitespace checks. Fixtures cover
fresh setup with Codex present or absent, declining installation, no harness menu,
and rerun preservation. No personal configuration or live inference was changed.

Built-in Qode uses the pinned LM Studio SDK
without an external agent runtime, automatic summarization, or tools. Terminal
harness selection supports upstream Codex, experimental Claude Code, and custom
structured launchers, including a curated Pi installation route. `qode web`
continues to use upstream Codex independently of that preference, without an exact
release requirement. Browser configuration, protocol, and action-policy checks remain;
the terminal uses native Codex tools and permissions.
The supported Codex path retains upstream branding. Historical branding source,
caches, binaries, and native conversations are preserved.

Server startup, model loading, and opening an interface are separate explicit
operations. There is no generation deadline, Qode idle-unload timer, model download
at ordinary startup, hosted fallback, or automatic conversation transfer.
The default context/output settings are 32,768/4,096 when the selected model
supports them; setup permits smaller windows without imposing Codex calculations
on built-in chat.

## Implemented checkpoint

`setup.sh` checks Linux Bash, Python 3.10+, Linux Node 22+, and npm, installs the
locked core dependencies, then starts guided setup. `qode setup` verifies the
selected endpoint, distinguishes native Linux from WSL with Windows inference,
discovers executable/connection candidates, selects settings, configures Codex on
fresh installs (preserving saved alternatives on reruns), and
offers an optional user-local launcher. PATH edits require an explicit choice
after the exact addition is displayed. Missing system prerequisites produce
platform-specific guidance. No Codex installation is required by core commands.
Setup may finish without a downloaded model once the server is reachable.

Settings keep their original location. Version 1 migration is read-only until
an explicit save, which backs up original bytes and atomically replaces validated
JSON. Invalid settings are preserved. Saved default download keys, verified loaded
instance pointers, and running client selections are distinct. Fresh loads send
portable context settings; the laptop's GPU ratio and native presets remain
optional saved machine configuration. Existing history/model files are not moved.

`qode doctor`, `harness list/select/configure/verify`, `server start/status`, `models`, `load`,
`unload`, and `model recover` use shared implementations. Model operations no
longer import or start Codex. CLI processes do not acquire the browser lifetime
lease. Operation journals refresh under lock, report owner/phase, reject stale
writers, and scope cancellation to the owning client. Standalone unload verifies
its outcome and retains uncertainty after a lost result. SDK helpers have their
own process session so terminal Ctrl+C requests scoped cancellation through Qode.

Built-in chat streams text and supported images, stores private SQLite history
and attachment copies under `state_dir/basic/`, and provides `/help`, `/new`,
`/resume`, `/attach`, `/model`, `/status`, and `/quit`. Interrupted text is saved
as a partial result under the same ID. Resume starts another turn. The SDK uses
`stopAtLimit`; context exhaustion retains history. Conversation writer locks
prevent two concurrent turns in the same built-in conversation.

Shared provider forwarding covers Responses, Chat Completions, Anthropic Messages,
and model listing. Generic forwarding preserves payload/event bytes, required
protocol headers, and upstream errors. Codex transformations stay separate.
Cloud authentication headers are not forwarded. Shared model access starts
before readiness checks and lasts through cleanup; idle terminals hold none.
Relay workers are tracked at shutdown. A missing final provider result leaves
an unresolved inference reservation, including after native Codex interruption.
`qode model recover` inspects it; explicit confirmation follows checking/stopping
work in LM Studio. Native Codex history is preserved. Browser-only tool
restrictions remain; external terminals use their own tool and permission policies.
External harnesses retain their own tools, permissions, histories, and process
network access. The relay coordinates only requests sent through it.

Implementation details: [CONFIGURATION.md](CONFIGURATION.md),
[TERMINAL.md](TERMINAL.md), [CODEX_RUNTIME.md](CODEX_RUNTIME.md), and
[SETUP_IMPLEMENTATION.md](SETUP_IMPLEMENTATION.md). Earlier dated implementation
and model benchmarks remain in Git history and [MODEL_TESTS.md](MODEL_TESTS.md).
They do not establish current service availability or the new built-in behavior.

## Verification

The full Python suite passed 152 tests with upstream Codex 0.163.0 enabled against
controlled local providers. This includes native PTY labels, clarification,
action refusal, interruption/recovery, compaction, browser/terminal history,
concurrent clients, cross-process journal ownership, and the built-in PTY path
with Codex absent. Python 3.13 emits the existing fixture-only forkpty warning.
Two additional targeted server-command tests pass for explicit startup and failed-host-CLI behavior.
The browser handler, model-service, and built-in SDK JavaScript suites pass.
Python compilation, Bash syntax, and whitespace checks pass.

A fresh temporary checkout installed the pinned dependencies through setup.sh.
Actual CLI runs against an empty local fixture server passed first setup,
repeated setup, declining PATH registration, harness selection, server status,
model inventory, and doctor with CODEX_EXECUTABLE pointing to a nonexistent file.
Atomic-save failure and exact backups, existing history preservation, smaller
model defaults, WSL route discovery, and Windows Node rejection have fixture
coverage. Relay fixtures cover the four routes, fragmented SSE, silent prefill
beyond the connection timeout, errors, disconnects, and shutdown cleanup.
Built-in SDK fixtures cover images, streamed text, context exhaustion,
acknowledged interruption, and client disposal.

Tested software: Linux Python 3.13.1, Linux Node 22.20.0, @lmstudio/sdk 2.0.0,
and upstream Codex CLI 0.163.0 installed separately in a temporary directory.
The general Codex installation was not replaced. Claude Code 2.1.258 was found
by version discovery; its local-model inference was not tested. Claude/custom
launch argument and environment mapping checks use fixtures. Pi was not installed.

The configured Windows-hosted LM Studio endpoint could not be reached during
the initial implementation checkpoint. The later Windows server-preparation
checkpoint below records successful connectivity. Real generation, image
inference, cancellation, and model switching remain unverified for this change.
No model was loaded/unloaded,
no LM Studio server was started, and no personal settings were saved by these checks.
A physical clean Linux install, native Linux GPU inference, a clean WSL/Windows
host install, browser visual inspection, and live external harness inference
remain unverified. Do not describe fixture coverage as those live checks.

## Setup keyboard-selection checkpoint

Fixed setup choices now use Up/Down and Enter through `local_harness/prompts.py`:
inference host, downloaded model, terminal harness, endpoint protocol, and yes/no
confirmations. Saved choices start highlighted and confirmations start at No.
Free-form paths, addresses, and JSON retain text entry. The later context-selection
checkpoint adds presets for that setting. Plain input streams and dumb terminals
use numbered choices. No dependency was added.
Esc, Ctrl+C, EOF, and SIGTERM restore the terminal's input mode and cursor;
cancellation does not infer approval. An already-running setup needs a restart
to load the selector code.

All 150 non-native Python tests passed (160 discovered, 10 optional native tests
skipped), along with browser handlers, Python compilation, Bash syntax, and
whitespace checks. PTY checks cover arrow and fragmented-key navigation, saved
defaults, explicit confirmation, large lists in a small terminal, untrusted
labels, cancellation, EOF, and signals. A real `qode setup` subprocess selected
the Windows host with arrow keys, reached text entry, and cancelled while
preserving fixture settings/history. The existing native Codex integration
was unchanged and was not rerun for this checkpoint. No personal setup or
inference-host operation was performed.

## Windows server-preparation checkpoint

The manual setup walkthrough found the Windows server stopped. Starting it on
port 1234 initially produced a Windows loopback-only listener, while Qode's WSL
NAT endpoint targeted the Windows WSL adapter. Read-only inspection confirmed
the listener and adapter mismatch. The user explicitly stopped and restarted
LM Studio bound to the current Windows WSL adapter address. Windows listener
inspection then matched that address, and a WSL GET to `/api/v1/models` returned
HTTP 200 with a valid six-entry inventory. This verifies this host's server
startup, targeted binding, and inventory reachability, without a generation or
model load/unload operation. No CORS or firewall setting was changed.

README setup instructions now describe the Windows prerequisite and both shells,
derive the current host address instead of embedding it, inspect the listener,
and verify WSL access before entering the wizard. `qode server start` remains a
port-only invocation; the documentation explicitly directs NAT deployments that
need `--bind` to the Windows startup command. Windows listener configuration is
not automated by the wizard. Documentation syntax, local links, and whitespace
were checked; application tests were not rerun for this documentation-only change.

## Setup model-download checkpoint

The model selector names the inference host and ends with an explicit `Download
a model...` action. An empty inventory offers that action and `Continue setup
without downloading a model`, with continuing selected by default. Existing
downloaded models and saved preferences retain their selection behavior.
`local_harness/model_downloads.py` launches the configured inference host's own
`lms get` through the existing foreground process helper. Structured arguments
preserve paths with spaces, with no shell evaluation or automatic approval flags.
Windows inference requires the configured Windows `.exe`, rather than silently
downloading into a Linux model directory. The host CLI owns its model store,
variant choices, download confirmation, and partial files. No model is loaded.
Returning from or interrupting the downloader refreshes the HTTP inventory and
returns to selection. A missing CLI returns to the menu with an error. Failed
inventory refresh exits setup without saving settings or changing history.

All 158 non-native Python tests passed (168 discovered, 10 optional native tests
skipped). The browser, model-service, and built-in SDK JavaScript suites, Python
compilation, Bash syntax, and whitespace checks passed. Eight added tests cover
explicit download selection from empty and populated lists, no implicit download,
host CLI validation, missing CLI, noninteractive use, interrupted/failed children,
inventory refresh, and settings/history preservation after a refresh failure.
Real Linux PTYs exercise the foreground handoff to a fake Windows-named CLI,
its confirmation, Ctrl+C, the refreshed selector, and terminal restoration.
No network or real model files are used by those tests.

The installed Windows CLI (commit `69d945a`) was inspected with `get --help`.
Its flags differ from the current online examples; the integration uses the
common bare `get` invocation. [LM Studio's download guide](https://lmstudio.ai/docs/cli/local-models/get)
documents its model directory and default recommendations. Actual interactive
Windows CLI downloading and clean native Linux downloading remain unverified;
no weights were downloaded by these checks. README was updated after behavior
verification. A running wizard needs a restart to show the new menu action.
In the subsequent manual walkthrough, a user-supplied screenshot showed the
Windows downloader exiting with status 1, followed by the refreshed model list
and successful selection of an existing model. That exit cause is undiagnosed;
successful Windows downloading remains unverified.

## Setup context-selection checkpoint

Context now uses the existing keyboard selector with 4K, 8K, 16K, 32K, 64K, 128K,
and 256K presets, capped to the selected model's reported context and application
limit. 32K is labeled as the suggested starting point. A valid current value
stays highlighted; nonstandard current values and the available maximum are
included. `Custom...` remains the last choice and accepts a whole token count,
retrying invalid or out-of-range values. Validation bounds are shared with saved
configuration. Smaller model limits are honored, including below the smallest
common preset. Output selection is covered by the following checkpoint. Changing
the setting does not load a model, and offered values do not establish memory fit.

All 165 non-native Python tests passed (175 discovered, 10 optional native tests
skipped), together with the three JavaScript suites, Python compilation, Bash
syntax, and whitespace checks. Seven added tests cover preset selection, saved
nonstandard values, model/application limits, invalid custom input, custom defaults,
settings/history preservation on cancellation, and atomic saving of custom values.
Linux PTYs exercise arrows, custom text entry, and Esc with terminal restoration.
No live model was loaded or used, and no personal configuration was changed.

## Setup output-selection checkpoint

Output tokens now use the same keyboard selector with 256, 512, 1K, 2K, 4K, 8K,
and 16K presets plus `Custom...`. 4K is labeled as the suggested starting point.
Valid current values, including nonstandard counts, remain selected. When a
smaller chosen context makes the current output count invalid, setup retains the
previous one-eighth-of-context fallback. Offered and custom counts are at least
one, strictly below context, and at most the shared configuration limit of
16,384. Context and output reuse one token-count selector and custom-entry
validator. Invalid custom input is retried; cancellation preserves saved
configuration and history. Loading and generation remain separate operations.

All 169 non-native Python tests passed (179 discovered, 10 optional native tests
skipped), together with all three JavaScript suites, Python compilation, Bash
syntax, and whitespace checks. Four added tests cover output presets, retained
saved values, smaller-context defaults, custom validation, and real Linux PTY
navigation/custom entry/cancellation with terminal restoration. The setup fixture
also saves custom context/output together and verifies cancellation at either
custom prompt preserves original settings and history. Existing context tests
passed after the selector reuse. No personal settings or live models were used.

## Codex version-policy checkpoint

The exact Codex release requirement is removed from setup, launch dispatch,
doctor, and the shared terminal/browser runtime. Upstream version identity is
still checked; the detected version is reported in status. Startup validates
isolated configuration, disabled active action features, and a successful
app-server initialize reply. Explicitly removed feature flags are recognized
from lifecycle metadata. Missing or enabled active controls remain errors.
The browser retains its clarification-only tool restrictions. The later direct
terminal checkpoint supersedes the former terminal restrictions.

Default executable discovery is shared between setup and runtime. Explicit
settings retain precedence; otherwise PATH is preferred, then the unversioned
private installation, then the retained older private 0.163.0 installation.
The explicit private install uses `@openai/codex` without a release suffix under
`~/.local/share/qode/codex`. Ordinary startup does not install or upgrade it.
Historical branded build pins and caches remain preserved as provenance.

Codex 0.166.0 exposed a startup race in the former close-stdin-immediately
validation. Startup and history now share bounded read-only RPC in `codex_rpc.py`;
stdin stays open until initialize returns. Responses, queues, and startup/history
waits are bounded; host action requests are rejected and owned processes/readers
are finished on success and failure. Generation still has no total deadline.
Tests cover asynchronous initialization, rejected/malformed results, unexpected
host requests, and worker cleanup after a startup timeout.

The installed upstream CLI is 0.166.0. `qode harness list` now discovers and
displays it without a pin rejection. Its five native app-server policy/lifecycle
tests passed against controlled Responses fixtures, including disabled action
refusals, images, history, interruption, long prefill, context and compaction.
A separate controlled upgrade smoke created a conversation with 0.163.0, resumed
the same ID with 0.166.0, and read back both replies successfully.

At this checkpoint, the 0.166.0 terminal advertised MCP resource and worktree
tools despite the old disabled-feature settings. Qode correctly rejected those
requests. A private control bridge initially suppressed those tools; the direct
terminal checkpoint below retires that bridge and the terminal tool policy.
The readiness-cancellation fixture uses temporary file markers so an interrupted
child cannot retain a shared event lock. Terminal request errors name any
unsupported tools under the former policy; that terminal guard is now removed.

All 192 Python tests passed with the retained upstream 0.163.0 executable,
including all ten native protocol/lifecycle/PTY tests and the new unpinned
selection, private-install fixture, configuration precedence, and RPC checks.
All three JavaScript suites, Python compilation, Bash syntax, and whitespace
checks passed. The optional installer was exercised with a fake npm in a temporary
home; no real Codex installation was changed. No personal configuration/history,
model files, or LM Studio inference were modified or used by these tests.

## Direct Codex terminal checkpoint

The user superseded the former terminal tool restrictions: selecting a harness
must retain that harness's own tools, permissions, and interface. Terminal Codex
now starts directly through `codex_launch.py`, without the clarification-only
request guard, disabled-feature overrides, restricted model catalog, or private
WebSocket control bridge. The bridge modules/tests and direct `ws` dependency
were removed; the SDK's own transitive dependency remains locked.

Qode supplies its fixed local provider/model, context/compaction, reasoning, and
telemetry settings through process arguments. `--no-daemon` scopes the provider
connection to the launched process. The normal HOME/environment and caller's
current directory are retained. Codex owns tools, MCP/plugins, project instructions,
approvals, sandbox, and any request for trust or a resume-directory choice. No
Qode override grants blanket approval or claims process-wide network isolation.
The relay continues model readiness/selection checks, request-scoped shared
access, fixed upstream routing, output adaptation, and unresolved-state recovery.
It forwards advertised tools and tool results without a tool allowlist.

Existing native sessions remain in `state_dir/codex`. Its `config.toml` is native
user configuration, separate from the general Codex profile. First direct launch
locks configuration migration and atomically renames the recognizable former
Qode-generated restrictive config to a unique `config.toml.before-native-terminal-*`
backup. User configuration without that generated signature is preserved. Failed
backup creation preserves the old file. Browser startup no longer writes native
configuration; browser-only restrictions stay in its per-process arguments and
app-server requests. History reads retain provider/home ownership while allowing
terminal sessions from other project directories. Native resume includes all
working directories and browser-created conversations.

All 195 Python tests passed with Codex 0.166.0, including eleven native
PTY/protocol/lifecycle checks. All eleven native checks also passed with 0.163.0.
The terminal fixture executes a command through the native advertised tool,
writes a temporary canary, and receives the tool result through the relay.
Other checks cover images, interruption/readiness cancellation, native resume of
a browser conversation, concurrent clients, and shared browser/terminal history.
Browser action-refusal and context/compaction checks continue to pass separately.
The terminal fixture explicitly chooses native approval/sandbox settings for its
temporary environment; the launcher does not set or bypass those permissions.

All three JavaScript suites, Python compilation, Bash syntax, whitespace checks,
and an offline npm-ci dry run passed. After the full run, eight targeted terminal
tests passed again with the final one-time migration marker, including preserving
an explicit restoration of the old settings. Tests preserve user-native config,
back up exact generated bytes, retain history, and preserve the old file after
a failed backup. These are controlled-provider checks using real Codex binaries,
not live LM Studio generation or GPU verification. Personal settings/history,
model files, and installed Codex binaries were not changed.

## Harness availability and explicit verification checkpoint

The chooser now renders short names under non-selectable `Available locally` and
`Install or configure` headers. Keyboard and numbered-input navigation retain saved
selection and cancellation. Versions, executable paths, licensing/experimental
notes, and verification details appear after selection. Harness listing separates
installation discovery from the last live probe; unknown or failed evidence is not
a launch/version gate. A configured profile named `custom` remains distinct from
the new-profile action.

`qode harness configure [NAME]` edits structured argument/environment, endpoint,
resume/image, and version mappings without selecting the harness. Codex edits its
executable and keeps its native policy. `version_args` defaults to `--version` and
can be empty for executables without a safe version command. Claude profiles honor
this mapping too. Existing settings, unrelated profiles, and native histories are
preserved. Standard model APIs reuse profiles; code adapters can use an
ExternalModelRelay transform and run_external relay factory, with registered
adapter sources for evidence invalidation. See [HARNESS_ADAPTERS.md](HARNESS_ADAPTERS.md).

`qode harness verify [NAME] [--tools]` is an explicit generation command. External
harnesses launch normally and must be exited after the reply finishes. Built-in
Qode reuses BasicChat for one SDK turn. The generation probe needs its marker in
confirmed assistant output. The optional tool probe requires an unpredictable
temporary-file value both in a tool result and in the completed reply. It retains
the harness's own trust, permissions, and approvals. Built-in tools are explicitly
unsupported; images, resume, and interruption remain not tested by this command.
No installs, server startup, model loading, retries, or hosted fallback are added.

Verification observation is scoped to newly created clients in that explicit
command. It passively observes JSON/SSE across Responses, Chat Completions, and
Messages without changing forwarded bytes or tool definitions. Shared model
access, readiness checks, owner cleanup, and unresolved reservations remain in
the existing coordinator. Partial/error responses, abnormal exits, no observed
exchange, and unresolved results do not pass. Cancellation and startup failures
record only error categories, not sensitive error text.

Private, atomic evidence lives in `state_dir/harness-verifications/NAME.json`.
It records version, model/endpoint/settings, time, and observed capabilities, with
executable/profile/adapter fingerprints. Changed identity makes previous results
stale; damaged records remain unreadable until an explicit new check. Prompts,
replies, tool output, fixture values, and environment credentials are not copied
to evidence. Ordinary test conversations remain in their native stores. Results
describe historical probes, not every native setting, project, tool, model quality,
or future release. These files never reconcile model/inference journals.

The full 213-test Python suite passed with real Codex 0.166.0 against controlled
local providers, including the new native generation/file-read verification.
All twelve native protocol/lifecycle/PTY checks passed with 0.163.0; its new
verification case passed again after final metadata changes. After fixing the
Claude version-command edge case, 53 targeted checks passed, including its added
regression test. All three JavaScript suites, Python compilation, Bash syntax,
whitespace checks, and CLI help/list checks passed. Grouped choices were exercised
in real Linux PTYs. These are fixture checks; no live LM Studio request or model
operation was performed. Personal settings/history/model files and installed
harness binaries were not changed.

## Setup interface checkpoint

The setup flow now uses neutral bold headings, the terminal's default foreground
for all instructions, and cyan only for the selected menu item. The `>` marker
retains meaning without color. Text fields share a stacked label/default/entry
layout, including custom harness creation and profile editing. Full literal paths,
URLs, install commands, and PATH snippets remain available for copying; prose
wraps independently. Harness metadata, connection results, failures, and saved-file
locations use consistent indented blocks. Connection verification prints progress
before waiting. Completion without a downloaded model gives the download-and-rerun
step rather than directing the user to a default-model load that cannot succeed.

Menus keep questions close to choices, wrap long labels, and reserve the actual
rows needed for visible groups and complete key/action help. Menus below 20 columns
or 8 rows show a bounded resize/cancel screen; Enter cannot confirm an unseen
choice. Resizing followed by a key refreshes the display. `terminal_ui.py` owns the
shared formatting and cell-width helpers. No new dependency or theme setting was
introduced. Redirected/dumb-terminal/NO_COLOR output remains plain; existing input,
confirmation defaults, cancellation, profile mappings, save/backup behavior, and
native harness permissions remain intact.

All 214 non-native checks passed (226 discovered, 12 optional native checks
skipped), together with 71 focused setup/UI/profile/download/CLI checks. Actual
Linux PTYs cover normal-contrast help, one-accent highlighting, NO_COLOR, wrapping,
narrow/tiny windows, refusal of hidden confirmation, arrows, custom input, Esc,
Ctrl+C, EOF, and terminal restoration. Isolated helper tests verify complete
paths/URLs, callback compatibility, and safe output. Download-result assertions
were updated for wrapped prose and separated error blocks without changing their
refresh/cancellation behavior checks. A full setup preview used mocked services
and temporary settings. Compilation, Bash syntax, and whitespace checks passed.

One intermediate full run hit the existing late-completion recovery test while
its worker was still alive. That unchanged test passed in isolation, and the final
full run passed. No model-operation code was changed. These are presentation and
fixture checks; no live LM Studio request, model load/unload, personal settings,
native conversations, or installed harness binaries were changed or used.

## Remaining verification

With a suitable LM Studio host, separately verify built-in generation, images,
interruption, resumed recall, explicit model switching, and recovery after a lost
transport. Verify Qode-managed host-CLI restarts and the retained bind-address
limitation. Exercise Claude Code and a configured custom launcher against real inference, recording
versions. Run first-install checks on clean native Linux and WSL2 hosts and
inspect browser controls without discarding drafts. Built-in chat and the browser
retain their existing policies. Dynamic context expansion remains unimplemented.
