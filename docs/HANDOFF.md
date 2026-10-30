# Qode: current handoff

Updated 2026-10-30, user-local date. Verify source and Git state before relying on recorded observations.

## Current direction

The user retired the three-agent implementation plan and requested immediate integration of the existing Codex runtime. This application now uses pinned Codex CLI 0.163.0 through local stdio app-server. Keep application configuration, browser presentation, explicit controls, and provider compatibility here; reuse native turns, context, and session persistence. Do not build another agent loop.

Linux is the application target; WSL2 with Windows-hosted inference is a deployment option. The verified laptop checkout remains in Ubuntu WSL at `/home/tkny/projects/local-llm-harness`; native Windows LM Studio owns its local model inference. Native Linux inference has not received an end-to-end integration check. The integration work originated on `feat/agent-roadmap`; the baseline before this integration was `3ea50e8`. The user authorized promoting the audited feature work to local `dev`; no push is part of this task.

Pi remains the alternative described in [HARNESS_COMPARISON.md](HARNESS_COMPARISON.md). Codex's selection does not change the saved finding that Pi completed more of the shortened benchmark workflow.

## Implemented boundaries

- `cli.py`: `qode` argument parsing, startup dispatch, and the `main()` command entry point.
- `server.py`: loopback browser/HTTP interface, validated prompt/image input, native conversation IDs, Stop, resume, export, and network-mode controls. `flight_chat.py` remains a compatibility wrapper for older commands.
- `local_harness/config.py`: strict application JSON settings and environment overrides, isolated runtime state, and pinned executable selection.
- `local_harness/permissions.py`: native permission presets, scoped approval requests, and single-use user decisions. Full access is the user-selected default; tool activation remains separate.
- `local_harness/runtime.py`: owned stdio app-server processes, native thread continuation and interruption, output-aware compaction, and action-tool restrictions. Model turns have no total response deadline.
- `local_harness/workspaces.py`, `file_tools.py`, `file_workers.py`, `file_parser.py`, `file_mcp.py` and `inference.py`: separate task-folder bindings, read-only MCP jobs, bounded document extraction, private OCR retention and serialized chat/OCR inference. `ui/files.js` owns the picker, source previews and activity.
- `local_harness/native_edits.py`, `edit_policy.py` and `patch_protocol.py`: native Codex patch capabilities/environments, validation before file effects, complete diff display and local-provider function compatibility.
- `local_harness/relay.py`: loopback Responses relay, explicit instruction normalization, output/temperature settings, generation without read deadlines, transport keepalives, and no provider redirects.
- `local_harness/network.py`: Auto/Offline policy with a bounded connectivity probe; loss of internet availability does not disable the local model connection.
- `local_harness/models.py`: native LM Studio inventory, canonical model grouping, reasoning capabilities, and loaded-settings verification. The browser picker shows Q4 variants only; the backend accepts other downloaded language-model quantizations.
- `local_harness/model_operations.py`: durable model load/unload, advisory memory preflight, scoped cancellation, and explicit recovery.
- `local_harness/model_transport.py` and `scripts/model_service/`: pinned Node SDK transport, fixed inference-host probe, and explicit native preset setup.
- `qode` and compatible `start-flight.sh`: start this checkout only. They do not start LM Studio or load models. The Windows shortcut still invokes the WSL launcher.
- `scripts/load_model.py`: separate operator command to load the configured local alias using the tested laptop profile. It requires an explicit model key and an optional pinned SDK; application startup remains separate.
- `tests/`: fixture-based HTTP, networking, protocol, and permission-boundary checks. Native-runtime tests use a fake local Responses provider rather than GPU inference.

The surface supports text, explicitly supplied images, one application-owned read-only file MCP server and native text/code patches. Command execution, arbitrary MCP servers, browser automation, subagent delegation, and model web/network tools remain disabled. Native `request_user_input` may be advertised but remains unsupported. File approval callbacks require complete native diffs and scoped user decisions; command approvals and unknown host actions remain rejected. The access policy is [FILE_ACCESS_PLAN.md](FILE_ACCESS_PLAN.md); the workspace/extraction/editing contract is [WORKSPACE_FILES.md](WORKSPACE_FILES.md).

Native read-only mode alone does not prohibit commands. The pinned integration disables execution/extension features independently. Bound conversations use an explicit local environment with private cwd and task workspace roots; unbound conversations use empty environments. Those fields and the native model catalog are pin-specific, so actual native-protocol checks are part of the integration contract. Do not upgrade without repeating those checks.

## Network and privacy

Auto is the user-selected default. It checks TCP reachability to `1.1.1.1:443` without prompts/application data and falls back to offline operation if unavailable. Offline performs no internet probes. The browser switch changes the current application session; the configuration file sets the saved default.

The model endpoint remains local in both modes. There is no hosted-model fallback. Telemetry, analytics, feedback, remote plugins, and web search remain disabled independently of internet availability. No model network tools are exposed yet. The setting controls supported application features; it is not a host-wide firewall or a complete audit of LM Studio's outbound traffic.

## Local setup and state

