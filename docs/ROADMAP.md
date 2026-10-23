# Harness development roadmap

Updated: 2026-10-23. This is a delivery plan, not a claim that the features exist.

Read [HANDOFF.md](HANDOFF.md) for current status and assignments, [FILE_ACCESS_PLAN.md](FILE_ACCESS_PLAN.md) for detailed file-access behavior, and [../AGENTS.md](../AGENTS.md) for development rules. This document owns task boundaries, dependencies, and acceptance gates. The handoff owns progress. Keep each fact in its authoritative document.

## Outcomes and retained decisions

The first milestone is a usable terminal control surface without model calls or file operations. The next is an offline-capable, read-only terminal assistant that can find evidence, cite it, show its work, and stop when interrupted. Durable sessions, measured reliability improvements, model switching, and browser reuse follow. Editing and command execution remain later capability decisions.

Selected deployment: the repository, harness, tools, and browser helper stay in Ubuntu WSL; native Windows LM Studio owns model loading and GPU inference. The current Linux CPU launcher is legacy behavior awaiting B1 correction. This planning revision does not change it. Read [the runtime boundary](FILE_ACCESS_PLAN.md#selected-runtime-boundary) before configuring the connection. Native Windows execution of the harness is a later portability task, not a prerequisite.

Preserve broad read access to mounted files that the OS account can read. `/folders` selects the working location and search scope; it must not silently create a project-only permission boundary. Runtime permissions separately govern operations. Keep permission changes and remote-transmission authority under explicit user controls. Keep existing browser behavior while building the terminal core.

Development agents may work concurrently. The initial harness still executes model-requested tools sequentially. These are separate decisions.

## Sequence and parallel work

```text
A0 shared contracts ---------------------+
                                         +--> A1 configuration --+
                                         +--> A2 permissions -----+--> A4 controls gate
                                         +--> A3 terminal UI -----+
E0 evaluation cases and graders ----------------------------------------------+
                                                                              |
A4 --> B1 Windows runtime, startup, adapter, compatibility -------+             |
A4 --> B2 paths, reader, cancellable worker --> B3 search --> B4 --+--> C1 loop  |
                                                            B4 ----> C2 UI   |
                                                                     |       |
                                C1 + C2 + E0 ------------------------+--> C3 read-only gate

C3 pass --> D1 durable sessions --> D3 model profiles and switching
                        +----> D4 browser integration
C3 first evaluation --> D2 reliability experiments --> retest C3 if needed

Later: F1 editing, F2 command execution, F3 richer inputs and connections
```

A0 and E0 can be assigned first. A1, A2, and A3 can run together after A0. A4 integrates them before any model/file integration begins. B1 can run beside B2, then B3 and B4. B1 compatibility failures block conversational integration, not independent file work. C2 can develop against the agreed event contract alongside C1; C3 waits for both implementations. D3 and D4 can run together after D1 stabilizes the session contract. D2 may investigate a failed C3 model evaluation once deterministic core checks pass; it can also run beside D1 after C3 passes. Coordinate any shared-interface change.

Integration gates are chronological. A worker passing its own checks is review-ready; a coordinator marks a gate integrated only after checking the combined revision. There is no promise that all packages have equal duration. Split a package further only when its inputs, output, and ownership can be stated clearly.

## Assignment and coordination

Assign one coordinator to the shared contracts, aggregate handoff, roadmap, README, AGENTS.md, and integration decisions. For each worker, record its task ID, named owner, worktree, branch, exact starting revision, owned files, prerequisites, required checks, and stopping condition in `docs/tasks/<ID>.md`. Create a task note when assigning the task; do not create placeholder notes for every future task.

Use a distinct worktree and branch for each concurrent implementation worker. Start from verified `dev` by default. A coordinated dispatch may instead name a verified shared prerequisite revision containing the required contracts and accepted dependencies; record that base explicitly rather than merging or moving `dev` to satisfy a default. The Phase A dispatch uses this exception for its shared planning commit. Planning and fixture design can proceed independently. Local checkpoint permission does not grant a new merge or push permission.

Workers own their implementation and its focused tests. One owner controls shared fixtures, shared interfaces, package entry points, and common test configuration at a time. Proposed paths below are ownership boundaries, not an instruction to create empty modules. A0 must settle exact paths before implementation. Coordinate an interface change before dependent workers code against it; record who needs to update and which revision they should use.

The coordinator assembles review-ready commits in a separate integration branch/worktree under the applicable authorization. Run the combined checks there before promoting the tested result to `dev`. Do not use `dev` to discover whether an unverified combination works. Distinguish assembled/tested work from promotion to `dev`; dependent workers use either the promoted base or an accepted prerequisite revision explicitly named by the coordinator. Neither route waives an implementation acceptance gate.

Worktrees share the laptop, LM Studio, ports, GPU/RAM, and personal settings. Reserve live model tests, browser replacement, and offline-network verification to one named owner at a time. Other agents use fake responses, temporary directories, and isolated test settings. Never unload another worker's model or terminate an unrelated helper as cleanup.

Keep the proposed staffing at one coordinator plus three workers. Read-only runtime inventory can inform A0 without starting services. B1's runtime/launcher work uses an existing worker slot after A4; it does not add another concurrent operator or block A1/A2/A3 on a running Windows model.

Each worker stops after its scoped deliverable, checks, task-note update, and local checkpoint. The coordinator reviews the actual changes, tests the assembled result in the integration worktree, promotes it only with applicable authorization, and updates aggregate status. Resolve overlaps deliberately; do not let the last writer decide shared behavior.

## Wave A: controls before capabilities

### A0: Agree the small shared contracts

- Starts after: the planning checkpoint is available to the coordinator. Can run beside E0.
- Owner: coordinator; `agent-plans/phase-a/INTERFACES.md` and ownership assignments in [the Phase A packet](../agent-plans/phase-a/PLAN.md).
- Deliverable: concrete examples for validated settings, permission decisions, command inputs, tool results/errors, conversation/tool-call IDs, terminal events, and cancellation ownership. Specify how explicit user controls differ from task/model content. Define `/folders`, temporary changes, and explicit saving.
- Include the WSL harness/Windows runtime boundary, endpoint-selection semantics, model identifier, credential reference if needed, and externally managed runtime lifecycle. Assign B1 ownership of connection verification and launcher migration. Define configured versus verified connection status without performing a network probe or model load during controls work.
- Keep the first contract small. Specify only the fields needed by the next packages; revise later through the same owner. Do not build a framework or unused abstract classes.
- Contract A0-1 freezes controls/configuration/policy interfaces for the three-worker dispatch. Later model, tool-result, conversation/event, and cancellation interfaces must be extended and frozen before their own dependent tasks start. A0-1 does not claim those future contracts exist.
- Acceptance: A1/A2/A3 can each implement from the examples without guessing the other's behavior. Name the test command, package-entry owner, shared-fixture owner, and first integration owner. Document unresolved product choices before they block implementation.

### A1: Configuration loading, validation, and saving

- Starts after: A0. Parallel with A2 and A3.
- Owns: proposed `local_harness/config.py` and matching configuration tests. A3 owns the package initializer for this dispatch.
- Deliverable: defaults, saved user settings, session overrides, explicit save, documented storage location, and validated settings passed to consumers. Preserve previous valid data on failed saves. Keep security-field authority separate from ordinary precedence.
- Represent the selected Windows-host backend, API base address/port, model identifier, request budget/timeout, and optional authentication reference. Do not assume WSL loopback reaches Windows, commit a discovered address/token as a default, or start a runtime while loading settings. Validate configuration offline; B1 validates the live connection.
- Acceptance: temporary-directory tests cover missing and damaged files, invalid fields/types, precedence, unsaved session changes, interrupted/failed saves, and rejection of unauthorized permission increases. No real user configuration or model service is needed.

### A2: Permission state and operation decisions

- Starts after: A0. Parallel with A1 and A3.
- Owns: proposed `local_harness/permissions.py` and matching policy tests.
- Deliverable: one policy implementation for operation checks, plan-mode restrictions, explicit-user changes, and reporting supported capabilities. Represent unavailable tools accurately; granting an operation does not implement it.
- Acceptance: tests distinguish search scope from permission, preserve broad read policy, reject model/content-driven authority changes, and deny writes/deletes/commands not implemented in the first slice. Consumers receive explicit allow/deny decisions with reasons.

### A3: Terminal controls using the agreed interfaces

- Starts after: A0. Parallel with A1 and A2 using fakes.
- Owns: proposed `local_harness/cli.py`, `__main__.py`, `__init__.py`, and terminal-control tests. Keep the initializer free of eager imports so A1/A2 remain independent.
- Deliverable: `/plan`, `/permissions`, `/folders`, `/status`, `/help`, `/exit`, plus `/config show|set|save` as specified in A0-1; clear invalid-command handling and visible temporary versus saved settings. Use the configured services rather than embedding policy in command handlers.
- `/status` shows the configured backend and model with an explicit unverified state until a later connection check succeeds. Viewing status must not start Linux or Windows LM Studio, load a model, or turn a saved endpoint into proof of connectivity.
- Acceptance: scripted terminal tests exercise each command, malformed input, exit/interruption, and state display. Starting the menu neither loads a model nor reads task files. Fake-backed UI tests are explicitly incomplete until A4.

### A4: Integrate and accept the controls milestone

- Starts after: A1, A2, A3 are review-ready. Single integration owner.
- Owns: wiring, integration tests, user-facing instructions, handoff status.
- Deliverable: runnable terminal controls backed by real configuration and policy implementations.
- Acceptance: start from empty temporary settings, change settings, save explicitly, restart, verify persistence, simulate a failed save, and verify permissions did not increase. Exercise actual terminal behavior and confirm the existing browser code/launch path has not changed. Record commands and results.
- Gate: B1 and B2 may start implementation only after this combined milestone passes.

## Evaluation work that can start independently

### E0: Reproducible fixtures and grading

- Starts after: planning is available. Can run beside A0 and the controls wave; no live model required.
- Owns: a small evaluation specification, synthetic fixtures/generators and graders under proposed `evals/`, plus grader tests. Coordinate shared application-test fixtures through A0.
- Deliverable: exact record lookup, missing records, similarly named files, arithmetic, token filtering, output-shape cases, malformed tool requests, and malicious text in a fixture. Freeze expected answers before testing models. Use varied synthetic cases so improvements cannot depend on memorized benchmark answers.
- Acceptance: graders distinguish wrong facts, wrong format, budget exhaustion/no final answer, tool/runtime failures, and unsupported capabilities. Deliberately wrong examples fail for the expected reason. Keep raw model output separate from any normalized parsing used for diagnosis.
- Freeze the named C3 acceptance subset, repetition count, and pass rules before live runs. It covers the file-tool, citation, control, and failure behavior C3 promises. Arithmetic and other model-quality diagnostics do not block that milestone unless the capability is explicitly part of its scope. Retain all attempts; do not select passing cases after seeing results. Deterministic permission and denied-side-effect checks must all pass.
- Record model artifact/quantization, runtime version, settings, context, input/output/reasoning budgets, seed where supported, repetitions, timing, and resource observations. Keep private transcripts and bulk generated runs outside Git. This is evaluation infrastructure, not a new runtime tool or an instruction to start GPU tests now.

## Wave B: independent model and file capabilities

### B1: Windows runtime connection, startup, and model adapter

- Starts after: A4. Runs alongside B2/B3/B4.
- Owns: proposed `local_harness/model.py`, connection/startup tests, `start-flight.sh`, `Start Local Harness.cmd`, and only the browser configuration/labels/error messages needed to use the selected backend. Full browser/shared-core integration remains D4.
- Deliverable: the WSL harness connects to native Windows LM Studio using A1 settings. Retain native message roles, tool-call IDs/results, model-specific options, bounded timeouts/output, and explicit unsupported-capability errors. The terminal adapter targets `/v1/chat/completions`; the existing browser can retain its `/api/v1/chat` protocol while using the same authoritative connection settings.
- First implement and test against a fake server. Then the reserved owner verifies the Windows executable/runtime versions, selected model artifact/identifier, host route, listener, and scoped access configuration. Runtime setup and model loading are explicit Windows-side operations, separate from launching the harness. Use the benchmark's recorded settings as evidence to select a profile, not an assertion that a benchmark alias remains loaded.
- Migrate launchers to start the harness only. Remove automatic Linux daemon/server startup and Qwen3.5 CPU loading from that path. An unavailable Windows endpoint must produce an actionable error, with no Linux or other-model fallback. Preserve startup entry points and browser routes; make model labels and connection errors reflect the selected backend rather than the legacy CPU assumption.
- Acceptance: fake tests cover missing/invalid endpoint settings, auth failures, unavailable service, malformed responses, timeout, output-budget exhaustion, and no invocation of Linux `lms` or model loading during normal startup. Reuse the configuration loader rather than adding separate browser/launcher configuration sources.
- The reserved live-test owner then verifies WSL-to-Windows API reachability, a small text request, and a harmless tool request/result round trip. Record the runtime/model, generation and load settings, effective endpoint, and any GPU-use evidence. TCP success or a model listing does not prove inference, GPU use, or tool compatibility. Test browser text and attached-image behavior before claiming that path works with the selected model; report unsupported images without silently loading another model.
- Closing a client connection must not be reported as verified server-side cancellation without evidence. Keep listener/firewall/authentication changes explicit and scoped to the selected connection; no blanket firewall disable, automatic mirrored-network migration, or unrelated service restart.
- Gates: record terminal connection/tool compatibility and browser/shortcut migration separately. The verified terminal adapter can be integrated and unblock C1 while browser migration remains incomplete. Browser migration requires the existing text/image behavior to pass with a compatible Windows model/path, or an explicitly scoped feature change; merely reporting unsupported images is not preservation. Do not mark all of B1 complete until both outcomes are resolved. A model that fails tool compatibility does not unblock C1; independent file-tool work may continue.

### B2: Paths, bounded reading, and cancellable work

- Starts after: A4. Parallel with B1.
- Owns: proposed `local_harness/paths.py`, `tools/read.py`, bounded worker support, and focused tests.
- Deliverable: regular-text-file reading with line ranges, encoding, identity metadata, explicit truncation/errors, and Windows/WSL-aware paths. Provide the shared deadline/cancellation mechanism needed by later scans.
- Acceptance: controlled fixtures cover spaces, Unicode, CRLF/BOM, large lines, binary input, missing/denied files, symlinks outside the project, cycles, and unavailable paths. Prove that interruption can stop a blocked worker, not just set a flag. Use temporary fixtures in Ubuntu and a mounted Windows folder for the platform check.

### B3: Listing, finding, and literal search

- Starts after: B2 is integrated. Can continue while B1 compatibility is being resolved.
- Owns: proposed `tools/listing.py`, `tools/search.py`, and matching tests.
- Deliverable: `list_directory`, `find_files`, and `search_text` using the shared path/worker behavior. Bound traversal and output, report skipped entries and continuation/truncation, and search an explicit task root.
- Acceptance: test hidden-file options, depth/result/byte limits, inaccessible entries, filename versus content searches, link loops, cancellation, and broad reads outside the project. No automatic all-drive crawl or shell interpolation. Distinguish no matches from failed search.

### B4: Validated dispatch and direct terminal file commands

- Starts after: B2 and B3. Single owner for this turn of terminal integration.
- Owns: proposed `local_harness/tools/dispatch.py`, terminal file-command wiring, and integration tests.
- Deliverable: one dispatcher that validates tool names/arguments and applies the shared permission policy before effects. Expose deterministic direct terminal commands for the four tools without requiring model reasoning. Own a reusable safe-text renderer for untrusted file output at this first exposed file milestone.
- Acceptance: invalid/unknown/denied requests never invoke the underlying operation. Direct commands return actual paths, lines, truncation and errors. Hostile terminal-control-sequence fixtures remain inert when rendered. Cancellation works through the terminal. Configuration controls and existing policy tests still pass.
- Gate: file capabilities can be reviewed independently of the model adapter. C1 and C2 consume this verified dispatcher.

## Wave C: the first conversational file assistant

### C1: Bounded tool loop and minimum context management

- Starts after: B1's verified terminal connection/tool compatibility and B4. Parallel with C2 against the agreed events.
- Owns: proposed `local_harness/agent.py`, `context.py`, and loop tests.
- Deliverable: model requests flow through the dispatcher; results retain tool-call IDs and source evidence. Enforce turn/tool/time/output budgets, bounded correction attempts, cancellation, and clear final/partial/failed states.
- Include context budgeting now. Preserve instructions, recent intent, and complete tool-request/result pairs; report overflow or omitted context explicitly. Durable resumption can wait for D1.
- Acceptance: fake-model tests cover repeated calls, bad arguments, permission changes attempted through task content, unavailable services, cancellation, context overflow, and no final answer. Never treat prose claiming an action happened as execution evidence. No fallback to evaluating generated code.

### C2: Conversational terminal behavior

- Starts after: B4 and the A0 event contract. Can use fake C1 events while C1 is built; final acceptance waits for C1.
- Owns: terminal presentation/wiring and interface tests. C1 owns loop internals.
- Deliverable: user messages, tool progress, paths, partial results, interruption, and final evidence references through the existing control surface. Reuse B4's safe-text renderer for model and file output.
- Acceptance: a scripted conversation exercises actual shared services, safe rendering of control sequences, command availability between turns, and recovery after cancellation/error. The UI distinguishes a requested tool from a completed operation.

### C3: Integrate and evaluate the read-only assistant

- Starts after: C1, C2, E0. Single integration/live-test owner.
- Owns: interaction tests, evaluation results summary, documented limitations, aggregate status.
- Acceptance: deterministic tests pass on the combined revision. Evaluate the subset and repetition/pass rules frozen by E0. Live fixture conversations find/read/search Ubuntu and mounted Windows files, cite matching evidence, handle missing files and malicious content, and honor limits/interruption. Verify offline claims with process-scoped controls or an isolated environment preserving local connections. Record any behavior not tested.
- Report live-model factual correctness, format, tool failures, and latency separately. Compare equivalent direct-model and harness cases with recorded settings; do not infer broad reliability from a few passes. Unsupported or failing cases remain visible and block claims about those capabilities. Never call a model-answer failure a software-test pass.
- Gate: claim the first accepted read-only assistant only when the combined checks and frozen live acceptance rules pass. Record the accepted revision and remaining limitations before D1/D3/D4. A failed model evaluation can enter D2 diagnosis after deterministic core checks pass; D2 does not itself waive this gate or grant additional permissions.

## Wave D: usability and measured reliability

### D1: Durable sessions and recovery

- Starts after: C3. Parallel with D2; coordinate changes to context/events.
- Owns: proposed session storage module, context extensions, terminal save/resume controls, matching tests.
- Deliverable: explicit retention settings, safe local save/resume, complete tool history, and recovery from corrupted/interrupted saves. Resumption revalidates referenced evidence and never replays completed actions automatically.
- Acceptance: restart/resume, changed source files, damaged saves, failed writes, context limits, and cancellation tests. Keep personal content outside Git. Freeze the shared session interface before D3/D4 begin.

### D2: Test which harness changes reduce incorrect outputs

- Starts after: E0, passing deterministic C1/C2 core checks, and C3's first recorded model evaluation, including a failed evaluation. Parallel with D1 only once C3 has passed; otherwise its scoped experiments can help unblock C3.
- Owns: evaluation extensions and narrowly scoped exact-data helpers; coordinate tool registration/loop changes with their owners.
- Deliverable: compare retrieval of small relevant excerpts with full-context input; test typed deterministic calculation/filtering where appropriate; test structured answers and source/value checks. Register any new helper through the existing permission and validation boundary. Do not add arbitrary Python or shell evaluation as a calculator.
- Acceptance: held-out synthetic cases demonstrate the measured effect and failures. A valid schema alone does not establish factual correctness. A source check must compare the claimed value with the correct source/record. Report end-to-end tool selection as well as helper accuracy. Adopt an approach only when measurements justify its complexity; keep a negative result if it does not help.

### D3: Model profiles, switching, and optional streaming

- Starts after: D1 and the verified B1 adapter. Can run beside D4.
- Owns: model/profile/lifecycle code and terminal model controls, with matching tests. Extend B1's explicit Windows runtime path; do not reintroduce Linux startup as a fallback.
- Deliverable: named local profiles, explicit supported settings/capabilities, one loaded model at a time by default, and safe switching without losing the session or changing permissions. Streaming is a separately verified increment where supported.
- Acceptance: switch both ways, reject unsupported features, preserve state on failed loads, handle interruption, and distinguish client cancellation from confirmed server stop. Run live GPU checks serially. Evaluate each selected model/runtime combination; do not assume equal tool or image ability.

### D4: Reuse the core from the browser

- Starts after: D1, B1's completed browser/runtime migration, and the stable shared core/session interface. Can run beside D3 using its existing supported model path.
- Owns: `flight_chat.py`, browser tests, and user instructions. Reuse B1's configured runtime/startup path; any further launcher changes need explicit ownership. Shared-core changes need coordination.
- Deliverable: browser calls the shared logic while preserving existing routes, attached-image behavior, export, safe rendering, and local access controls unless a change is explicitly scoped.
- Acceptance: confirm the helper serves this checkout; preserve unsaved conversations before replacement. Exercise text/images, export, settings, progress, cancellation, errors, and session behavior actually promised. Test browser request boundaries after wiring the new capabilities. An image-capability gap blocks replacement of the existing image path, not unrelated terminal work.

## Later capability chunks

These are planned extension areas. The roadmap does not authorize unrestricted execution, new remote transmission, or deployment. Scope their exact behavior before implementation.

- F1, controlled editing: after C3 and D1. Own an editing tool and its tests. Define permitted targets and explicit user controls; preview diffs, detect changed source files, handle failed/interrupted writes, and test recovery. Broad read access does not supply write permission.
- F2, development commands: after C3 and an agreed execution policy. Own process execution and its tests. Define working directories, environment, output/time/process limits, cancellation, and enforceable restricted modes. Run command and editing implementations concurrently only after their shared policy/dispatcher changes have one owner. Test child-process cleanup and denied side effects before exposing commands to the model.
- F3, richer files and connections: after a reliable read-only core. Split document/image extraction, optional remote providers, web access, and MCP into separate tasks when needed. Each task needs fixtures, capability checks, data-transmission decisions, and explicit failure behavior. None is a prerequisite for the first file assistant.

A native Windows harness entry point can be scoped separately when needed. Reuse the core while adding Windows launch, path, permission, subprocess/cancellation, and integration tests. A Windows `.cmd` that invokes Ubuntu is not native Windows execution. Windows desktop automation requires its own explicit integration; changing the inference-server location does not relocate file tools or commands.

## Handoff and completion protocol

Before every checkpoint commit, review whether behavior, checks, task status, blockers, interfaces, or the next eligible work changed. Update the task's `docs/tasks/<ID>.md` in the same commit when any changed. The coordinator updates [HANDOFF.md](HANDOFF.md) when integrating results or changing assignments; update this roadmap only when boundaries, dependencies, or acceptance criteria change. Ordinary typo fixes need no invented progress entry when state is unchanged.

Use `ready`, `in_progress`, `review_ready`, `integrated`, `blocked`, or `deferred`. Record the missing dependency or failed check for blocked work. The task note reports a base revision, scope, checks with actual outcomes, known limitations, and the next owner/action. The commit containing the note supplies its revision in Git history. Do not make another commit solely to insert a document's own commit hash.

Before marking integration complete, the coordinator reviews incoming diffs and task notes, confirms dependency revisions, checks shared contracts and combined behavior, and reconciles superseded status notes. Retain decisions and unresolved limits. Remove obsolete review instructions and duplicate candidate text. A worker checkpoint, integrated code, live verification, and deployment are distinct states.

Suggested worker brief:

```text
Task ID and objective:
Prerequisite revision and handoff read:
Worktree and branch:
Files owned; shared files requiring coordination:
Deliverable and exclusions:
Required checks and acceptance criteria:
Live-resource reservation, if any:
Task note to update:
Stop when review-ready; report the commit and remaining limits.
```

## Evidence and references

The checked-in source and [HANDOFF.md](HANDOFF.md) establish current behavior. [FILE_ACCESS_PLAN.md](FILE_ACCESS_PLAN.md) defines the detailed file-access target. Scheduling and file ownership above are project decisions, not requirements imposed by a framework.

LM Studio documents model-requested calls, application-side execution, and returning results through its compatible endpoint: [tool use](https://lmstudio.ai/docs/developer/openai-compat/tools). Its [structured-output documentation](https://lmstudio.ai/docs/developer/openai-compat/structured-output) describes JSON-schema response formatting; actual support must be verified with the selected model/runtime. Git documents concurrent branch checkouts in [git-worktree](https://git-scm.com/docs/git-worktree). Installed Git observed for this planning pass: 2.34.1. These sources were checked on 2026-10-23.
