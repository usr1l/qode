# Qode: current handoff

Updated 2026-11-03. Verify Git and live service state before relying on observations.

## BF16 successful four-slot retry, 2026-11-03

The user requested a 2 GiB RAM cancellation threshold. Retained the 384 MiB VRAM
threshold and half-second pauses between probes. Loads at GPU ratios 0.30 and
0.26 hit VRAM limits (89 and 271 MiB free); cancellation/unload were confirmed
in Windows logs and empty snapshots before recovery. At GPU ratio 0.22, BF16
loaded successfully with unified 16K context, four slots, Q8 KV, batch 512/128,
flash attention and no context checkpoints.

All four short SDK retrieval/arithmetic requests passed with four overlapping
decoding streams in 157.84 seconds. Sampled minimum free RAM/VRAM: 2.675/1.022 GiB.
The 212 output tokens followed approximately 2K input per request. No unresolved
inference remains. BF16 is left loaded with the temporary profile; saved defaults
are unchanged. This supersedes the earlier unverified-generation status, but is
not a sustained/full-context workload or a Codex agent test. Evidence, exact launch
command and scripts: ~/outputs/qode-bf16-2gib-2026-11-03/REPORT.md and summary.csv.

## BF16 load trial, November 2-3, 2026

After the user closed applications, free host RAM rose from 17.52 to 20.50 GiB.
Attempted Qwen3.5 9B BF16 with four slots, unified 16K context, GPU ratio 0.3,
Q8 KV cache, batch 512/128 and zero context checkpoints. In response to the prior
Q5 allocation spike, the monitor used an earlier 5 GiB RAM floor, 384 MiB VRAM
floor and half-second pauses between probes. The load was cancelled at 4.426 GiB
free RAM; sampled minimum free VRAM was 2.126 GiB. Cleanup confirmed no loaded
BF16 instance. No inference ran. This is a cancelled trial under stricter limits,
not proof BF16 cannot fit or a result comparable to the previous 3 GiB floor.

Restored and verified the prior Q4 temporary profile through its native preset.
No unresolved inference remains; saved settings unchanged. Private evidence:
~/outputs/qode-bf16-four-2026-11-02/REPORT.md, summary.csv and raw load telemetry.
The trial started before midnight; restoration completed November 3.

## 27B Q4/Q5 four-slot live checks, 2026-11-02

Temporary four-slot profiles used 16K shared context and GPU ratio 0.28; 64K
estimates left insufficient headroom. Q4 used its saved native preset backed by
Qwen3.8-27B-UD-Q4_K_M.gguf. Its first inference batch was cancelled at 2.90 GiB
free RAM before any answers. Reducing eval batch 2048 to 512, physical batch 512
to 128 and context checkpoints 32 to zero yielded four correct short responses
with four overlapping decoding streams in 182.35 seconds. Q8 K/V cache remained
enabled. Sampled free RAM/VRAM minima: 3.88/1.35 GiB.

Q5's load with that lower-memory profile was cancelled; no inference ran. Free
RAM fell from 4.05 GiB to 0.114 GiB (about 117 MiB) between samples, then recovered
after confirmed unload. The 3 GiB cancellation threshold is reactive, not a
reserved memory guarantee. Do not treat Q5 as verified for four slots or retry
with insufficient headroom. No OOM was established.

Q4 is restored and verified with the successful temporary profile; no unresolved
inference remains. Saved defaults are unchanged. Private evidence, scripts and
profile-specific launch command: ~/outputs/qode-27b-four-2026-11-02/REPORT.md and
summary.csv. These are direct SDK short-task checks with settings differing from
the 9B tests, not a controlled speed ranking or a Codex agent test.

## Q8 four-slot live follow-up, 2026-11-02

Qwen3.5 9B Q8_K_XL was tested with unified 64K context and four slots. At GPU
ratio 0.3, loading crossed the 192 MiB free-VRAM monitoring floor (189 MiB) and
was cancelled. The transient unknown cleanup record was reconciled only after
Windows LM Studio logged cancellation/unload and SDK/HTTP inventories were empty.
This was not an observed OOM. Evidence preserves that attempt and recovery.