The human startup/reload/recovery procedure is now [README.md](../README.md). Advanced settings and compatibility details are in [CONFIGURATION.md](CONFIGURATION.md). Keep the user guide current as behavior changes; do not send users to dated benchmark scripts for routine startup.

Application settings: `~/.config/local-llm-harness/config.json`. Runtime state: `~/.local/state/local-llm-harness/runtime`, separate from the user's normal Codex profile. These paths are outside Git. Native sessions may contain private prompts, replies, and images. The sidebar now restores saved messages through native history reads. Browser local storage retains selection and unsent text drafts. Preserve unsent images and export interrupted partial text before a manual refresh.

The user manually changed the saved `model` identifier to `qode`, unloaded the old instance, and loaded the same Q4 descriptor under `qode` with 32,768 context and GPU ratio 0.22. The user restarted the application, obtained `42` for `17 + 25`, and confirmed same-chat recall of `17 and 25`. The model had unloaded during the walkthrough and was explicitly reloaded. The loader still applies a one-hour idle TTL. These manual observations establish prompt/recall behavior, not a completed manual Stop test.

The integration check explicitly loaded alias `local-harness-qwen` from the existing medium-reasoning Qwen3.8-27B UD-Q4_K_M descriptor, with 32,768 context, GPU offload ratio 0.22, q8 K/V cache, flash attention, and one parallel session. It uses the dated WSL NAT host endpoint `http://172.17.240.1:1234/v1`. Recheck the route and server before reuse. Application startup never loads this alias automatically.

## Verification

### 2026-10-30: README catch-up and setup review

The user authorized the previously deferred README revision. Before this
documentation change, README.md was unchanged since `852a135` (2026-10-29,
01:00:31 ET). The feature range `852a135..a85dad8` contains eight commits: five
implementation/fix commits and three handoff-only benchmark records. Its net
diff touches 60 paths, adding 7,041 lines and removing 334. The major changes
are native-preset asynchronous model operations, workspace/document search/OCR,
their audit fixes, and native text/code editing.

README now describes required Linux Python/Node dependencies, the browser model
loading/recovery path, actual feature-worktree startup, workspace selection,
source previews, OCR, editing presets/diffs, cancellation, retention and manual
checks. CONFIGURATION adds an explicit first-time native preset example and
Windows-host probe fields. The guide distinguishes context verification for
ordinary models from full profile verification for preferred descriptors, and
browser TTL inheritance from the optional Python helper's policy. A different
browser port does not isolate shared runtime state or inference; use one active
Qode instance for a given state directory and selected model.

Read-only review reproduced an existing Windows legacy-loader regression:
`python -B .../scripts/load_model.py --help` fails before argument parsing with
`ModuleNotFoundError: resource`, reached through package/runtime/file-parser
imports. The Windows loader procedure is marked unavailable; the normal
Linux/WSL Node/browser path remains documented for Windows inference. No runtime
code was changed to address that separate defect.

Validation: 17 Bash blocks, four PowerShell blocks, two JSON examples and the
embedded Python example passed syntax parsing. Nineteen local documentation
links/anchors resolved, and whitespace checks passed. Setup examples were not
executed; no packages were installed, models loaded, services restarted or
personal configuration changed. The application suites were not rerun for this
documentation-only change; the prior 148-test implementation checkpoint remains
the latest behavior verification. Visual and live model checks remain pending.

At comparison time, local dev remains `dcf7d85`. The feature branch has three
implementation commits beyond that base; benchmark `f95dbb7` has four different
commits, including the 256K configuration ceiling and benchmark records. Those
benchmark changes are not in this feature checkout and are not claimed here.
Neither branch was merged or pushed.

### 2026-10-30: native text/code editing

The user expanded file access to text/code editing. Bound conversations now use
Codex's native apply_patch for UTF-8 creation, updates, moves and deletion under
the existing Full access, Default and Read-only presets. Native session IDs,
private cwd and history are preserved. The application-owned catalog enables the
pinned native tool for the actual local alias; a narrow relay mapping converts
its freeform input to a JSON function for the provider. Streaming arguments are
validated before native execution, with keepalives and interruption retained.

Patch checks resolve task/Windows paths, reject non-text or oversized changes,
and protect private runtime state and the serving application directory.
Complete native diffs appear in live activity, approval cards and saved history.
Pending approvals recheck source identity/content and absent destinations; stale
proposals are declined. Completed edits release private review baselines while
unresolved approvals retain theirs. Stop does not roll back completed patches;
native multi-file edits are not transactional, and files can still change after
approval revalidation. Command execution and arbitrary MCP remain disabled.

Controlled pinned-runtime fixtures verify create/update/move/delete, preset
boundaries, symlink targets, stale create/delete/move approvals, Stop during
revalidation, model-alias changes and resumed history. Task AGENTS.md and
.codex/config.toml fixtures cannot enable commands or additional MCP servers.
Guard fixtures cover mounted Windows paths, unavailable drives, Unicode,
hard links, malformed patch headers, bounds and protected application paths.

