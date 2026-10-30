# Qode: current handoff

Updated 2026-10-30, user-local date. Verify source and Git state before relying on recorded observations.

## Current direction

The application uses a separate Qode-branded build of pinned Codex CLI 0.163.0 directly for its terminal UI and through local stdio app-server for the browser. `qode` opens the native terminal; `qode web` starts the browser. Keep application configuration, browser presentation, explicit controls, and provider compatibility here; reuse native turns, context, terminal controls, and session persistence. Do not build another agent loop.

Linux is the application target; WSL2 with Windows-hosted inference is a deployment option. The verified laptop checkout remains in Ubuntu WSL at `/home/tkny/projects/local-llm-harness`; native Windows LM Studio owns its local model inference. Native Linux inference has not received an end-to-end integration check. The integration work originated on `feat/agent-roadmap`; the baseline before this integration was `3ea50e8`. The user authorized promoting the audited feature work to local `dev`; no push is part of this task.

Pi remains the alternative described in [HARNESS_COMPARISON.md](HARNESS_COMPARISON.md). Codex's selection does not change the saved finding that Pi completed more of the shortened benchmark workflow.

## Implemented boundaries

- `cli.py`: `qode` argument parsing, startup dispatch, and the `main()` command entry point.
- `server.py`: loopback browser/HTTP interface, validated prompt/image input, native conversation IDs, Stop, resume, export, and network-mode controls. `flight_chat.py` remains a compatibility wrapper for older commands.
- `local_harness/config.py`: strict application JSON settings and environment overrides, isolated runtime state, and pinned executable selection.
- `local_harness/permissions.py`: native permission presets, scoped approval requests, and single-use user decisions. Full access is the user-selected default; tool activation remains separate.
- `local_harness/runtime.py`: owned stdio app-server processes, native thread continuation and interruption, output-aware compaction, and action-tool restrictions. Model turns have no total response deadline.
- `local_harness/terminal.py`: native TUI process, shared local relay, loaded-model checks, native clarification questions, and foreground Ctrl+C handling. `Runtime.prepare_terminal()` supplies shared configuration and a local model catalog.
- `local_harness/state.py`: application-owned state, atomic configuration writes, and one browser backend per state directory; terminal clients do not hold this lifetime lease.
- `local_harness/coordination.py`: shared active inference, exclusive model mutations, durable unknown-operation recovery, and restart checks for older frontend processes.
- `scripts/build_codex.py` and `patches/codex/`: pinned source build, presentation patch, dependency-lock verification, and installation separate from the standard npm executable. See [CODEX_RUNTIME.md](CODEX_RUNTIME.md) for builds and controlled upstream updates.
- `local_harness/relay.py`: loopback Responses relay, explicit instruction normalization, output/temperature settings, generation without read deadlines, transport keepalives, and no provider redirects.
- `local_harness/network.py`: Auto/Offline policy with a bounded connectivity probe; loss of internet availability does not disable the local model connection.
- `local_harness/models.py`: native LM Studio inventory, canonical model grouping, reasoning capabilities, and loaded-settings verification. The browser picker uses the full canonical downloaded language-model inventory across quantizations; embedding models are excluded and incompatible context windows remain visible but disabled.
- `local_harness/model_operations.py`: durable model load/unload, advisory memory preflight, scoped cancellation, and explicit recovery.
- `local_harness/model_transport.py` and `scripts/model_service/`: pinned Node SDK transport, fixed inference-host probe, and explicit native preset setup.
- `qode` and compatible `start-flight.sh`: start this checkout only. They do not start LM Studio or load models. The Windows shortcut still invokes the WSL launcher.
- `scripts/load_model.py`: separate operator command to load the configured local alias using the tested laptop profile. It requires an explicit model key and an optional pinned SDK; application startup remains separate.
- `tests/`: fixture-based HTTP, networking, protocol, and permission-boundary checks. Native-runtime tests use a fake local Responses provider rather than GPU inference.

The initial surface supports text and explicitly supplied images. Command execution, file mutation, browser automation, subagent delegation, and model web/network tools are not enabled. Native `request_user_input` works in the terminal; the browser still lacks question controls. Browser command/file approval callbacks use scoped user decisions, while unknown host actions remain rejected. The retained future access policy is [FILE_ACCESS_PLAN.md](FILE_ACCESS_PLAN.md).

Native read-only mode alone does not prohibit commands. The pinned integration also disables execution/extension features and uses empty environments on new and resumed turns. Those environment fields are experimental in this version, so the pin and actual native-protocol checks are part of the integration contract. Do not upgrade without repeating those checks.

## Network and privacy

Auto is the user-selected default. It checks TCP reachability to `1.1.1.1:443` without prompts/application data and falls back to offline operation if unavailable. Offline performs no internet probes. The browser switch changes the current application session; the configuration file sets the saved default.

The model endpoint remains local in both modes. There is no hosted-model fallback. Telemetry, analytics, feedback, remote plugins, and web search remain disabled independently of internet availability. No model network tools are exposed yet. The setting controls supported application features; it is not a host-wide firewall or a complete audit of LM Studio's outbound traffic.

## Local setup and state

The human startup/reload/recovery procedure is now [README.md](../README.md). Advanced settings and compatibility details are in [CONFIGURATION.md](CONFIGURATION.md). Keep the user guide current as behavior changes; do not send users to dated benchmark scripts for routine startup.

Application settings: `~/.config/local-llm-harness/config.json`. Runtime state: `~/.local/state/local-llm-harness/runtime`, separate from the user's normal Codex profile. These paths are outside Git. Native sessions may contain private prompts, replies, and images. The sidebar now restores saved messages through native history reads. Browser local storage retains selection and unsent text drafts. Preserve unsent images and export interrupted partial text before a manual refresh.

The user manually changed the saved `model` identifier to `qode`, unloaded the old instance, and loaded the same Q4 descriptor under `qode` with 32,768 context and GPU ratio 0.22. The user restarted the application, obtained `42` for `17 + 25`, and confirmed same-chat recall of `17 and 25`. The model had unloaded during the walkthrough and was explicitly reloaded. At that earlier walkthrough, the loader still applied a one-hour idle TTL; later changes removed it. These manual observations establish prompt/recall behavior, not a completed manual Stop test.

The integration check explicitly loaded alias `local-harness-qwen` from the existing medium-reasoning Qwen3.8-27B UD-Q4_K_M descriptor, with 32,768 context, GPU offload ratio 0.22, q8 K/V cache, flash attention, and one parallel session. It uses the dated WSL NAT host endpoint `http://172.17.240.1:1234/v1`. Recheck the route and server before reuse. Application startup never loads this alias automatically.

## Verification

### 2026-10-30: concurrent interfaces and 4K output default

The user requested multiple terminal clients alongside the browser, then chose
32K context and 4K output for normal use. The whole-interface `.frontend.lock`
has been replaced by a browser-backend-only `.browser.lock` and request-level
shared/exclusive `.model-access.lock`. Multiple terminal clients and browser
windows can remain open. Only one browser backend owns the model journal per
state directory. It still accepts one active browser response at a time; saved
chat count is uncapped. LM Studio's prediction-slot configuration is unchanged.

Native requests hold shared model access before readiness checking until their
provider stream closes. Browser turns hold it across readiness and native
cleanup. Model operations and reconciliation require exclusive access. A
durable active/unknown journal blocks new inference after a process crash.
Older clients holding `.frontend.lock` require exit/restart before requests or
model changes; never delete a live lock file. Coordination applies to clients
sharing this state directory, not external loaders or a different state directory.
Native per-conversation writer locks remain authoritative. Terminal catalogs are
unique per client and cleaned on exit; each child receives explicit settings,
so another client cannot replace its model, context, permissions, or relay URL
by refreshing the shared configuration file. Browser model selection does not
change an already-open terminal's selection; readiness checks reject stale models.