At temporary GPU ratio 0.22, loading succeeded and all four approximately 2K-input
SDK retrieval/arithmetic requests passed with four overlapping decoding streams.
Batch duration: 44.32 seconds. Sampled minimum free RAM/VRAM: 3.16/0.845 GiB,
close to the 3 GiB RAM monitoring floor. No inference cancellation was required.
This is short-task concurrency, not four full 64K contexts or a Codex agent test.

Q8 remains loaded and verified with no unresolved inference. Saved defaults are
unchanged (Q6 and 0.3 GPU ratio), so use the temporary profile to launch against
this Q8 instance. Evidence, the exact launch command and scripts are retained in
~/outputs/qode-q8-four-2026-11-02/REPORT.md; the successful profile is under gpu-022/.

## Six-slot live follow-up, 2026-11-02

A temporary configuration increased Qwen3.5 9B Q6_K from four to six prediction
slots while retaining GPU ratio 0.3 and unified 64K context. Verified load settings
differed only in slot count. All six approximately 2K-input SDK retrieval/arithmetic
requests passed, with six overlapping decoding streams. Batch duration was 44.77
seconds; sampled free RAM/VRAM minima were 7.88/2.12 GiB. No memory stop triggered.
These are short direct-SDK tasks, not six full 64K conversations, Codex agent tests,
or an absolute concurrency limit. Cache and host conditions differ from prior runs.

Restored and verified the four-slot model afterward. Saved user settings were not
edited, and no unresolved inference remains. Private evidence and scripts are in
~/outputs/qode-six-slots-2026-11-02/REPORT.md with summary.csv and per-request data.

## Live startup and four-slot inference check, 2026-11-02

At checkout f9839c1, unloaded the current Q6_K instance, stopped Windows LM Studio's
server and successfully ran qode server start from WSL with the configured Windows
bind address. Connectivity passed; startup did not load a model. Reloaded Qwen3.5
9B Q6_K at 64K context and GPU ratio 0.3. This reload required accepting the
conservative RAM warning; a monitored 3 GiB free-RAM floor was not reached.

The loaded backend reports four prediction slots and unified 64K KV storage.
All 15 direct SDK retrieval/arithmetic requests across 1/2/4/8-request batches
passed. At most four decoding streams overlapped; the eight-request batch queued.
These were approximately 2K-input short tasks with cache reuse, not full-window
concurrency or a hardware maximum search. SDK 2.0.0 was used. A separate production
Qode Responses relay request streamed the expected text and completed with HTTP
200. No Codex UI/tool turn was run. The model remains loaded; final loaded-setting
verification passed and no unresolved inference records remained.

Private evidence and reproducible scripts: ~/outputs/qode-live-2026-11-02/REPORT.md,
summary.csv, per-request JSON, lifecycle logs and sampled host telemetry. No saved
settings changed. This supersedes the untested stopped-server note in the original
implementation checkpoint below; native Linux startup/GPU behavior remains untested.

## Explicit server binding

`qode server start` now passes the configured endpoint IP and port to the
inference host's LM Studio CLI. Localhost maps to 127.0.0.1. Optional
`lms_server_bind` and a temporary `--bind ADDRESS` override specify a different
host interface without changing the client endpoint. Setup displays the bind.
Startup and downloads share CLI host selection checks, including Windows lms.exe
under WSL. Wildcard/multicast binds are rejected. HTTP startup is supported;
HTTPS/proxy startup remains host-managed. Endpoint verification follows a
successful CLI exit; no automatic retry, stop/restart, or model load is added.

The installed Windows CLI advertises --bind. Read-only construction using the
saved configuration selects Windows lms.exe, port 1234 and bind 172.17.240.1.
No live server start/restart, model operation, or personal settings write was
performed for this change. A stopped-server startup remains a manual live check.
Verification: 205 Python tests discovered, 193 passed and 12 optional native
Codex tests skipped. Six focused server checks, browser/model-service JavaScript,
Python compilation, Bash syntax, CLI help and whitespace checks passed.