Validation: all 148 Python tests passed with the pinned Codex 0.163.0 executable
and fake providers, with no skipped tests. Browser-handler, model-service and OCR
JavaScript suites passed. Python compilation, JavaScript and launcher syntax,
and whitespace checks passed.

Live Qwen editing/OCR behavior, LM Studio compatibility and server-side
cancellation remain unverified. Visual checks remain with the user. No shared
model operations or service restarts were performed. The benchmark worktree was
preserved; nothing was pushed or merged and the README revision remains deferred.

### 2026-10-30: workspace and model-operation audit fixes

All eight reproduced audit findings are fixed. Model reconciliation reserves its
original operation through provider checks and cleanup while status and Cancel
remain responsive. OCR transport failures retain partial text and quarantine
later inference even when Stop was not requested. Namespace fallback checks
cancellation before reconnecting and before submitting another prediction.

Empty text records and spreadsheet cells obey extraction bounds with advancing
continuations. Literal search retains matching state across extraction batches,
casefold expansions and cached OCR without duplicating earlier page results.
Complete search envelopes include continuation metadata in their output budget,
including long mounted paths. Word content controls retain paragraph/table text.
Office previews open the exact paragraph, table cell or spreadsheet cell and
report missing locations. Malformed OCR session IDs and worker-start failures
leave the server reservation available.

Validation: all 120 Python tests passed with pinned Codex 0.163.0 native fixtures,
plus browser-handler, model-service and OCR JavaScript suites. Python compilation,
JavaScript and launcher syntax, and whitespace checks passed. Tests used owned
temporary files and fake providers. No live model work, service restart, merge or
push occurred. Visual checks, live OCR accuracy, LM Studio namespace acceptance
and server-side cancellation remain unverified; the README revision stays deferred.

### 2026-10-29: workspace, file search and selected-model OCR

Implemented on `feat/workspace-file-search` in the separate
`/home/tkny/projects/local-llm-harness-worktrees/workspace-file-search` worktree,
whose initial clean HEAD matched local `dev` at `dcf7d85`. The existing benchmark
checkout and its uncommitted `docs/MODEL_TESTS.md` edit were preserved.

Codex remains the native agent harness and conversation store. Each turn adds
only the owned `qode_files` MCP server; existing conversations receive it on
resume. The private native cwd remains unchanged. Separate atomic folder
bindings support inheritance and the picker, composer command/chip and Thread
settings. Reads, searches, previews and OCR preserve the approved broad mounted
read scope; the workspace supplies relative paths.

Owned workers extract text/code, PDF, DOCX and XLSX with native source locators.
Image-only PDF pages and PNG/JPEG/WebP use the selected loaded SDK instance for
bounded OCR. Mixed pages retain native text and expose a direct asynchronous
OCR action. Recursive search uses native text and valid cached OCR only.
Activity and explicit source previews report coverage, continuations and
failures. OCR cache writes are private, fingerprinted, expiring and size-bounded.
Generation has no total deadline; pending handles keep MCP calls short.
Inference is serialized, Stop cancels owned work, and uncertain OCR cleanup
blocks later inference. No feature action loads/unloads a model or stops LM Studio.

Native namespace advertisement and calls were verified with the actual pinned
Codex binary against fixture providers. An explicit namespace rejection activates
only the four-function relay mapping, including history and streamed results.
Fixture tests verify existing native history, real pending-result collection,
mounted Windows reads, outside-folder access, Unicode, symlink cycles, worker
termination, document failures, Office locators, mixed/scanned PDFs, cache/model
replacement, OCR budgets, save failures, stale UI results and inference exclusion.

Validation: the combined 103-test Python suite passed with CODEX_NATIVE_TEST_EXECUTABLE set to the pinned Linux Codex 0.163.0 binary, using controlled fixtures and fake providers. Browser handler, model-service and OCR SDK JavaScript suites passed. Python compilation, JavaScript syntax, launcher syntax and git diff --check passed. The final SDK review corrected normal-fragment handling to use reasoningType=none; interrupted non-reasoning text is retained and covered by the SDK fixture suite. Final focused reruns passed all 17 file tests and three workspace HTTP tests, including long-line excerpts, unknown-transport inference quarantine, and returning completed partial file activity after Stop.

Visual checks remain with the user. Live Qwen OCR accuracy, LM Studio namespace
acceptance, end-to-end OCR and server-side prediction cancellation remain
unverified. Shared live inference and the serving benchmark checkout were not
changed. The broader README revision remains deferred. Nothing was pushed or
merged into `dev`.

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

The next verification checkpoints are the deferred live Qwen3.5 native-preset load/cancel check, Qwen OCR and native text-editing smoke checks, and manual inspection of the loading, workspace and file-change controls. Run live checks only when they will not disrupt other model work. Restore the optional Windows Python loader's platform-safe import path before advertising it as runnable again. Read/search, native history restoration and bounded text/code editing are implemented, and README now covers them. Internet tools and measured context expansion remain separate future work. Do not treat 64K/128K workflows, dynamic expansion, native Windows execution, command execution, or general-purpose coding workflows as already verified.