Built-in/example output defaults and the user's saved JSON now use 4,096 with
32,768 context. A private timestamped settings backup was retained. Effective
context is 31,129 tokens; reserved output plus 2,048 headroom sets compaction to
24,985. Temporary `LOCAL_LLM_MAX_OUTPUT_TOKENS=16384 qode` remains supported and
compacts at 12,697. No generation deadline or automatic context expansion was
added. Restart existing clients to pick up the saved settings and coordination.

Real branded-runtime PTY checks passed with two terminal clients open while a
browser HTTP request completed a third conversation in the same native history.
They used different per-client output/context settings and verified catalog
cleanup. Native compaction at the new threshold and interruption/resume also
passed. Cross-process fixtures verify shared readers, exclusive model changes,
crash release, legacy-client detection, corrupt/unknown journal recovery, and
stream-lifetime ownership. The browser fixture now waits on the returned model
phase rather than pairing an old HTTP snapshot with a newer in-process busy
check; this corrects the previously recorded stale-snapshot test race.
All 117 Python tests passed against the branded binary with
`QODE_EXPECT_BRANDING=1`; both JavaScript suites and Python/shell syntax and
whitespace checks passed. All five native PTY scenarios also passed on the
user's Python 3.13.1, which emits the existing fixture-only `forkpty` deprecation
warning. No live model inference or browser visual inspection was performed.