## Codex-only cleanup

Codex is the sole supported terminal harness. `qode`, `chat`, and `resume`
route to Codex even when legacy settings name another harness. Setup configures
Codex; `harness configure/verify` accept only Codex. Core model commands remain
independent of the Codex executable. The browser retains its separate tool policy.

Removed dormant built-in SDK chat, SQLite store code, Claude/custom launchers,
and their feature-only tests. Shared HTTP transport coverage lives in a test-only
coordinated relay fixture, including Responses, Chat Completions, Messages, and
model-listing transport cases. Production Codex uses the Responses adapter.
Legacy profile validation remains for schema-2 compatibility; old settings and
histories are not deleted. Normal explicit settings saves retain atomic backups.
SDK 2.0.0 and YAML dependencies remain required by model services/preset setup.

Historical Codex branding patches and build tooling remain available for future
adaptation. They are not reactivated. Installed runtimes, caches, user state,
model files, and uncertain inference reservations were not changed.

The first cleanup pass ran 213 deterministic Python tests: 200 passed, 12 optional
native tests skipped, and one existing model-recovery timing error. That test
observes a terminal operation phase before its worker exits, then recovery reports
BusyError. Model operation code is unchanged. Focused setup, Codex, transport,
and verification checks passed, as did browser/model-service JavaScript checks.
No live LM Studio generation or model mutation was performed.

## Second cleanup pass and final verification

Removed the separate Python model loader and its dependency manifest/tests,
`flight_chat.py`, `start-flight.sh`, and the machine-specific Windows shortcut.
Use `qode load` and `qode web`. The current browser reload supervisor remains;
its workers invoke `web` explicitly. The former environment-only redirect from
bare `qode` to the browser is removed. Unused native-load field construction is
removed; active native-preset validation and the preset setup utility remain.
Historical Codex build/branding tooling and its tests are retained.

Final verification: 201 Python tests discovered, 189 passed and 12 optional native
checks skipped. All 12 native checks then passed with upstream Codex 0.166.0
against controlled local providers (10 lifecycle/terminal plus two browser-policy
checks). The final 13 CLI checks, both browser/model-service JavaScript suites,
Python compilation, Bash syntax and whitespace checks passed. Native checks
covered tool execution, browser action refusals, image forwarding, cancellation,
resume, context behavior and shared history. They used temporary state, not user
conversations. The earlier recovery timing failure did not recur in the final
suite; recovery code remains unchanged. No live LM Studio or native Linux GPU
verification occurred. No remote operations were performed.

## Current architecture

Setup verifies the configured inference endpoint and distinguishes native Linux
from WSL with Windows inference. Downloads, server startup, model loading, and
interface startup remain explicit operations. PATH changes require a displayed
change and an explicit choice. Defaults are 32K context and 4K output where supported.
Settings, loaded instance pointers, and running client selections stay distinct.

Shared model operations refresh journals under locks, preserve owner-scoped
cancellation, and require exclusive access. Requests hold shared access through
cleanup; idle terminals hold none. Uncertain provider outcomes retain durable
reservations for explicit recovery. CLI commands do not take the browser lease.

Setup uses neutral headings, default-foreground instructions, and one selection
accent, with plain/NO_COLOR fallback. Menus preserve literal paths and reject
hidden selections in undersized terminals. Native terminal settings and histories
stay separate from browser restrictions and retired built-in conversations.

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

## Remaining verification

Repeat live LM Studio generation, interruption, resumed recall, explicit model
switching and recovery separately from controlled-provider tests. Clean native
Linux and WSL installation checks and native Linux GPU inference remain unverified
by this cleanup. No dynamic context expansion is implemented. See
[CONFIGURATION.md](CONFIGURATION.md), [TERMINAL.md](TERMINAL.md), and
[CODEX_RUNTIME.md](CODEX_RUNTIME.md). Superseded implementation checkpoints remain
in Git history; benchmark evidence remains below and in [MODEL_TESTS.md](MODEL_TESTS.md).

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