Read-only hardware inspection identified Intel UHD integrated graphics and an
RTX 4070 Laptop GPU with 8 GB dedicated memory. Windows reports approximately
32 GB physical system RAM. Intel's displayed 16 GB is an OS shared-memory
ceiling drawn from that RAM, not an additional physical memory bank. LM Studio
selected CUDA runtime 2.41.0 and detected NVIDIA; CPU and Vulkan 2.41.0 are also
installed. Intel inference support/performance has not been tested, and no
runtime, driver, model residency, or prediction-slot setting was changed.
See [Intel's memory FAQ](https://www.intel.com/content/www/us/en/support/articles/000020962/graphics.html).

README.md remains owned by the documentation thread. Its startup section still
needs the terminal/web distinction, and its output-budget paragraph needs 4,096
and 24,985 instead of 16,384 and 12,697. TERMINAL.md and CONFIGURATION.md contain
the current commands and concurrency boundaries.

### 2026-10-30: separate Qode-branded runtime

The user approved keeping Qode branding in a separate build and preserving its
patch during upstream updates. The integration gap is compiled terminal text,
documented in [CODEX_RUNTIME.md](CODEX_RUNTIME.md). The three-file patch changes
the header, composer placeholder, and relevant onboarding/slash-command help.
Protocols, native version output, permissions, and application model settings
retain their existing behavior.

The build pins upstream release `rust-v0.163.0`, commit
`83086188ae0614bd882818ff1aa23f3194962012`, and Rust 1.95.0. A private Rust
toolchain and source/build cache were created under `~/.cache/qode/codex-build`,
without changing the shell profile or standard npm Codex installation. The
release tag's lockfile needed only its internal workspace version labels
normalized from 0.0.0 to 0.163.0. Both lockfile hashes are pinned; external
dependency versions/checksums/Git revisions are unchanged, and `--locked` remains
required. Cache source edits, untracked files, patch drift, and foreign runtime
destinations are rejected.

The optimized release build completed and installed a 314 MiB executable at
`~/.local/share/qode/runtimes/0.163.0-qode.1/codex`, alongside LICENSE, NOTICE,
and a source/patch/binary-hash manifest. Initial compilation used two jobs;
Windows available RAM fell below 1 GiB with the BF16 model resident, so the build
resumed from cache with one job. The one-job release build took 47m18s; the
Cargo phase of a subsequent unchanged cached verification build took 1.34s.
Future builds default to one job. There were three upstream unused-import/mutability warnings, with
no build errors.

All 107 project Python tests passed against the branded binary with
`QODE_EXPECT_BRANDING=1`. All four native PTY scenarios also passed separately
on Python 3.10 and the user's Python 3.13.1. They verify the visible Qode header,
placeholder/help branding, clarification answers, disabled action-tool refusal,
cancellation during readiness/streaming, and browser-to-terminal resume.
Python 3.13 emits a pre-existing test-fixture `forkpty` deprecation warning;
the application uses its existing subprocess lifecycle. Both JavaScript suites,
Python syntax, and whitespace checks passed. No GPU inference or model benchmark
was run; native provider replies are controlled fixtures.

After those checks, only `executable` in the saved user JSON was changed to the
separate runtime path; a private timestamped backup was retained beside the
settings file. Existing running sessions were not stopped and need exit/restart
to use the new binary. The configured `qode` model is a serving alias originally
used for Qwen3.8 27B Q4. It was unloaded at inspection; LM Studio still reported
Qwen3.5 9B BF16 under its own identifier as IDLE, 19.74 GB, 32K context, one slot.
No model was loaded or unloaded by that work. Its single-frontend state lease
was subsequently replaced by the concurrent-interface checkpoint above.

### 2026-10-30: full local-model picker inventory

The browser picker now uses the backend's complete canonical language-model
inventory, including Q5, Q8, and BF16 alongside Q4. Preset grouping, context
eligibility, explicit load/preflight controls, and conversation retention keep
their existing shared implementations. Models with no reported quantization
show their name without an undefined suffix. Picker labels, accessibility text,
and README usage now describe the full inventory. A failed browser-to-Qode
request gives the `qode web` recovery command, while an LM Studio HTTP error
retains its specific explanation.

Shipped browser-handler tests pass for all quantizations, selection/preflight
requests, context-disabled rows, keyboard navigation, retained conversation and
draft/image state, empty inventory, and request failure/recovery. Model-service
JavaScript checks, Python/launcher syntax, and whitespace checks pass. The full
pinned-native fake-provider Python suite passed 102 of 103 tests; the unchanged
`test_model_start_returns_before_inventory_and_can_be_cancelled` failed with
the previously documented stale `preparing` snapshot. The targeted HTTP suite
hit the same existing failure; its new full-inventory test passed.

A temporary loopback HTTP test server served this checkout's `/health`, shipped
picker asset, and real `/models` response using the saved LM Studio endpoint
and isolated temporary operation state. It returned four canonical rows:
Qwen3.8 27B Q4_K_M and Q5_K_M, plus Qwen3.5 9B Q8_K_XL and BF16. All advertised
enough maximum context for the configured 32K window; this is eligibility,
not a memory-capacity guarantee. Inventory reads did not start the model SDK
or change loaded state; BF16 remained the loaded instance.

The user's browser helper on port 8765 was stopped while the native terminal
frontend was running. That explains the observed failed browser request. The
terminal and then-current shared frontend lease were preserved. That lifetime
restriction is superseded above; restart older interfaces and run `qode web`,
then refresh after preserving unsent images or interrupted text. Visual inspection and live model switching remain
unverified; no inference or model lifecycle action was performed here.

### 2026-10-30: browser supervisor migration correction

The browser supervisor started before the terminal change launched its next
worker without an explicit `web` command. That worker entered the new default
terminal path and held the frontend lock, blocking the user's subsequent
`qode` launch. Live inspection identified supervisor PID 901909 and worker
PID 960500, with the worker owning `.frontend.lock`. Both were stopped and
the lock was verified available; LM Studio and its loaded model were unchanged.

Workers marked `QODE_RELOAD_SUPERVISED=1` now retain the browser role when
no explicit command is supplied. Explicit `chat` continues to select the
terminal. Regression coverage exercises the pre-migration child invocation
through browser startup, source reload, invalid-code recovery, and another
reload. Current supervisors still explicitly pass `web`.
All 16 targeted CLI/reload tests, Python syntax, and whitespace checks pass.

### 2026-10-30: native terminal interface

The terminal reuses the installed Codex TUI through the same isolated state,
provider identity, generation settings, and private workspace. `qode resume`
includes native app-server sessions; terminal sessions are readable through
the browser's native history API. See [TERMINAL.md](TERMINAL.md).

Native PTY fixtures use a fake local provider. They verify clarification
answers, action-tool refusal, shared history, Ctrl+C provider disconnection,
and a subsequent response in the same terminal. `worktrees` had to be disabled
explicitly because the native TUI otherwise exposed worktree/MCP tools. The
terminal exposes only `request_user_input`. No GPU inference, personal setting
change, or model load/unload is part of this implementation verification.

All four new native PTY scenarios pass, including blocked-readiness cancellation
and browser-to-terminal resume by ID. Independent cleanup probes verified a
launcher/child that ignores SIGTERM and a launcher that exits before its child;
both leave no active child, restore the foreground terminal, and release the
state lease. Native Codex can independently request a local chat title after
the main generation is interrupted.

Both complete 101-test runs passed 100 and exposed an existing timing race
in `test_model_start_returns_before_inventory_and_can_be_cancelled`. An isolated
archive of unchanged baseline `f95dbb7` reproduced it 4 times in 20 runs: the
test helper can return a stale `preparing` snapshot after completion. The model
operation implementation and that test were left unchanged. Both JavaScript
suites, Python/shell syntax, and whitespace checks pass.

The original one-frontend restriction is superseded by the concurrent-interface
checkpoint above. Model loading remains explicit through the loader or browser controls.
Terminal sessions require restart after code changes; browser hot reload
remains supported. Legacy launchers continue to select the browser.

README.md is owned by another active documentation thread and was intentionally
left unchanged here. Its startup command needs to distinguish `qode` from
`qode web`; this checkpoint's current command reference is TERMINAL.md.

### 2026-10-30: extensible model benchmark reference

[MODEL_TESTS.md](MODEL_TESTS.md) now provides the consolidated data tables.
[benchmarks/README.md](benchmarks/README.md) describes append conventions for
profiles, individual runs, context/load attempts, and published references.
The four CSV files currently contain five inventory/profile rows, 13 native
inference attempts, 11 load/context attempts, and 19 published measurements.
Detailed prior notes are retained in
[benchmarks/2026-10-29-notes.md](benchmarks/2026-10-29-notes.md).

Both Q4 at 128K and Q5 at 16K passed all three strict checks. The original
BF16 invoice remains interrupted and its assisted retry remains separate.
Reference checkpoint scores are not local quantization scores. Live inventory
was rechecked read-only; no new inference, model lifecycle action, runtime
change or saved-setting change was part of this documentation checkpoint.

CSV parsing, unique IDs, profile references, source-metric agreement, local
document links and whitespace were checked. Append future attempts rather
than replacing earlier failures, and update the overview from the CSV data.

### 2026-10-29: context tests complete; assisted BF16 invoice rerun

The requested Codex-backed context comparison is recorded in
[MODEL_TESTS.md](MODEL_TESTS.md), with profiles, actual prompt sizes,
strict/content results, latency, memory headroom, and external evidence.
Qwen3.8 27B Q4 loaded at 128K and passed all three strict checks; its
119,325-input-token retrieval took 1,548.797 seconds. Qwen3.5 9B Q8 loaded
at 256K and completed a 239,662-input-token retrieval in 1,842.322 seconds.
All five codes were correct, but its missing-record value was the string
`"null"`. Its two short answers were numerically correct but fenced, so
none of its three strict checks passed. These are small synthetic checks,
not standardized quality scores or controlled quantization comparisons.

BF16 at 128K and the authorized 64K fallback failed host-RAM preflight at
GPU ratio 0.21; neither reached inference. The user then requested 32K.
That profile loaded and passed the number sequence. Its 28,221-token
retrieval completed in 327.065 seconds with all six values correct but
fenced JSON. The initial invoice was interrupted by the external runner
at 900.251 seconds after ten provider requests and nine unavailable-input
tool calls. This did not establish a wrong arithmetic answer or a hard
model/context limit.

The user authorized benchmark clarification decisions and asked to enable
the native user-input handler. A separate external benchmark extension
enables `default_mode_request_user_input` and responds to native
`item/tool/requestUserInput`. A pinned-native fake-provider fixture verified
answer delivery and native interruption while a question was pending.
The assisted real BF16 invoice rerun has no elapsed-time cutoff. It asked
one question about Python versus manual calculation. The operator selected
manual calculation with the prompt's specified rounding rule, without
supplying computed values. It completed correctly in 375.792 seconds,
including 49.428 seconds of operator wait, but still failed strict parsing
because of Markdown fences. Original and assisted results remain separate.
The handler is enabled in the external runner only; the ordinary browser
application still lacks question controls. No command, file, or network
permission was granted. Inspect unsupported tool/input loops promptly in
future benchmark runs rather than leaving them unobserved.

Final live state: `qwen3.5-9b@bf16` remains loaded idle at 32,768 context,
one slot, queue zero, no idle TTL. The saved `qode` alias/context and model
presets remain unchanged; `qode` is not the loaded benchmark identifier.
WSL compaction remains deferred. No weights were downloaded or deleted
in this comparison. Validation includes the earlier complete 83-test Python
suite with native fixtures, both JavaScript suites, the new external native
question/interrupt fixture, benchmark-helper compilation, and documentation
whitespace checks. No browser automation was used.

### 2026-10-29: explicit 256K configuration for requested local-model tests

The user requested Codex-backed Qwen3.8 27B Q4 at 128K, Qwen3.5 9B Q8_K_XL at 256K, and Qwen3.5 9B BF16 at 128K. `RuntimeConfig` now accepts explicit context windows through 262,144 instead of 131,072, preserving the 32K default, output reserve, model-readiness checks, and saved user settings. The installed Codex CLI remains pinned at 0.163.0. A native fake-provider test verified that the 262,144 setting reports 249,036 effective tokens and retains one request without premature compaction. This proves configuration propagation, not local-model capacity or long-input quality. Boundary/reserve fixtures and the complete 83-test Python suite passed with native tests enabled. Subsequent live results are recorded above and in MODEL_TESTS.md.

### 2026-10-29: Q5 loaded at 16K and completed three native Codex checks

Detailed model/context observations now live in [MODEL_TESTS.md](MODEL_TESTS.md), including exact settings, load attempts, input sizes, output caps, reasoning use, timing, memory headroom, and untested windows. The user deferred WSL disk compaction; it was not performed.

An explicit Qwen3.8-27B Q5_K_M load at 16,384 context initially crossed the 1 GiB benchmark RAM floor with mmap enabled (811.2 MiB available). After verified cancellation, the same requested profile with `tryMmap=false` loaded successfully in approximately 24.4 seconds including setup/checks. It used GPU ratio 0.3230769231, one prediction slot, q8_0 K/V cache, Flash Attention, 512/128 batches, MTP off, and no idle TTL. Minimum sampled free RAM during the successful load was 4,528.6 MiB, with 183 MiB free VRAM. Saved Qode settings and native presets were not changed.

The existing pinned native Codex/Qode path completed three correctly graded turns: a 25-number sequence (5,636 input tokens, 113.228 seconds), invoice rounding with medium reasoning (5,752 input tokens, 509 output tokens including 469 reasoning, 244.353 seconds, correct total 72.73), and lookup/abstention across 160 records (11,982 input tokens, 185.914 seconds, all five codes and missing-record null correct). Each used one provider request; no action tool or compaction was used. Approximate native stream output rates were 2.9-3.1 tokens/s, with substantial prompt-processing and reasoning latency. These are three synthetic functional checks, not a controlled quantization comparison or a full-16K-input test. The raw input count includes native instructions.

Inference minimum sampled free RAM was 4,717.1 MiB and actual free VRAM 101 MiB; no guard triggered. At that checkpoint, Q5 was left loaded idle at 16K, one slot, queue zero, no idle TTL, under `qwen3.8-27b@q5_k_m`. The ordinary saved alias/context remain unchanged. 32K mmap-off loading, higher Q5 contexts, images, and concurrent Qode chats remain untested. External evidence: `C:\Users\zheng\Documents\Codex\2026-10-29\qwen38-q5-16k\summary.json` and accompanying protocol, provider, and resource files.

### 2026-10-29: model-operation audit fixes

The four findings from the recent-commit audit are fixed. Operation state-write failures no longer prevent active cancellation or release an unresolved load reservation; the initial save still must succeed before any mutation. Cancellation and model adoption now share an atomic boundary after provider verification, and cancelled reuse preserves the pre-existing instance. Model start performs only local argument validation and durable reservation before returning its ID, leaving provider checks to the worker. The browser ignores stale cancelled-preflight completion, errors, and cleanup, so they cannot overwrite a newer load's card or hide its Cancel control.

Validation: the combined 82-test Python suite passed with pinned-native Codex tests enabled against a fake provider, along with both JavaScript suites, Python compilation, JavaScript/launcher syntax, and whitespace checks. New regression cases cover failed active state saves, duplicate-load prevention, cancellation during verification/reuse, slow inventory with responsive status/cancellation, and stale browser preflight success/failure. Live GPU load/cancel and visual checks remain pending under the user's prior instructions. No shared model state was changed.

The user authorized committing these fixes and merging the feature work into local `dev`. The separate pre-existing staged Q5 benchmark handoff note is preserved outside this commit. No push was requested. README updates remain deferred; the next feature discussion should start with a selectable task workspace and bounded file read/search activity, then command execution and web tools.

### 2026-10-29: native presets and asynchronous model operations

Qode now loads through the pinned official Node SDK 2.0.0 adapter, using the explicitly configured server and local device only. It sends no per-load settings or TTL overrides and never calls the legacy Python loader. The one-time preset writer backs up existing descriptors, preserves unrelated YAML/reasoning fields, and refuses identity conflicts or escaping paths. The private laptop configuration prefers the existing Qwen3.8 Q4 descriptor and a new Qwen3.5 9B Q4 descriptor with the agreed full native load profile. Model weights were preserved. Alias mappings now use LM Studio's current qualified Q4 keys; the picker presents exactly two canonical Q4 rows despite additional externally downloaded formats. Q8 remains accepted by the backend and absent from the browser picker.

Model changes have durable operation IDs, asynchronous status/progress, scoped Cancel, and explicit Retry/Restore previous actions. Preflight shows estimates and measured Windows-host RAM/GPU memory separately, with warning review before mutation and another check after unloading. Unknown telemetry/low-confidence estimates require review. A one-second host-memory sampling loop requests cancellation below the configured critical floor, initially 1 GiB; probes have their own bounded waits. Cancellation waits for SDK channel cleanup and verifies the owned instance, while transport failures and unresolved cleanup remain unknown. Restart/reconciliation does not start another load. No automatic restoration or shared inference-service termination occurs. Reserves and load-only deadlines are configurable; generation retains its unlimited-response policy.

The composer has a separate loading card with stage, progress, memory details, and recovery controls. Codex readiness and verified model readiness are distinct, and unavailable/incompatible instances cannot receive chat submissions. Model operations reserve competing mutations and defer reload while preserving drafts and native conversation IDs. Status and Stop remain available while checking model readiness. [CONFIGURATION.md](CONFIGURATION.md) documents installation, settings, APIs, ownership, and recovery. README updates remain deferred at the user's request.

Verification: all 77 Python tests passed with pinned-native Codex tests enabled against a fake local Responses provider. Browser handler checks and the Node model-service behavior suite passed, including warning review, stale cancellation IDs, channel-disposal waiting, server rejection, restart/unknown recovery, failed durable saves, profile mismatch, preset preservation, and nonblocking Stop during readiness probes. Python compilation, JavaScript syntax, launcher syntax, and whitespace checks passed. Read-only checks confirmed the serving checkout and matching assets, both native preset estimates, Windows-host telemetry, and the two canonical Q4 picker rows. Both estimates reported low confidence and zero estimated context bytes, so they do not establish 32K peak-memory fit.

The bounded live Qwen3.5 load/cancel check remains pending at the user's explicit request to leave the unrelated Q5 instance running. No live model was loaded or unloaded by this implementation turn, including after another activity unloaded Q5. Other recorded SDK benchmark cancellations do not establish Qode's full load/cancel integration. Visual checks remain manual at the user's request.

### 2026-10-29: Codex Q5 pilot and cancelled 32K reloads

The user requested the Q5 checks through Codex, then a 32K context and a longer prompt. A private snapshot of committed `local_harness` at `b710ee6` initialized pinned Codex CLI 0.163.0 and submitted the invoice through native app-server and the existing Responses adapter. The first request used 5,545 input tokens. It attempted the unsupported `request_user_input` tool and entered native compaction at 8K. The user-requested context change interrupted the test after 119.926 seconds before a final answer; exclude it from accuracy counts. Native cancellation completed. No calculator-enabled Codex test has run.

Two explicit 32,768-context Q5 reloads passed preflight estimates but were cancelled before loading completed when available Windows RAM crossed the benchmark's 1,536 MiB reserve. Both used one prediction slot, Flash Attention, MTP off, evaluation/physical batches 512/128, zero context checkpoints, mmap enabled, and keep-in-memory disabled. The first used GPU ratio 0.2769230769 and q8_0 K/V cache; cancellation occurred at 957 MiB free RAM and 1,614 MiB free GPU memory. The second used GPU ratio 0.3230769231 and q4_0 K/V cache; cancellation occurred at 1,268.1 MiB free RAM and 1,002 MiB free GPU memory. The SDK 2.0.0 AbortSignal path sent explicit remote cancellation; `lms ps --json` subsequently confirmed no loaded models after each attempt. These are interrupted load observations, not out-of-memory crashes or steady-state memory measurements.

Those two attempts left the model unloaded at that checkpoint. The external runner prepared a deterministic 512-record lookup using a private 32K Codex configuration, but that longer 32K test has not executed. The later mmap-off 16K results above supersede the unloaded state without establishing 32K support. No saved application settings or unrelated source changes were modified. The benchmark's resource reserve and 900-second case cancellation do not change ordinary Qode's unlimited response policy. Evidence and reproduction scripts: `C:\Users\zheng\Documents\Codex\2026-10-29\qwen38-q5-codex\report.txt`, native protocol/provider files, and both load telemetry sets.

### 2026-10-29: cancelled invoice retried after freeing RAM

At the user's request, only the previously interrupted `invoice_rounding` request was rerun, using the exact original prompt, temperature zero, thinking off, and 160-output-token cap. It completed in 10.466 seconds without cancellation; free RAM started at 2,934.0 MiB and the sampled minimum was 2,216.7 MiB. Its answer still gave subtotal 75.95 and total 74.00 instead of 74.65 and 72.73. This establishes completion with the additional RAM, while the arithmetic failure persists under the original thinking-off settings. The earlier thinking-on retry remains the separate correct result. Evidence: `qwen38-q5-smoke/retry-freed-ram-2259.json` under the external evidence directory below. The Q5 model remained loaded, idle, queue zero, 8K context and four configured slots; no model or application settings were changed.

### 2026-10-29: later user-loaded Q5 sequential smoke checks

The user downloaded and loaded `qwen3.8-27b@q5_k_m`, then requested tests. Windows Python exercised Windows LM Studio directly at its existing `172.17.240.1:1234` address. No model was loaded/unloaded by the test, no server was restarted, and no saved application or model settings were changed. The verified load had 8,192 context, four configured parallel slots, GPU ratio 0.2769230769, Flash Attention, GPU KV offload, MTP on, eval batch 2048, and physical batch 512. The public SDK snapshot did not report K/V quantization, so do not infer it. Only one benchmark request ran at a time.

The main suite completed 11 answer checks: nine passed. It covered basic and integer arithmetic, exact number sequences, invoice rounding, strict JSON filtering, scheduling constraints, a binary-search boundary fix, lookup/abstention in a 2,056-token input, and one quoted-data instruction-boundary example. These are small synthetic checks, not a standardized quality score. The reviewed, exact binary-search patch also passed 308 trusted fixture cases; arbitrary model-generated code was not executed.

Both initial answer failures occurred with thinking off. The invoice gave an incorrect subtotal of 75.95 and total of 74.00; expected values were 74.65 and 72.73. A targeted thinking-on retry was correct, but took 121.809 seconds, used 531 reasoning tokens, and began visible output after 113.784 seconds. The filtering task selected the correct records and sum but wrapped its response in Markdown fences, failing strict JSON parsing. Explicitly prohibiting Markdown/fences corrected that output in 6.641 seconds. Both targeted follow-ups passed. All requests used temperature zero and `store=false`; most explicitly disabled thinking. The same scheduling puzzle was correct with thinking off in 7.270 seconds and on in 50.711 seconds.

Two 125-output-token number sequences took 21.608 and 22.411 seconds. LM Studio reported generation rates of 6.8599 and 6.6846 tokens/s; combined end-to-end output rate, including prompt/startup time, was 5.68 tokens/s. First visible output arrived after 3.529 and 3.858 seconds. The document lookup took 28.993 seconds with first visible output after 18.821 seconds. These are this loaded profile's measurements, not an isolated quantization/version comparison or a Qode application benchmark.

Initial free RAM was about 850 MiB. An earlier invoice attempt was cancelled through the owned HTTP socket when sampled available RAM reached 494.3 MiB, below the 512 MiB test floor. That interrupted request is excluded from answer-accuracy counts. After a ten-second idle check showed at least 2,382 MiB free, the remaining main checks resumed; their minimum sampled free RAM was 577.5 MiB. The targeted retries started after another headroom check and had a minimum of 1,299 MiB. Peak sampled whole-device GPU usage during inference was 7,625 MiB. The initial GPU guard used total-minus-used, which omits driver-reserved memory; the saved inference runs retain that limitation. The reusable test runner was subsequently corrected to read `memory.free` directly and that counter was checked without repeating inference. No GPU guard activation or CUDA OOM was observed. Whole-system resource samples include other applications and do not isolate a memory-leak cause.

Latest observed state after these tests: the same Q5 model remained loaded, idle, queue zero, 8K context, four configured slots, no idle TTL, and its native load configuration matched the initial snapshot. A post-test sample showed about 1,761 MiB free RAM and 315 MiB reported free VRAM. No concurrent, image, full-8K, 32K/128K, tool-execution, or Qode integration check was performed. Benchmark-only token caps and cancellation deadlines do not change Qode's ordinary unlimited generation policy.

Evidence is outside Git at `C:/Users/zheng/Documents/Codex/2026-10-29/qwen38-q5-smoke/`: `report.txt`, `summary.json`, `results.json` (including the cancelled attempt), `followup.json`, `targeted.json`, configuration/inventory snapshots, and the reusable runner and summarizer. The earlier 9B Q4 capacity result used a different GPU ratio, MTP setting, and memory headroom; it is not a controlled Q8-versus-Q5 speed or quality comparison.

### 2026-10-29: live model-server concurrency capacity

The user requested concurrent-request testing, optionally using the installed Qwen 3.5 model, plus explanations of GPU placement, MTP, KV cache, and standard load defaults. The installed smaller model is Qwen3.5-9B Q4_K_M, not a 27B variant. These tests targeted LM Studio directly; Qode's global server/runtime turn reservations still serialize application turns. Do not claim concurrent Qode chats were implemented or tested.

The existing Qwen3.8-27B Q4 instance had 8,192 context, four slots, GPU offload ratio 0.323076923, Flash Attention on, and its MTP load switch on. Its first 96-token single-request baseline was cancelled after sampled free RAM fell to 996.8 MiB. Parallel 27B requests were not attempted. The smaller test used 8,192 context, four configured slots, GPU ratio 0.70, Flash Attention, GPU KV offload, q8_0 K/V, batch 512, and MTP/separate drafting disabled. No persistent model defaults or application settings were changed.

Initial 9B 96-token tests generated overlapping reasoning but no final visible answers. They are not completed-answer evidence. A follow-up used `/api/v1/chat` with reasoning off and store false, asking each request for a distinct exact list of 25 integers. All seven visible responses matched. With one, two, and four active requests, respectively: total output was 125/250/500 tokens, batch wall time 7.111/8.005/12.617 seconds, and aggregate throughput 17.58/31.23/39.63 tokens/s. Two streams overlapped for 7.465 seconds; all four overlapped for 11.758 seconds. Sampled minimum free RAM was 7,778.3 MiB and peak whole-device GPU memory was 6,719 MiB. This is a short capacity trial, not a quality benchmark, version-only comparison, or 32K/64K/128K concurrency validation. All active-count trials used the same four-slot load configuration.

Important safety correction: restoring the original 27B load hit severe RAM pressure. The SDK 1.5.0 progress callback logs ordinary callback exceptions and continues loading, so raising RuntimeError did not provide immediate cancellation as the temporary test helper assumed. Sampled free RAM reached 73.3 MiB. Once loading returned, the helper unloaded that instance; subsequent `lms ps` confirmed none loaded and memory recovered. Do not rely on an on_load_progress Exception to abort loading. Further large-model tests require reliable independently controlled cancellation and adequate preflight headroom; no further 27B load was attempted. After the visible 9B follow-up, that temporary instance was also unloaded. Final observed state: no loaded models, about 13.6 GiB free RAM and 705 MiB whole-device GPU use. No unrelated application processes were stopped.

Evidence and reproducible request scripts are outside Git at `C:/Users/zheng/Documents/Codex/2026-10-29/qode-concurrency/`, including `summary.json`, `qwen35-9b-visible.json`, the earlier reasoning-only and cancelled trials, original load configuration, and load/restoration memory samples. The temporary callback-cancellation assumption was invalid; treat the saved load helper as experimental, not an established safe operator command. LM Studio per-model defaults can supply the same load options to its normal CLI; the project helper's benefit is explicit reproducibility and verification, not intrinsically faster inference. MTP off remains a fixed baseline choice without an on/off performance comparison.

### 2026-10-29: separate reasoning effort and model identity

The composer now has a separate reasoning-effort button beside the model button. Its options use LM Studio's capability metadata rather than assuming every model supports the same effort levels. Off maps to Responses `none`, binary On to `medium`, and graded choices retain their values. The effort endpoint validates the selected model's live capabilities, reserves the shared busy state, changes subsequent turns only, and never loads/unloads a model. The runtime status includes current effort, and the relay explicitly forwards it through `reasoning.effort`. Conversation IDs, retained native history, unsent drafts, and images remain intact. Unsupported effort choices preserve the previous setting; model selection preserves a supported value or uses the new model's advertised default. Session changes remain temporary.

The user's local model descriptor points to the same Qwen3.8 UD Q4 file as the base entry. A new validated user-config `model_aliases` map groups such verified descriptors under the base name. The existing descriptor-to-base mapping was added to the private WSL config while preserving its other fields. The server's picker inventory now contains one Qwen3.8 Q4 row plus Qwen3.5 Q4. Selecting the grouped Qwen3.8 entry uses its reasoning-capable descriptor behind the scenes; Medium is an effort option rather than another model row. Existing base instances retain their own On/Off capabilities until explicitly replaced. No weights or descriptors were changed, and Q8 remains a frontend-only filter. The mapping is explicit rather than inferred from names, sizes, or parameter counts.

All 67 Python tests passed, including the installed pinned Codex with a fake provider. The native test changed effort from Medium to Off to Extra high in the same conversation and verified the corresponding outbound values with prior text/image context retained. Alias fixtures cover deduplication, preferred descriptor loading, actual selected-member capabilities, separate models with similar names, and invalid mappings. HTTP fixtures cover independent effort updates, unsupported/invalid choices, same-origin validation, and busy conflicts. Browser handler tests cover the separate menus, model-specific choices, draft/image/thread preservation, busy controls, failed updates, Q8 filtering, and supported defaults after model changes. Read-only live inventory confirms the grouped Q4 names and expected capability options. HTTP checks confirmed the serving checkout and exact updated HTML, model script, and CSS; Python/launcher syntax and whitespace checks passed. Visual layout and real GPU reasoning behavior remain manual checks.

### 2026-10-28: local model picker

The composer model label now opens a right-aligned picker with human-readable names, quantization, download size, and Loaded/Downloaded status. Refresh queries the configured LM Studio server. The browser filters the list to Q4 variants at the user's request; there is deliberately no backend Q8 restriction. Selecting a model preserves the conversation, instructions, draft, and attached image. The shared runtime changes the model identifier for subsequent native turns/resumes, retaining Codex history and context management. Selection is application-session-wide and temporary, so a restart restores the saved model identifier. Loading locks competing mutations and defers reload. No tools were enabled.

The provider-specific module uses LM Studio native v1 REST, with bounded responses, local endpoint routing, and no redirects/proxies. It reuses a loaded instance only when its actual context meets the configured window. Otherwise it replaces selected/target instances, refusing to evict unrelated language models or load alongside them. It requests context, Flash Attention, and GPU KV offload; other load preferences remain LM Studio-owned. The separate SDK operator helper retains its exact tested laptop profile. Failed loads keep the prior selected identifier, report that its instance may be gone, and block another load while the result is unverified. Refreshing and selecting the completed original target can recover; an operator-resolved failure may require restarting Qode. Model loading has no Stop operation.

Live inventory verified Qwen3.8 27B UD Q4_K_M, its separate medium-reasoning descriptor, and Q8_0 weights. Qwen3.5 9B Q4_K_M and its vision projector existed in the older WSL model directory. Both files were copied into Windows LM Studio's model directory through explicit import/copy operations, preserving the originals. The active Windows model API now lists Qwen3.5 9B Q4_K_M too. No weights or personal configuration belong in Git. At inventory time, the base Qwen3.8 Q4 instance was loaded with 8,192 context, while the startup alias `qode` was not loaded; the picker will reload the chosen target to cover the configured 32K window when explicitly selected.

All 64 Python tests passed, including installed pinned Codex against a fake provider. Native continuation used the new model identifier, retained the same thread and prior text/image context, and kept action tools disabled. The model fixtures cover load/unload order, compatible reuse, actual context mismatch, failed/late loads, no retries while unverified, and quantization-independent backend selection. HTTP fixtures cover validation, same-origin protection, loading reservations, and competing operations. Browser handler checks cover Q8 filtering, draft/image/instruction/thread preservation, keyboard navigation, busy controls, and failed inventory/loading. Read-only HTTP checks confirmed the live server serves this checkout and the exact updated HTML, model script, and CSS. Python/launcher syntax and whitespace checks passed. Browser visuals and real GPU model-load checks remain manual; read-only inventory checks do not establish a successful model load.

### 2026-10-28: wide action-panel formatting

The user compared the narrow Qode popup with the native composer's wide grouped action panel and requested matching the formatting while allowing different styling. Both the action and slash panels now anchor above the entire composer, sharing its width instead of being positioned above the small left toolbar. The action menu has Add/Controls labels, compact icon/title/description rows, muted shortcuts, rounded hover states, and bounded scrolling. On narrow screens descriptions are hidden, leaving icons, labels, and shortcuts. The permissions submenu uses the same wide panel and inline descriptions on larger screens. Existing actions, IDs, permission decisions, and menu keyboard handling remain unchanged; no unavailable plugin, goal, or browser actions were added.

The empty composer is shorter. Its textarea grows from a compact initial height to a bounded maximum as text changes, is restored from a draft, or becomes visible again after Settings. Long drafts then scroll inside the textarea. This change adds no runtime capabilities.

The shipped browser handler suite passed for all existing menu/slash actions, permission synchronization, draft/image preservation, navigation, export, Stop/resume, and reload. Whitespace checks passed. Read-only HTTP checks confirmed that the live server serves the exact updated HTML, CSS, and composer script. No backend behavior changed, so native/runtime tests were not repeated. The user continues to perform visual checks; browser automation remains unused.

### 2026-10-28: reference-style composer and thread actions

The user supplied a Codex composer screenshot after requesting thread settings move out of the header. The composer now uses a rounded charcoal surface, the Work with Qode placeholder, a plus-only menu trigger, an orange shield/access control, the actual configured model label, and one circular Send/Stop action that follows turn state. The visible Message heading, keyboard-hint row, footer divider, and rectangular green Send/Stop buttons were removed. Slash commands, image attachment, permission synchronization, and busy locks still use their existing handlers. The model label is informational; this change does not implement model switching or voice input.

Thread settings and Export chat now live in the plus menu. A Back to chat button appears while the settings view is open, and settings navigation preserves the selected conversation and unsent draft/image. The former tab-strip semantics and keyboard handlers were replaced with ordinary menu navigation and heading/prompt focus; the internal view-switch helper and control IDs remain compatible. The orange access button opens the same permission submenu directly. Popup keyboard navigation now includes the relocated thread actions, with focus returning to the control that opened the menu.

All 15 targeted Python browser/network tests and the shipped JavaScript handler checks passed. Handler coverage includes settings/back navigation with preserved draft/image/session, direct access selection, actual export JSON construction through both menu and slash paths, and Send/Stop visibility during interruption. Whitespace checks passed. Read-only HTTP checks confirmed the live server serves the exact updated HTML, CSS, and composer script. Backend runtime policy did not change; no native-model test or inference prompt was run. Browser automation remains disabled at the user's request; visual matching is for manual review.

### 2026-10-28: unified composer menu and slash commands

The user requested consolidating access controls and the file chooser into a ChatGPT-style popup and adding `/` functionality. A single plus/access button now opens Add image, Permissions, and Commands. The native image picker is hidden until explicitly opened; permissions reuse the existing authoritative backend and Settings controls. Its submenu retains the execution-tools-disabled note. Menu selection, Escape, outside clicks, and keyboard focus leaving the menu close it; mode selection and Escape return focus to the trigger. Responsive popup widths and scrolling keep actions available on narrow screens.

`ui/composer.js` owns the shared local action registry and slash UI. The six commands are `/attach`, `/permissions`, `/new`, `/settings`, `/export`, and `/help`. Typing a single leading slash word filters actions; arrow keys select, Enter or a pointer activates, and Escape preserves the text. Exact commands also dispatch through Send/Ctrl+Enter. Unknown names report an error and stay in the draft. Normal paths, multiline content, and slashes within prose remain ordinary prompts. Opening permissions does not change access; the user must still choose a preset. Menu actions preserve drafts and images through the existing handlers, with New chat retaining the prior chat's draft. Composition events and busy states cannot execute commands. Model/file content is never interpreted as a slash command. No shell, web, or editing capability was enabled.

Browser handler checks passed for the combined menu, image-picker dispatch, synchronized permissions, all six local slash actions, filtering, keyboard navigation, composition handling, unknown commands, ordinary paths/prose, busy locks, and preserved drafts/images. The DOM fixture now checks IDs and hidden states against the shipped HTML. The Python suite passed 51 tests with four optional native tests skipped; runtime integration did not change. Python compilation and git diff --check passed. Read-only HTTP checks confirmed that the intended checkout serves the exact updated HTML and composer script, with Full access still selected and execution tools disabled. No browser automation or live-model prompt was used; visual checking remains manual.

### 2026-10-28: permission presets and approval controls

The user approved a Codex-style composer dropdown and matching Settings controls for Full access, Default permissions, and Read-only, with Full access as the default. The validated `permission_mode` field supports saved user configuration and an environment override. UI changes are temporary application-session choices, remain authoritative on the server after page refresh, and are blocked during preflight/turn activity. Failed changes preserve the effective selection. Shell, editing, network tools, and MCP remain disabled; the UI explicitly distinguishes the selected permission from available tools.

Native policies reach new/resumed threads and every turn. Known command/file approval requests have opaque single-use browser IDs and must match the active thread/turn. Restricted modes expose safe-text cards with command/path, working directory, reason, requested additional permissions, and Allow once/Deny/Cancel turn actions. Full access answers supported requests without prompting. Stop cancels pending requests and native turn interruption remains available. Stale, duplicate, malformed, oversized, unsupported, and cross-origin requests are rejected. Current workspace selection, native network-only approval UI, and actual tool activation belong to later steps. Full access cannot enforce network isolation by itself; resolve that boundary before enabling shell under Offline.

All 55 Python tests passed with pinned-native checks enabled, including real Codex policy propagation for all three modes and unchanged rejection of injected command/patch calls with no canary mutation. Native generation used a fake local provider, not GPU inference. Browser handler checks passed for selector synchronization, failed changes, busy locks, safe approval rendering, and decisions alongside existing history/draft/Stop/reload checks. Compilation, shell syntax, and whitespace checks passed. A read-only HTTP check confirmed that the live server serves this checkout and the new permission assets, with Full access selected, runtime ready/idle, and tools disabled. No browser automation was used; visual verification remains manual. Native tool execution and real-model tool-call behavior remain untested because tools are still disabled.

### 2026-10-27: conventional server and CLI names

The user approved separating the web server and command-line responsibilities. `server.py` now owns the HTTP handlers and `run_server()` startup/cleanup. `cli.py` owns `main()`, parses the existing `--config`, `--port`, and `--no-reload` options, and delegates to the reload supervisor or supervised worker. The installed `qode` launcher and Windows/WSL shortcut reach `cli.py` through the compatible shell entry point. `flight_chat.py` is an eight-line compatibility wrapper for older direct commands. There is no additional `main.py`; `cli.main()` is the command entry point. Model-management subcommands are still proposed, not implemented by this naming change.

Reload now watches `server.py` and `cli.py`. The supervisor starts workers through `cli.py`; the server requests a restart with return code 75. Invalid command arguments exit before supervision begins. Tests exercise the actual `qode` launcher from a temporary checkout, custom config/port forwarding, backend and CLI reload, syntax-error recovery, and absence of model turn submission during startup. Help was verified from outside the checkout for the installed launcher, direct CLI, shell compatibility entry point, and legacy Python wrapper without requiring a working config or Codex executable.

All 49 Python tests passed with pinned-native checks enabled. Browser handler checks, Python compilation, launcher shell syntax, and diff whitespace checks passed. Read-only health/status requests still identified the intended checkout and a ready, idle runtime. No GPU inference or browser automation was performed. Restart the foreground `qode` launcher once after this change to update any already-running supervisor; the existing server can continue through the compatibility wrapper in the meantime.

### 2026-10-27: settings styling

Settings now use a narrower reading column, a heading with a short description, and separate rounded disclosure cards with consistent spacing, descriptive labels, and right-aligned chevrons. Conversation and network fields sit beside their action buttons on wider screens and stack on phones. Settings use explicit system typography, consistent field heights, inset keyboard focus outlines, and bounded helper-text widths. Existing control IDs, native disclosure behavior, and application handlers remain intact.

The shipped JavaScript browser handler checks and all 14 targeted Python browser/network tests passed; git diff --check passed. An optional local CSS parser was unavailable, so no parser-based CSS validation was performed. No browser automation or live inference was used. The user retains manual visual verification, including expanded cards and narrow-screen layout.

### 2026-10-27: settings icon and separate tab

The header gear icon now opens a separate Settings tab containing the former Chat options sections: screenshots, instructions, resume by ID, and network access. Chat returns to the conversation without replacing its DOM, draft, instructions, or attached image. Opening a conversation, starting a new chat, or successfully attaching a listed screenshot returns to Chat. Tabs expose selection and panel relationships to assistive technology and support arrow keys, Home, and End. Status messages remain visible in both tabs; settings retain the existing busy locks.

The shipped browser handler checks pass for tab selection, keyboard navigation, preserved drafts/images/session IDs, edited instructions on the next turn, busy locks, and return to Chat on conversation selection or New chat, alongside the existing history, cancellation, and reload checks. The Python suite passed 42 tests with four optional pinned-native checks skipped. Python compilation, launcher shell syntax, and git diff --check passed. No model integration changed or inference prompt was submitted.

The live page showed the gear icon after reload. Automated mouse targeting failed, and Settings interactions did not receive live visual verification. The user explicitly requested stopping browser automation and will perform manual checks. Do not resume browser automation for this task. Manual verification remains: open the gear, use its sections, and return to Chat with an unsent draft preserved.

### 2026-10-27: keep the model loaded between prompts

The user requested removal of the one-hour idle unload. The loader now defaults to `--ttl 0`, translated to explicit SDK `ttl=None`, so new loads have no idle expiry. Positive TTLs remain optional. Reuse still preserves the existing instance's policy and never silently unloads or reloads it. The model remains allocated in RAM/VRAM while idle, until explicitly unloaded or the LM Studio backend stops. This is independent of the already removed generation deadlines.

At the change, `lms ps` reported no loaded models. No live model was loaded or reconfigured during this manual walkthrough. The new default applies on the next operator load. Targeted loader tests cover no-expiry default, explicit zero, positive timers, reuse, invalid timer values, and explicit `None` at the SDK boundary. The installed SDK and official LM Studio documentation were checked; no hour-long live idle observation was performed.

### 2026-10-26: conversation sidebar and live reload

The user requested saved chat threads on the left and the active chat on the right, followed by automatic development reload. Browser files now live under `ui/`; `flight_chat.py` serves only explicitly mapped assets. The sidebar uses pinned native `thread/list` and `thread/read`, with 40-chat pagination and a 12 MiB display bound. Reads use the same isolated profile, private workspace, and local provider; they do not start a model turn. Native reads restored the existing arithmetic conversation during implementation. History rendering retains plain text and embedded image data only, without opening saved paths or remote URLs. Chat selection is locked during a turn and drafts are retained per conversation.

`./qode` now launches the foreground supervisor. Asset changes refresh the page; Python changes restart an idle backend and then refresh it. A startup error leaves the supervisor waiting for a corrected Python edit. Browser selection, unsent text, and instructions survive reload in origin-scoped local storage. Unsent images pause automatic refresh. Backend requests and interruption cleanup complete before reload, and failed turns are never resent. `--no-reload` disables watching. Configuration and launcher/supervisor edits still require manual restart.

All 44 Python tests passed with pinned-native checks enabled, including native list/read without inference, display scoping, idle reload reservation, backend restart, and recovery after invalid Python. Browser handler tests passed for saved-message rendering, thread switching, draft preservation, pagination, failed opens, new chats, Stop/continue, text injection handling, and deferred reload. Firefox visual automation was blocked by the computer-use tool's URL-policy enforcement limitation. The user's running page was not refreshed or replaced, so the new layout still requires its first manual restart and visual check. The manual Stop walkthrough remains paused for this UI work.

### 2026-10-26: Qode, native interruption, and response budgets

The user approved Qode naming, native interruption with same-session continuation, 16K output testing, and removal of overall response deadlines. The UI and model instructions now use Qode; the backend alias remains `local-harness-qwen`. The executable `qode` launcher supports an installed symlink and preserves `start-flight.sh`. The user-local command is installed at `~/.local/bin/qode`; a login shell resolved it and ran `qode --help`. No shell startup files were changed.

The obsolete `timeout_seconds` configuration field, 180-second saved deadline, and 600-second built-in deadline were removed. Personal config now has `max_output_tokens: 16384`; its prior contents were preserved in `~/.config/local-llm-harness/config.json.before-qode-20261026-022108`. Other personal settings and state paths were preserved. Remove the obsolete field from other old configs before starting; unknown settings still fail validation.

Stop sends native `turn/interrupt` and waits for `turn/completed: interrupted`, with a five-second force-stop fallback for an unresponsive native process. Application shutdown waits for interruption cleanup. The UI retains the conversation ID and displays received partial text as interrupted. Native tests established that unfinished streamed text is not included in the resumed provider history, although the submitted user message and an interruption marker persist. Do not describe continuation as a generation checkpoint.

The relay uses a bounded initial connection wait and unlimited upstream generation reads. It sends SSE ping events between complete provider events to keep Codex's transport idle guard alive during silent model processing. An experiment with pinned Codex showed that an idle timeout of zero fails immediately, so zero is not used. Initial connection/startup and cancellation cleanup waits remain separate from generation. A stalled provider can wait indefinitely until Stop or a transport failure.

Live usage reporting showed that pinned Codex exposes 31,129 usable tokens for the loaded 32,768-token window (95%). The final compaction threshold is therefore 12,697: usable context minus 16,384 output tokens minus 2,048 extra headroom. The initial 14,336 calculation was corrected before completion. A native fake-provider check supplied usage above 12,697 but below 14,336, observed the actual Codex compaction request, and verified continuation. This is a history threshold, not proof that an arbitrarily large new prompt fits.

All 38 Python tests passed with the pinned-native tests enabled. They cover protocol failures, native interruption, Stop during turn creation, forced termination, shutdown cleanup, same-ID continuation, elapsed time advanced beyond the retired deadlines, output/reserve validation, provider disconnect, delayed headers, silent SSE waits, fragmented events, and native compaction. The JavaScript handler test also passed; it executes the shipped Send/Stop handlers and verifies partial-text rendering, preserved IDs, continuation, and safe text rendering without external browser packages. Python compilation, launcher shell syntax, launcher help, and whitespace checks also passed. Browser automation reported no available browsers, so visual layout/control inspection remains unverified.

The separate live check loaded the configured Q4 profile with RAM monitoring. Loading took 52.32 seconds; the lowest two-second RAM sample was 1,619 MiB, not a guaranteed minimum. Native Stop completed in 0.11 seconds after a 20-second submitted turn. The next turn used the same conversation ID and returned the requested token `QODE-5827` correctly in 51.15 seconds. It used 56 output tokens, including 49 reasoning tokens. The 16,384-token ceiling was accepted; a full 16K generated answer, output-limit saturation, long-context quality, and automatic 64K/128K expansion were not tested. The final reserve calculation received pinned-native fixture verification after the live observation.

Evidence is outside Git in `C:/Users/zheng/Documents/Codex/2026-10-26/qode-runtime/`. Qode was restarted with the final code on port 8765; `/health` matched this checkout and `/status` confirmed ready/idle, 16,384 output, 31,129 effective context, and 12,697 compaction. The model was left loaded with its existing one-hour idle-unload setting. Recheck `/health`, `/status`, and `lms ps` before relying on that running-state observation. The earlier observations below are dated history, not the current model/process state.

### Earlier integration and setup checks

The 2026-10-24 manual-setup documentation separates native Linux and WSL2/Windows installation, startup, and model lifecycle steps. README.md contains the operator commands; AGENTS.md defines platform boundaries and verification requirements. The hardware section records the tested 32 GB RAM / 8 GB VRAM baseline, a 64 GB RAM recommendation for additional headroom, and a 30 GB SSD installation allowance for the approximately 17.4 GB model. These are scoped to the documented Q4 profile, not universal minima. No one-command installer has been implemented.

Read-only preparation for the user's first manual walkthrough confirmed the configured Linux Codex version (0.163.0 with Node 22.20.0), the installed Windows loader SDK (1.5.0), the correct serving checkout through /health, and WSL access to the Windows model endpoint at 172.17.240.1:1234. Windows lms ps returned no loaded models. The browser helper was idle on port 8765. A model listing from /v1/models only confirmed server access and downloaded inventory. No model was loaded/unloaded, no prompt was sent, and no service was restarted during this documentation change; the user requested to perform those steps for practice.

The noninteractive WSL shell inherited Windows npm/Codex PATH entries and lacked Linux node on PATH. The saved absolute Linux Codex path remains valid, and the runtime prepends that launcher's directory before spawning it. The walkthrough explicitly selects the existing Linux Node environment for manual terminal commands. Do not interpret the shell PATH issue as a need to reinstall a working runtime.

For this documentation-only checkpoint, all 12 Bash and six PowerShell examples passed syntax parsing, 14 local documentation file links resolved, and git diff --check passed. Syntax parsing did not execute installation or model commands. Application tests and model inference were not rerun for prose changes.

On 2026-10-24, the human README and configuration reference were added alongside the maintained model-loading helper. Its optional Windows environment was created at `%LOCALAPPDATA%/local-llm-harness/model-loader` with `lmstudio==1.5.0`. The documented PowerShell path loaded the existing Q4 descriptor and verified the alias, 32K context, 0.22 GPU ratio, q8 K/V, flash attention, batch 2048, parallel=1, and both speculative modes disabled. A second run reused the same instance without changing its TTL or creating another copy. The loader never sends inference prompts. Other concurrently operating model clients remain outside its duplicate-prevention guarantee.

The expanded suite passed all 32 tests with native Codex tests enabled, including eight loader tests independent of the SDK/server. The README's PowerShell examples parse, and the actual startup block passed against the already-running Windows daemon/server. A cold machine boot and a fresh model inference turn were not repeated for that documentation/helper change. That check ended with Qwen loaded, subject to its one-hour idle timeout; the later manual-setup inspection above supersedes this loaded-state observation. During the live load, sampled free system RAM briefly reached 0.94 GiB and later recovered to 13.17 GiB; these samples are not a measured minimum or a memory-capacity guarantee.

The real local Qwen service completed three HTTP checks through this application's native Codex runtime: a fresh session returned READY (70.21 seconds), the same session recalled MAPLE-482 after switching from Auto to Offline (76.87 seconds), and a supplied red JPEG was identified as Red (78.04 seconds). Auto returned online afterward. These are functional smoke checks, not comparative performance scores or long-context benchmarks.

The first resumed attempt exposed Qwen's requirement that system/developer messages precede conversation messages. The default `instruction_policy: "leading"` now normalizes only the outbound provider request. Native persisted history, image inputs, other request items, and streamed responses remain intact. `"preserve"` is available for compatible providers. The local relay rejects redirects and browser cross-origin requests; it applies the configured output cap and temperature. The failed attempt remains in the evidence directory alongside the successful retry.

Native Codex tests against a fake provider verified fresh/resumed history, updated instructions, byte-preserved images, cancellation and upstream disconnect, and rejection of injected command/patch calls with no canary mutation. Browser/HTTP fixture tests cover validation and network behavior without a GPU model. Visual browser verification was unavailable through this session's browser automation service. A process-scoped external-network block was not applied to the real model; the Offline smoke check verifies the application setting, not host isolation.

The final combined suite passed all 24 tests with `CODEX_NATIVE_TEST_EXECUTABLE` set to the installed 0.163.0 binary. This includes cancellation during the connectivity probe and the gap before native startup, concurrent-request rejection, and atomic network-mode changes. Python compilation, embedded JavaScript syntax, shell syntax, documentation links, and `git diff --check` passed.

After restarting the owned helper with the final code, a live cancellation check returned HTTP 409 with the conversation ID and cleared busy state in 0.43 seconds. This verifies application/native-turn cancellation; it does not measure LM Studio's internal GPU scheduling. The helper remains available at `http://127.0.0.1:8765`, with Auto mode and the local Qwen alias configured. Verify `/health` and `/status` before relying on this dated running-state observation.

Live evidence is stored outside Git in `C:/Users/zheng/Documents/Codex/2026-10-23/codex-harness-integration/`.

## Retired planning

The `agent-plans/phase-a` packet, old A0 task note, prior planning/runtime-dispatch notes, and A0-F3 custom-harness roadmap have been removed from this checkout. Their history remains in Git. The previously prepared worker worktrees/branches were not reset or deleted; they are inactive historical snapshots and must not be used as current implementation instructions.

## Next work

The next verification checkpoint is the deferred live Qwen3.5 native-preset load/cancel check and manual inspection of the loading controls. Browser-visible restored history is implemented. Subsequent feature work should address controlled read/search tools, actual internet tools under Auto/Offline policy, and measured context expansion. Do not treat 64K/128K workflows, dynamic expansion, native Windows execution, or a general-purpose coding agent as already verified.
