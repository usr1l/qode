# Qode: current handoff

Updated 2026-11-07. Verify Git and live service state before relying on observations.

## Response-efficiency experiments in progress, 2026-11-07

The active integration branch is feat/response-efficiency, based on verified
initial dev/origin-dev e58bcf1. The optimization goal remains active and unfinished.
Nothing from this branch has merged into dev or been pushed. Preserve unrelated
scripts/dev_runtime in the primary checkout. EFFICIENCY_EXPERIMENTS.md owns the
full decision ledger; detailed reports and private evidence retain chronology.

Current checkpoint, superseding the historical live-state paragraphs below:
E00-E23 have decisions; E24 combined verification remains. One checkpoint is the
measured cache option, with saved defaults unchanged. Q6 is loaded at original
131072 physical context, GPU0.3, eight slots, unified Q8 GPU cache, flash attention,
512/128 batches and one temporary checkpoint. The original snapshot restores zero.
The private session passed cancellation/resume, Q6-to-Q8 and Q8-to-Q6 recall;
last recall was 42.800 seconds. Cleanup verified idle/zero queue/reservations.
E22 retains Q6: feasible Q8 was slower; 27B Q4 hit the RAM guard, and BF16/Q5
were deferred. E23 closes without speculation; no viable 27B MTP control exists.
See benchmarks/efficiency-models.md. No held-out inference has started at this
checkpoint; freeze the combined candidate before the predeclared matrix.

Accepted integration changes:

- E00: opt-in measurement and independent graders, 1ca2cc9/merge d266625. Ordinary
  launches remain uninstrumented; measurement alone is not a speed improvement.
  Test-browser timeout cleanup is retained as 71c0c18 after three focused checks,
  including an actual detached Chrome. It adds no generation deadline.
- E13: unchanged session-ID validator extraction, 25f8fe1/merge ce2dd2e; redundant
  native background model polling removed, 65ca9a3. Initial, request and visible
  interface refresh paths remain. Unchanged synchronous context-pressure
  measurement reuse is d975822; remeasure after awaited compaction.
- E05: explicit per-chat Coding catalog, merge 1473599. All six live candidates
  passed; three completed passing pairs saved 67.8%, 58.8% and 40.3%. General
  remains the default. Actual terminal and Standard-web composition, settings,
  drafts and native permission checks passed. See benchmarks/efficiency-catalog.md.
- E06: minimal capability-search guidance, a3dad65/a4578de, with modest 3.9% and
  9.0% savings in two completed passing pairs. See benchmarks/efficiency-discovery.md.
- E19 correctness fix: simultaneous legacy-interface compatibility checks now
  share their probe lock, 28fc915/merge 22f4476. Deterministic regression,
  native lifecycle checks and the fresh one/two/four-chat block passed operational
  checks. Real legacy owners and model mutations still require exclusive access.

These changes still require E24 combined held-out and lifecycle verification.
The catalog/guidance default suite found 384 tests, 294 passing and 90 explicit
skips. Forty-two affected native checks passed, as did model-service, compilation,
Bash and whitespace checks. These are earlier checkpoints, not verification of
future changes. Three terminal UI checks used the primary checkout's pinned
library through an owned temporary symlink that was removed afterward.

Closed without retaining their candidates: E02 non-thinking (accuracy failures),
E03 sampling/default-output changes (mixed task-time results), E04 compact catalog
(regression and file-scope violation), E06 empty skill loader (no passing completed
latency pairs), E07 ranking (identical results for observed searches), E08 generic
MCP machinery (no benefiting installed catalog), E09 deferred web guidance
(discovery stall), E10 tool ordering (no observed checkpoint reuse), E11 stateful
transport (no matched-cache latency benefit), E12 persistent ACP (resume failure
after model switching), E14 pooling (no reproducible local benefit), E16 structured
previews (format/scope failures), and E17 extra scheduler (native bounded I/O
already exists). Preserve evidence and isolated branches; do not merge rejected
experiment ancestries. E03 retains temperature 0.1 and output limit 2048. Its
0.6 screen passed all grades but produced only 6.3% native Coding savings and
mixed direct-task timing, including an 11.5% math regression.

Live model and resource ownership:

Root owns real inference and temporary model changes. Normal exclusive/shared
coordination, one loaded model, owner cancellation and unresolved-state checks
remain mandatory. Preserve user browser servers, drafts, histories and saved
configuration. No automatic generation retry or deadline was added. Private load
and inference guards use 2/2.25 GiB host RAM and 0.5 GiB VRAM reserves; wider
concurrency gates can require more. SDK estimates do not guarantee free memory.

The batch-screen baseline Q6 load has physical context 32768, GPU ratio 0.4,
one checkpoint, eight prediction slots, unified Q8 KV, flash attention and batches
512/128. The preceding GPU-0.4 eight-slot load was captured at
hardware_trials/gpu04-eight-slots-anchor-a/anchor.json. Only slot count changed.
The four-slot load passed exact verification with no warnings; all six diagnostic
prefill/replay probes passed, with at least 4.820 GiB RAM and 1.990 GiB VRAM free.
Cold/replay medians were 21.981/0.835 seconds, versus 20.724/0.831 at eight slots.
These ordered short diagnostics establish no complete-task benefit. Evidence is
under hardware_trials/gpu04-four-slots-{load,prefill}-a. Saved defaults remain
unchanged. Final restoration uses e01/original.json (131072 context, zero
checkpoints, GPU 0.3, eight slots), not the temporary GPU-0.4 anchor.

The first four-slot concurrency block, e19/gpu04-slots4-live-a, stopped after
one of two simultaneous clients failed before forwarding. A transient exclusive
legacy-lock probe falsely rejected another current client. Fix 28fc915 uses a
shared compatibility probe, preserving real legacy-owner rejection and exclusive
model mutation. The deterministic regression failed before and passed afterward.
All 12 installed DeepSeek checks passed. Default discovery passed 295 tests with
90 optional skips on a serial rerun; the first run hit an unrelated setup-terminal
cancellation timeout, which also passed independently. A new immutable baseline
checkout, efficiency-live-concurrency-fixed, carries only this fix over 7c8d14e.
The corrected block e19/gpu04-slots4-fixed-live-a completed all six batches.
Short width-one/two/four times were 40.826/60.689/99.256 seconds; 4K times were
64.828/81.578/161.908 seconds. All fourteen answers retained their own four
expected fields but failed strict JSON because of fences. There were no admission
errors or resource stops. Idle cleanup verified zero queue/reservations, unchanged
saved bytes and 4.770/1.990 GiB free RAM/VRAM. The matched eight-slot block also
completed: short times 41.157/56.379/102.379 seconds; 4K times
62.587/75.509/165.230 seconds. Its fourteen semantic diagnostics passed and all
strict-format grades failed on fences. There were no operational errors or
memory stops. Reject a slot-default change from the small mixed differences.
The compatibility fix remains accepted. See benchmarks/efficiency-concurrency.md
and e19/gpu04-slot-comparison.json. Last cleanup confirmed idle, zero queue/
reservations, unchanged saved bytes and 4.913/1.918 GiB free RAM/VRAM.
The 32K estimated-admission control, e15/retention32k-gpu04-estimate-r1, stopped
on turn five after the provider silently reduced max_tokens from 2048 to one.
Four ACK turns completed; no final retention grade exists. Actual input was
20805 tokens, native estimation was 25423, and Pi's separate character estimate
plus 4096-token reserve caused the clamp. This was not an allocation failure.
Cleanup confirmed idle, zero queue/reservations and unchanged saved bytes.
The old exact prototype also falls back on clamped caps, so its matching live
arm was not started. A revised candidate in efficiency-counting-cap restores
only a reduced known cap after exact input-plus-output admission. A controlled
terminal regression failed before and passed after the change. The candidate
is committed as 7738bfe, with 16 affected native/counter checks and two Standard
web checks passing; default discovery passed 299 with 99 optional skips.
The revised live arm, e15/retention32k-cap-exact-r1, completed six exact ACK turns
and all six input counts matched backend usage. It failed on turn seven because
the native summary dispatch still received a one-token allowance despite 21195
actual input tokens. No final retention grade exists. Cleanup confirmed idle,
zero queue/reservations and unchanged saved bytes. The new isolated candidate
3ed792a in efficiency-counting-summary counts native summaries without recursive
compaction. Controlled native and four-turn Standard-web transactions passed;
default discovery passed 299 with 101 optional skips on a serial run. Its first
live attempt was resource-cancelled during turn one, with no completed grade.
An orphaned owned Chrome from the earlier fixture timeout was closed and absence
verified. Candidate 09eea2a adds tested driver timeout cleanup only; its admission
code matches 3ed792a. After reviewed warning/absence handling, the same physical
control was reloaded and exactly verified, with 5.642 GiB RAM initially free.
The fresh block completed nine turns in 642.122 seconds, including one native
summary. All ten dispatched counts matched backend usage. The final answer
failed the strict format grade and matched only seven of ten field values in
the separate diagnostic. Reject E15 exact-admission adoption; no passing paired
retention/latency benefit exists. Preserve all isolated candidates and evidence.
Cleanup confirmed idle, zero queue/reservations, unchanged saved bytes and
5.844 GiB free RAM. Integration's independent test-driver cleanup passed all
three focused checks, including real detached Chrome; no admission code was
copied. E18's direct control failed its completed grade; full and selective PTC
were owner-stopped after repeated invalid programs. Neither provides completed
latency evidence. Both cleanups confirmed idle and zero queue/reservations.
E18 is rejected and its isolated candidate remains unmerged. No real controller
is currently running. The last completed block is e19/gpu04-128k-cancel-live-a;
its root-cleanup confirms idle, zero queue/reservations and unchanged saved bytes.
Inspect current state before another inference or mutation. The backend
log used is 2026-11-07.1.log; verify rotation for later trials. Unified
32K is one shared pool, not four or eight independent 32K allocations. Four
16K inputs plus output reserve require a larger verified physical pool.

Latest rejected E16 evidence, e16/live/scoped32k-gpu04-a: two completed candidates
recovered all five facts but failed the original format requirement; one also
attempted a prohibited web_fetch call, blocked by the private fixture guard.
The completed baseline missed two fields. A later baseline was resource-stopped
at 1.728 GiB free RAM, with no completed quality result. Cleanup verified idle,
zero queue/reservations and unchanged saved bytes. See
benchmarks/tool-preview-experiments.md. Do not regrade embedded JSON as a pass.

Remaining candidates and gates:

E15 is closed without exact-admission adoption. Its independent synchronous
measurement reuse remains accepted. Candidates 6728f82, 7738bfe and 3ed792a/
09eea2a remain isolated; preserve partial 16K attempts and complete failing 32K
results. The Pi output-clamp limitation remains documented. Initial supported
counting matched 56/56 measurements, and the final ten dispatched counts matched,
but counting accuracy alone did not establish passing retained answers or speed.

E18 selective PTC remains isolated at 0fca812/e164a67 in efficiency-thinking.
Its private direct/full/selective runner now uses scoped-v3 fixtures with the
original graders and identical explicit restrictions across arms. Five controlled
checks passed in 14.213 seconds, including denied direct/nested outside reads,
denied PTC host-module imports, retained parallel reads and actual requested test
execution. The source check is not a general hostile-JavaScript security boundary;
native permissions/sandbox remain unchanged. See e18/scoped-v3-contract.json.
A completed failing selective candidate stops later arms without retry. Live
screens subsequently rejected this candidate; see benchmarks/selective-ptc-experiments.md.
E01 checkpoint memory/cancellation/
resume/capacity, E22 installed
model feasibility and E23 speculation remain unfinished. The detached background
compaction proposal lacks a supported native transaction seam. All installed
9B GGUFs lack MTP heads; conditional 27B MTP depends on actual memory feasibility.
Hardware scripts and staged plans are under hardware_trials. Do not automatically
accept load warnings or copy a different model's prompt template.

E21's completed batch screen found a promising physical-batch effect: at fixed
GPU 0.4 and evaluation batch 512, physical 128/256/512 had uncached diagnostic
medians 21.230/11.981/7.237 seconds. All probes passed, but these are short
non-thinking diagnostics. No task-quality or default adoption follows. Evaluation
batches 256/1024 and physical 64 were slower. See benchmarks/efficiency-hardware.md.
Completed KV screens used the original 512/128 anchor for one-factor
comparison. The physical-512 extension was predeclared and changes only that
field; eight private loader checks passed. Full-task and memory gates remain.
F16, Q4 and CPU-resident Q8 cache each passed six probes without improving
latency. Retain Q8 GPU cache for controls. The F16 flash-off load was cancelled
at the 0.5 GiB VRAM reserve, before inference; exact absence and zero reservations
were verified. No OOM was observed. Physical 16K and 64K each passed exact load
verification and six short probes without improving uncached latency. The E20
64K control completed in 387.839 seconds, nine requests and no compaction. All
ACKs were exact, but final strict JSON failed and only six of ten field values
matched exactly. Wording/schema mismatches are not proof of forgotten facts.
Close E20 without a policy/default change. Cleanup verified idle, zero queue/
reservations and unchanged saved bytes; see benchmarks/context-experiments.md.
A 128K allocation passed exact verification from the same GPU0.4 control anchor,
with no warnings. All six short probes passed, with 20.838/0.869-second
distinct/replay medians and 0.667 GiB minimum free VRAM. Keep the 0.5 GiB guard.
Read-only native calibration found 16478-token long inputs. Four inputs plus
2048 output tokens each require 74104 tokens, within the shared 131072 pool.
The one/two/four-chat long-input block completed in 126.574/257.563/497.630 seconds.
All seven answers contained their own four fields but failed strict JSON due to
fences. No resource stop, truncation or operational error occurred. Four-chat
minimum free RAM/VRAM were 4.941/0.667 GiB. Cleanup confirmed idle, zero queue/
reservations and unchanged saved bytes. See benchmarks/efficiency-concurrency.md.
The separate short four-chat cancellation block completed operationally in
84.287 seconds. Worker zero exited 130; the other three completed with their own
four fields, still failing strict JSON. No resource or forced-cleanup failure
occurred. Final idle/zero queue/reservations and saved bytes verified. Missing
cancelled-worker usage is not an accuracy failure. The four-slot separate-cache
comparison also completed all short/4K width-one/two/four batches. Times were
37.196/55.648/122.949 and 46.977/107.124/148.632 seconds. All fourteen answers
retained their fields but failed strict JSON. Mixed latency changes and lower
VRAM headroom provide no default-change justification. Retain unified cache.
Cleanup confirmed idle, zero queue/reservations and unchanged saved bytes.
E19 closes with its compatibility-lock fix accepted and allocation defaults
retained; combined-candidate concurrency and resume/model-switch remain E24 gates.
The physical-batch task screen first passed math/repair at 128 and 512. Repair
improved 156.833 to 120.644 seconds, while math slowed 30.619 to 34.877. The
second 512 math passed in 24.768 seconds; its repair completed in 195.596 seconds
and passed code assertions but attempted prohibited bash. The guard denied it,
so the full scope grade failed. Do not accept 512 or claim it caused that one
failure. The candidate sequence stopped before its second control. Physical 256
is now loaded and exactly verified at GPU0.4/32K/checkpoint1/eight slots/unifiedQ8/
flash/evaluation512. Its math passed in 34.563 seconds, but its repair repeated
unchanged reads without editing or discovering the required tool. Root interrupted
after observing four identical calls; six requests had started by cleanup. Exit
130, no forced/resource cleanup, idle/zero queue/reservations and unchanged saved
bytes were verified. Physical 256 is not accepted; no completed repair timing
exists. The later control did not run. See the hardware report and
e24/physical256-task-plan.json; preserve all failed evidence and saved bytes.
E21 closes without a hardware-default change. The explicit four-checkpoint load
from the original GPU0.4/32K/512-128 anchor passed six short probes at
20.618/0.869-second distinct/replay medians, with matching control request hashes.
The private integration session then passed begin, explicit admitted cancellation
and recall. It retained the same session ID, temperature 0.1 and output limit
2048; the cancelled worker exited 130 with no forced cleanup and the resume returned the
original code. Evidence is e24/native-lifecycle-a. This does not establish model
switch or final combined acceptance. Eight checkpoints passed all six probes at
21.431/0.834-second distinct/replay medians, and same-session recall also passed
after that reload. Neither larger count supplies a clear replay advantage over
one. The private session remains available for alternate-model recall checks.
N-gram-simple is now loaded from the original GPU0.4/32K/checkpoint1/512-128
anchor, with no separate draft model. Its native math/repair passed in
32.013/160.120 seconds, without an observed task-time gain. The repair's six
backend counters accepted 71 of 93 drafted tokens; process metadata confirmed
the actual ngram-simple flag. Do not confuse 76.3% draft acceptance with model
accuracy. This option is rejected; conditional 27B MTP remains open.
The first Q8 GPU0.3 attempt crossed the VRAM guard at 0.447 GiB with 3.697 GiB
RAM still free. Cleanup verified exact absence and unchanged saved bytes. The
explicit reviewed GPU0.2 adaptation changed only offload relative to that Q8
profile; eight offline loader checks passed. Its load completed and exactly
verified at 32K/eight slots/checkpoint1/unifiedQ8GPU/flash/512-128, leaving
3.794 GiB RAM and 1.248 GiB VRAM free. Q8 is now loaded, with no inference yet.
No target template was copied from Q6. The private session is ready for actual
alternate-model recall before quality/latency screening. Evidence is under
hardware_trials/q8-*, including both reviewed attempts and warning records.
Final restoration still uses e01/original.json.

E24's private predeclared plan and runner are under e24. Native terminal/web scope
checks, source checks and completion/cancellation classification passed controlled
providers; no real held-out case has run. A later private worker extension adds
explicit shared-session state and narrowly scoped one-time approval controls.
Its first controlled run passed five of six checks. The approval fixture failed
closed because the private callback expected an object while native approval
arguments arrived as JSON text. After JSON parsing, both affected native
session tests passed in 5.960 seconds: same-session history/settings survived
resume, and the exact one-time write grant did not authorize a later write.
No production permission code changed. See e24/session-extension-plan.json.
The later hardware-screen and lifecycle-controller extensions passed four
controlled classification checks and seven installed terminal/web/session checks.
The latter took 15.147 seconds. The lifecycle driver has not run real steps yet;
see e24/session-lifecycle-plan.json and controlled-native-extensions-final-a.log.
The same explicit file-tool scope is
appended to both arms, original graders remain unchanged, and attempted forbidden
calls fail the scope grade. This is private verification, not production policy.
Freeze the combined candidate after remaining decisions, run paired held-out
terminal/web cases and separate permissions/cancellation/resume/model-switch/
four-chat/cache gates, then update documentation and review actual staged changes.
Only after all experiment decisions and combined gates complete, merge into dev
and push using the user's existing authorization. Do not mark the goal complete
earlier or replace unknown results with preparation success.

## Efficiency audit and experiment plan, 2026-11-06

Audited dev 491fa3c in audit/efficiency-comparison, isolated from concurrent
terminal-layout work. EFFICIENCY_AUDIT.md compares Qode/Qwen with documented
Codex architecture and inspected Codex 0.163.0 source; installed Codex is 0.166.0.
No hosted Codex quality/latency benchmark or production optimization was made.
The report and reviewed benchmark ledgers distinguish live, controlled and
proposed work; raw synthetic evidence stays outside Git in the private outputs
directory identified in docs/benchmarks/README.md.

Live Q6_K probes reproduced full prefill on byte-identical 1,874-token requests at
zero checkpoints. Native tool continuations also demonstrated partial reuse,
so caching is not globally broken. The matching engine source is llama.cpp
b11026/b49650adb (CUDA backend 2.41.0); recurrent checkpoint A/B is the first
backend experiment, with per-slot memory constraints. Five live native smoke
turns passed, including a 139.355 s six-request repair with two public assertions.
The model first confused a missing skill with executable tool discovery. Three
simple direct tasks completed with reasoning_effort=none; default-thinking
256-token controls exhausted output in reasoning without a visible answer.
Raw reasoning_effort=off was rejected HTTP 400 and is retained as a compatibility test.

Three-repeat controlled measurements cover headless lazy/eager/PTC and actual
Standard web. PTC's one schema embeds 30,119 system characters. Web still includes
1,327 characters of harness-development instructions during ordinary chat.
Lazy scripted tool work required an extra model round but less summed estimated
input. These are payload/overhead findings, not inference speedup measurements.

All 51 targeted native/browser integration tests passed with zero skips. Default
discovery passed 270 with 81 skips; reusing existing pinned terminal dependencies
recovered 40 skipped checks (supplemental 42 passed, 1 native skip; two repeats).
Python compilation, model-service behavior, Bash syntax and whitespace checks
passed. Default remaining skips are opt-in gates; suite counts overlap.

Final live snapshot confirmed the original model instance and load settings,
idle with zero queued work and no remaining inference records. No model reload,
saved configuration edit, personal-history edit or existing-interface restart
occurred. Planned optimizations require their own measured feature branches and
both terminal/web verification; the audit does not enable them.

## Terminal layout, activity and task duration, 2026-11-06

Work uses feat/terminal-layout from dev 491fa3c. The user requested a simpler chat
layout with more visible agent activity and elapsed work time, preserving the
existing theme. Conversation labels/bodies now share a structural gutter. Prose
wraps at word boundaries; fenced code and intentional indentation stay intact.
The old artificial four-space body indent and repeated user prompt markers are
gone. One responsive status row combines phase, elapsed time and actual counters,
with room-dependent activity age/session details. Model loading retains its panel.

Native tool starts show bounded action context: query, page host/path, file path,
pattern or command description. Results retain the associated tool name through
native call IDs, including out-of-order completion. Full arguments remain in F2;
short URL labels omit credentials/query/fragment. No reasoning text, execution,
permission or model-management policy was added. Plain fallback shares action
labels and task durations; native web keeps its own tool/process views.

Each terminal task receives one post-cleanup timing footer, such as Worked for
5m 32s. Distinct interrupted, failed, blocked, output-limit and unverified labels
avoid implying success. A monotonic clock includes startup, tool/approval waits
and cleanup. Live status uses the same minute/hour format. Timings are current
terminal presentation metadata; native history is not rewritten.

Verification: the final default suite completed 362 tests (41 expected native/browser
skips). Both native focused tests passed on private DeepSeek 0.2.1-rc.5: real PTY
follow-up/draft behavior and delayed streaming/tool progress with controlled
providers. All 24 focused terminal-loop/status checks also passed after the SIGTERM
refinement. Coverage includes actual rendered single-row status at 100/60/48 columns,
readable action rows, retained drafts/scrolling, fenced code, bounded labels,
out-of-order tool results, task timing and distinct failure/exit outcomes. A
private renderer preview was inspected visually. Python/Bash syntax, model-service
behavior and whitespace checks passed. No live LM Studio inference or user
interface/model restart ran; histories/configuration/models and unrelated
scripts/dev_runtime are preserved. A fresh qode process imports the new terminal
layout; a web restart is unnecessary for this presentation-only change.

## Tool search and smaller initial context, 2026-11-06

Implemented on feat/tool-search from b8a3cc2. Both headless and Standard web lazy
agents start with read, skill, web_search, web_fetch, search_tools and load_tools.
Unknown custom tools remain visible. Coding includes shell, file editing/search
and job controls; planning, images, questions and presentation are now deferred
alongside the existing browsing, goals, delegation and scheduling groups.

search_tools accepts a task description or exact name and searches registered
metadata locally. Bounded keyword matching activates at most two matching bundles
in the same call; no Internet, auxiliary model or tool implementation enters the
index. load_tools remains compatible. Both use the existing native projection,
retain per-chat selections and enforce next-request admission. Matching usage
instructions follow the tools. Active plan policy, general file-link guidance,
required workspace instructions and native permissions remain in force. Eager,
PTC, custom presets and subagent compositions keep their existing behavior.

The repository AGENTS.md entry shrank from 16,560 to 2,505 bytes. Its complete
prior instructions are retained in docs/AGENT_WORKFLOWS.md, required before Qode
repository work; ordinary conversation does not preload that reference. The
migration was checked against the original text. Other workspace rules are not
changed. Native skills already load their bodies on demand.

A controlled fresh headless fixture (including the same custom echo tool before
and after) reduced schema JSON from 11,474 to 2,416 characters and system text
from 2,824 to 1,713. Native estimated total input fell from 3,581 to 1,135 tokens.
These are fixture measurements, not LM Studio tokenizer counts or latency claims.
Loaded bundles still accompany later requests and discovery can add a model step.

Final verification passed all 351 tests with QODE_TEST_DEEPSEEK=1 and
QODE_TEST_BROWSER=1, with no skips, on private DeepSeek 0.2.1-rc.5 and controlled
providers. Coverage includes actual native web and terminal compositions,
search/exact matches, invalid and unmatched queries, repeated loading, premature
calls, custom-name collisions, permission denial, resume/model switches,
compaction, reference deferral and eager/lazy transitions. The compaction fixture
now supplies multiple complete turns to exceed its budget with the smaller core;
the approval and browser fixtures explicitly select their intended loading mode.
Python/JavaScript/Bash syntax, model-service behavior and whitespace checks passed.

The terminal launches a fresh native process on each turn and reads the updated
plugin then. An existing native web server needs an explicit restart after drafts
are saved. No running interface was restarted, and no user model, settings or
history was edited. Unrelated scripts/dev_runtime remains untouched.

## Search-first research and integration, 2026-11-06

The user selected Bing RSS to avoid accounts and another service. Both launch
compositions now select the `qode-bing-rss` native search provider and anonymous
HTTP fetch. Core tool catalogs expose `web_search` and `web_fetch` immediately;
the existing `browsing` discovery group now owns interactive browser tools and
their instructions. Existing group names/history remain readable. Shared guidance
prefers text search/fetch for factual research and the browser for interaction.
No search failure automatically opens Chrome, retries or chooses another provider.

The provider reuses native HTTP transport and native web tool formatting. A focused
network-free Python helper parses bounded RSS into citeable source metadata and
rejects malformed/oversized XML and DTD/entities. Parser children receive no
inherited credentials, honor cancellation and finish during shutdown. Native
search query arrays now participate in repeated-retrieval detection. No runtime
patch, dependency installation, user settings edit or live model load occurred.
See WEB_RESEARCH.md for the feed's best-effort boundary and provider architecture.

The full installed-runtime/browser suite passed all 346 tests with no skips using
DeepSeek 0.2.1-rc.5 and private controlled providers. Afterward, all six focused
search checks passed, including an added repeated-HTTP-429 failure test. Web and
headless checks prove sources/page text reach follow-up requests before browser
tools load, and existing browser approvals, UI/drafts, settings, compaction and
model behavior remain covered. The discovery compaction fixture now leaves 24K
for its current message plus core schemas; production context limits are unchanged.
Python/JavaScript/Bash syntax, model-service behavior and whitespace checks passed.

A separate live check through the actual native HTTP transport and this provider
returned five source links including NBA/ESPN. This was retrieval only, not LM
Studio generation or a guarantee of model tool selection or answer freshness.

At the integration check, dev already contained 8fee0e9 and 8e22eca through e9b5340.
Search work uses feat/search-first from that existing dev revision. This
checkpoint adds only the search change on top of that dev baseline; other branches,
worktrees, running interfaces and unrelated scripts/dev_runtime remain untouched.
Fresh terminal/native web launches adopt the overlay. Save browser drafts before
an explicit managed web restart; this work did not restart the user's interfaces.

## Independent terminal wheel scrolling, 2026-11-06

The full-screen UI now enables native mouse reporting. Wheel events over the
conversation scroll its viewport without moving keyboard focus; the composer and
value editor swallow wheel events. Coordinate-free wheel keys also target the
conversation instead of prompt_toolkit's default Up/Down translation. Pickers,
settings entry and undersized layouts ignore wheel scrolling. Keyboard history,
multiline movement, Page Up/Down and Ctrl+End keep their existing behavior.

The focused terminal_scroll helper delegates viewport motion to the pinned
prompt_toolkit 3.0.53 pane implementation. Scrolling up pauses automatic following;
returning to the bottom resumes it. Drafts and read positions survive new output.
This is terminal presentation only; shared agent behavior and plain fallback are
unchanged. Concurrent native-web composer work was kept separate during editing.

Default verification discovered 341 tests: 306 passed and 35 native opt-ins were
skipped. Three new tests replay SGR and coordinate-free wheel events through the
running renderer, verify prompt history remains keyboard-controlled, and cover
drafts, focus, incoming output, follow mode, pickers and value entry. The native
PTY follow-up test also passed with a controlled provider and checked that real
terminal output enables mouse reporting. Python compilation, model-service behavior,
Bash syntax and whitespace checks passed. Physical Windows Terminal mouse gestures
were not manually exercised. Existing Qode terminals need a restart to adopt this.
After combining the completed web-composer branch, the isolated native browser
test also passed, including responsive controls, drafts, streaming and loop stops.

## Native web composer layout, 2026-11-06

Developed on feat/web-composer-layout from 8fee0e9, then combined with the terminal
wheel-scrolling work. Terminal picker recovery and unrelated scripts/dev_runtime
work are preserved.

The empty/clipped Activity box came from adding a caption, padding and border to
the native live process wrapper, whose renderer returns no content during a turn.
Presentation now frames only the native settled-turn disclosure button. Progress
moves out of the model slot to the native input dock and shares the message card's
width/clearance. Counters wrap without enlarging the toolbar. Ended tasks show
observed duration, not an indefinitely increasing last-activity age.

Chat settings and model controls use native theme tokens, focus indicators and
compact model-label variables. Toolbar status distinguishes no model loaded from
unavailable status; detailed instructions stay in the model popover. Both popovers
have opaque backgrounds, bounded placement and Escape/focus handling. Reopening
settings clears old fields before the next authenticated read. This is a web
presentation change; shared model selection, terminal behavior, permissions,
execution and session ownership are preserved.

Verification: all 338 default tests passed (35 expected installed-runtime/browser
skips). The installed native web/browser test passed separately using DeepSeek
0.2.1-rc.5, Chrome 146 and controlled HTTP providers/private state. Rendered checks
cover aligned card/progress edges, absent empty Activity framing, reachable controls,
no overlaps/overflow, 1000px and 390px viewports in both themes, sidebars open,
opaque bounded popovers, Escape, retained unsent drafts, loaded/absent/unavailable
model display and ended-turn timing. Existing settings persistence/conflict,
browser tools, streaming and retrieval-stop checks passed in the same fixture.
Screenshots were inspected; no real LM Studio generation was tested. Model-service
behavior, Python/JavaScript/Bash syntax and whitespace checks passed. Read-only
inventory showed no loaded model at inspection; no user model or interface was
started/stopped, and no user settings or histories were edited.

## Terminal model-picker idle recovery follow-up, 2026-11-06

The terminal model chooser and passive status monitor were missing the idle
reconciliation added to model commands and relay admission. They checked the
inference guard first, so an idle server could still produce the unresolved-request
error before the menu opened. Both now reuse the same server-verified reconciliation
before reading model state. Selection also rechecks after a menu wait, including
when another request finishes while the menu remains open. Busy/queued, unavailable
and other ambiguous state retains the original guard; no model mutation is implied.

The installed launcher resolves to this primary checkout. The observed dev revision
de2a7ec already included 19de490, so this was a missed entry path rather than a
missing completion commit. Work uses feat/model-picker-recovery from that dev base
in the launcher's checkout. No other worktree or branch base was rewritten.

All 338 tests passed with native DeepSeek/browser opt-ins enabled, as did the 24
focused picker, monitor, shared-model and inference-completion tests.
New checks cover idle reconciliation before discovery, stale state arising during
menu selection, blocked busy/queued/unverifiable state and monitor recovery without
load/unload effects. A live cancellation-only chooser check opened all five models
after SDK idle/zero-queue proof cleared one stale request. The loaded instance was
unchanged afterward. No generation, model load/unload, settings/history edit or
existing interface restart was performed. Python compilation, model-service behavior,
Bash syntax and whitespace checks passed. Existing terminals need a fresh qode
launch to import the corrected paths. Unrelated scripts/dev_runtime is preserved.

## Retrieval loop prevention, 2026-11-06

The observed stalled lookup repeatedly chose shell retrievals and guessed URLs,
while large HTML/API results expanded its input. Browser discovery was never used.
The shared catalog now exposes `browser` and its search guidance from the first
request. Optional web fetch/search providers and other groups remain deferred.

Both compositions mount `retrieval-policy/` using existing native extension hooks.
It stops a local turn after three consecutive failed/empty retrievals, rejects a
third identical retrieval and allows at most 12 retrieval attempts. Follow-ups
receive a fresh per-agent budget. PTC nested calls use the same budget. These are
retrieval heuristics, not a general proof of progress or a network permission layer.
Valid longer research may also require a follow-up. Native permissions, history,
cancellation and already admitted action handling remain authoritative.

Native spill policy limits model-facing tool previews to 2,048 estimated tokens
and retains full formatted results in private files. Tool values remain intact;
native paginated read and spill failure behavior remain upstream. Browser open and
search return their HTTP status to improve failure detection. No dependency or
runtime source patch was added. Existing saved page dumps are not rewritten.

Verification used private native DeepSeek 0.2.1-rc.5, controlled HTTP providers and
isolated Chrome profiles. The full 334-test run passed 333 tests and exposed one
old assertion expecting browser discovery. Updating that fixture to call browser
directly passed its targeted native open/resume/approval test. Retrieval tests
verify failures stop before a fourth model request, repeated and distinct fetch
limits, PTC nesting, follow-up recovery, bounded web/headless previews and private
full output recovery. Actual native web rendering displayed the stop reason and
accepted subsequent turns. Model-service behavior, Python compilation, Bash syntax
and whitespace checks passed. No new live-model search or quality benchmark ran.

This branch includes the preceding inference-completion checkpoint. User settings,
models, histories, running interfaces and unrelated scripts/dev_runtime are
preserved. Restart terminal/web processes to adopt the new launch overlay. Save
web drafts before `qode web --stop`, then start `qode` again. The separate browsing
worker needs `qode browser stop` to adopt HTTP-status reporting; this closes its
tabs, so preserve any needed page state first. A new chat avoids the old lookup's
accumulated page dumps. Interface and browser restarts were not performed here.

## Automatic inference completion and idle reconciliation, 2026-11-06

Chat Completions now treats each choice's nonempty finish_reason as terminal
generation evidence; all requested choices must finish. This handles clients that
close after stop/tool_calls/length/content_filter rather than waiting for DONE.
Responses/Anthropic terminal events remain supported. Terminal evidence survives
downstream write failure, while request-reader cleanup still has to finish before
releasing its reservation. Forwarded protocol bytes remain unchanged.

The SDK adapter exposes local-instance processing status and queue counts from
the exact configured server. Before relay startup/admission and model operations,
stale inference records can reconcile under exclusive model access when the exact
instance is idle with queued=0, or absent. Active owners, busy/queued instances,
other endpoints, unreadable records and unavailable/ambiguous status retain their
records. This clears bookkeeping without stopping a process, loading/unloading
weights or changing a conversation. Uncertain model-operation journals still need
their existing recovery path. The SDK method is experimental; unsupported servers
fail closed. No process killing or confirmed force-stop unload flow was added here.
That earlier request remains the next separate change after this prerequisite fix.

All 330 tests passed with native DeepSeek/browser opt-ins enabled, including real
HTTP disconnect/write-failure fixtures, multi-choice completion, idle/busy/queued/
absent/invalid/unavailable status, ownership/endpoint/lock boundaries and automatic
stale-record reconciliation before standalone unload. The first full run exposed
one old assertion expecting zero adapter calls; it now permits only the new read-only
processing query while still verifying load is blocked without idle proof.
Model-service behavior, Python compilation, Bash syntax and whitespace checks passed.

Live verification against the saved WSL2/Windows LM Studio endpoint confirmed the
existing Q6 instance was idle with zero queued requests. One stale inference record
was automatically cleared after that proof; the loaded instance was preserved.
A separate stateless request capped at 16 output tokens returned HTTP 200 and
finish_reason=length, then left zero unresolved records after cleanup. No model
load/unload, live interruption/forced stop, user history/configuration edit or
existing interface restart occurred. Existing interfaces need a fresh launch to
adopt relay changes; preserve browser drafts before restarting the web server.
The unrelated scripts/dev_runtime files remain untouched.

## Live replies and native task progress, 2026-11-06

The shared launch overlay mounts `task-progress` in both native compositions.
Headless JSON tasks receive bounded live text frames and progress snapshots over
stdout; the private approval socket retains its original protocol. Native web
exposes per-agent in-memory snapshots through its authenticated owner connection,
with a 500 ms client poll above Chat settings. Changing web chats aborts the old
poll. The route does not load saved sessions or inspect history.

Terminal responses now update a single provisional Assistant block as native text
deltas arrive. Native settlement reconciles the committed response without a
duplicate final message. Abandoned attempts leave the full-screen transcript;
plain scrollback marks them discarded. Interrupted native commits retain their
label. Unsettled streams close before reporting process failures/interruption.
Drafts, indentation, scrolling, resize handling and bounded display remain intact.
No second session store, inference loop, dependency or runtime source patch was added.

Native progress reports request preparation, model waits, reasoning activity,
response text, tool calls/results, approval waits and actual turn outcomes,
including blocked, interrupted and output-limited turns. Counters and last-activity
timestamps derive from observed events; no synthetic progress percentage or
heartbeat is generated during a silent provider wait. Reasoning text and tool
arguments are excluded from the new live stream. Approval observation returns the
original native decision unchanged.

Verification: all 320 default tests passed with 31 expected native/browser skips;
all 320 tests passed with QODE_TEST_DEEPSEEK=1 and QODE_TEST_BROWSER=1. After the
final stream-cleanup refinement, all 16 terminal-chat tests (including one new
interruption-ordering check) and seven live/progress tests passed, including the
native delayed-provider test. Real PTY and Chrome fixtures prove partial text
appears before the held-open provider finishes; native follow-up history contains
one committed reply. Checks cover discarded/interrupted attempts, tool counters,
approval delegation, session isolation, authenticated routes, invalid metadata,
bounded rendering and preserved drafts. Model-service behavior, Python compilation,
JavaScript/Bash syntax and whitespace checks passed. Native web was inspected
visually. Runtime remains DeepSeek 0.2.1-rc.5. These use controlled providers, not
real LM Studio generation or performance measurements.

Existing terminal processes need a fresh `qode` launch. Existing managed web
servers retain their current code; save browser drafts before explicitly stopping
and restarting that server. User models, settings, histories, browser sessions and
paused `scripts/dev_runtime/` work were preserved.

## Interface hierarchy, 2026-11-06

Terminal transcript entries now carry explicit message/activity/notice metadata.
You and Assistant have speaker blocks; System, Warning, Error and Tool activity have
separate styles and labels. Adjacent notices group together. Model switching has
a separate bordered Model activity panel, and the composer retains its own border.
Message text cannot impersonate UI role metadata. Routine browser startup uses a
short notice; F2 exposes its authenticated URL and full instructions. Prose notices
wrap by words and reflow on resize; message/code indentation remains intact.
Terminal font sizes remain controlled by the terminal application. NO_COLOR keeps
the same labels, spacing and frames.

The web launch mounts the private interface-presentation plugin. It styles native
data-chat-flow-kind attributes without replacing components or changing controls:
You/Assistant captions, bordered Activity groups, smaller activity/notice text
and distinct error/notice borders. Terminal/web presentation stays separate from
the shared runtime, permissions, model lifecycle and native history owners.

Verification: the native/browser suite passed all 310 tests before the final prose
wrapping/warning refinements; all 38 terminal screen tests (including the real native PTY),
four focused transcript tests and ten model-picker checks passed after them. Native Chrome checks verify
speaker captions, 15px chat / 13px activity, borders and preserved draft/settings
behavior. Model-service behavior, Python compilation, Bash/JavaScript syntax and
whitespace checks passed. The default suite encountered the unchanged model-recovery
timing race; the subsequent full native run passed that same test. Renderer cells
and the actual native web page were inspected visually with private fixtures.

The requested Q6 GPU profile edit was saved through the atomic shared profile
store outside Git, preserving other settings/models. This work did not reload or
interrupt the user's model. Apply saved load settings with an explicit reload.
Existing interfaces need a fresh launch to adopt presentation code; save browser
drafts before explicitly restarting its managed server. Paused scripts/dev_runtime
work remains untouched.

## On-demand tool loading, 2026-11-06

The shared launch overlay mounts `tool-discovery` for terminal and web. Headless
local tasks and Standard web start with core coding/image/skill/job/planning
tools, plus `load_tools` and a bounded group index. Browsing, goals,
delegation/workflows and web scheduling load when requested. Custom tools stay
visible; a custom `load_tools` collision preserves the full native catalog.
PTC, Minimal, Creator, custom presets and subagents retain their native catalogs.
Terminal `/settings` and web Chat settings share On demand / All tools. The
optional `tool_loading` field defaults to lazy without rewriting older records;
edits apply on the next turn and never load a model. Per-turn preferences are
read once and shared with context admission.

Native request assembly filters schemas and matching optional instruction
sections before header logging and token accounting. A direct-call guard checks
the current admitted header, preventing guessed or same-batch premature calls.
Native execution, permissions, cancellation and nested workflow dispatch remain
in place. Selected groups persist in bounded native plugin records, retaining
reader/projection support in eager mode. Resume, model switches and native
compaction retain selection independently for each conversation. Missing records
permit rediscovery. No runtime source patch or second history database was added.

Controlled checks cover invalid discovery, deferred-to-admitted transitions,
premature-call rejection, four independent chats, separate-process resume,
compaction and model switching, eager/lazy toggling, custom tools/collisions,
PTC transport preservation and header/meter agreement. Native browser checks
exercise discovery before real Chrome operations and approval denial. The actual
authenticated web UI verifies both settings choices, subsequent requests in the
same live agent, preserved drafts and per-chat settings. A scoped loader avoids
polluting PTC's generated SDK. UI tests wait for terminal input readiness and
form navigation completion before input/screenshots, resolving the observed races.

Final native/browser run: 305 of 306 tests passed with QODE_TEST_DEEPSEEK=1 and
QODE_TEST_BROWSER=1. The sole error was the unchanged model-recovery timing test
calling reconcile before its worker finished; the same test passed immediately
in isolation. All feature, native permission, context, terminal and browser tests
passed. Model-service behavior, Python compilation, JavaScript/Bash syntax and
whitespace checks passed. Tested runtime: DeepSeek 0.2.1-rc.5, Linux Node 22.20.0,
Python 3.13.1, Puppeteer Core 25.16.0 and Chrome 146.0.7680.164.
The final default run executed 306 tests with 30 native/browser skips and one
unchanged setup-cancellation PTY timeout; that setup test also passed in isolation.
The affected setup and model-recovery source/tests are unchanged by this task.

A read-only live-model probe used private native history/settings with normal
shared-model coordination. It sent zero model requests because LM Studio had no
loaded model. No weights, user configuration or existing browser drafts changed.
Real-model discovery reliability, token savings, cache behavior and task latency
remain unmeasured. Schema-size reductions are checked with controlled providers;
new tool groups can add an inference round and invalidate local prefix caches.
Existing interfaces need a fresh launch to adopt this code. Save web drafts
before explicitly restarting its managed server. Paused `scripts/dev_runtime/`
work remains untouched.

## GPU offload percentage controls and request-context audit, 2026-11-05

Terminal `/model-settings` and native web Settings > Local model defaults now
display GPU offload as a percentage. Both offer 0%, 8%, 25%, 50%, 75%, 100% and
custom decimal entry from 0 through 100. Shared field metadata keeps canonical
SDK/configuration ratios from 0 through 1. Existing SDK aliases `off` and `max`
display as the equivalent endpoints without rewriting files on read. Invalid
saved GPU ratios produce a field error before rendering.

The control describes model-layer offload, not VRAM usage; GPU KV-cache offload
remains separate. The setting belongs to the shared model, so all chats use its
allocation. Saving preserves other profiles/settings and never loads a model.
Explicitly reload through `/models` or `qode load MODEL` to apply allocation changes.

Private-state tests cover presets, fractional custom values, invalid bounds,
existing SDK aliases, cancellation, persistence, untouched settings and no implicit
reload. Native browser controls were exercised through the authenticated settings
dialog using a controlled provider. No user model allocation or live inference
performance was changed or measured. Existing browser servers/drafts and the
paused untracked `scripts/dev_runtime/` work remain untouched.

Final verification: 299 of 300 Python tests passed with both native and browser
opt-ins enabled. The sole failure was the existing full-screen native test waiting
for its startup banner before input was ready. The unchanged test passes alone;
a controlled one-second startup delay reproduces the failure, and waiting for
the input-ready footer resolves it in a temporary test. The affected terminal
files are unchanged from dev; this test race remains outside the GPU change.
All 14 model-profile tests, native web GPU controls, model-service JavaScript
checks, Python compilation, JavaScript/Bash syntax and staged whitespace checks
passed. Native tests used DeepSeek 0.2.1-rc.5 and controlled providers.

The request-context audit captured the pinned headless profile sending 26 full
tool definitions (21,565 compact JSON bytes), and Standard web sending 32
(29,761 bytes), on each tested turn and continuation. System instructions and
active history accompany them. Native compaction does not trim tool definitions;
the current local route does not support native deferred tool updates. These are
payload measurements, not token counts or evidence of cache misses. Details are
recorded in `docs/DEEPSEEK_RUNTIME.md`. No tool-discovery optimization was added.

## Integrated per-conversation settings, 2026-11-05

The native terminal/browser work and shared-model branch are integrated. The
single loaded model serves every local chat, while context budget, output limit
and temperature persist independently for each native conversation. Terminal
`/settings` and web composer Chat settings use the same validated atomic store.
`/model-settings` and web Local model defaults edit future loads/new-chat defaults.
GPU offload, physical context, cache and prediction slots remain shared. Existing
chats retain preferences across switches and default edits. Temporary environment
overrides affect execution without replacing saved values; the web editor identifies
them. New chats resolve defaults against the current loaded canonical model.

The native runtime guard measures admitted system/tools/messages, applies the
smaller of chat budget and loaded capacity, and uses scoped native compaction.
Oversized newest input fails before provider dispatch. Automatic and native manual
compaction preserve durable native history and use the current model. Rebuilds are
bounded per model request and require durable progress; cancellation prevents retry.
The pinned private source patches delegate only qode-local compaction, retaining
native behavior for other providers. Token counts are native estimates, not exact
tokenizer guarantees. Settings-only sidecars do not replace native history; forks
start with new-chat defaults.

Audit fixes include queued browser actions after shutdown, failed-launch shutdown
cleanup, stale cached model selection during CLI loading, concurrent state-directory
initialization, and config-source preservation when selecting a model. Inference
readiness verifies actual SDK identity/key/capacity rather than prospective saved
load defaults. The relay no longer overwrites explicit per-thread generation values.
The model picker publishes verified state immediately after selection.

The reported model-switch block was one unknown inference reservation. Host logs
confirmed its prediction slot was cancelled and released after the client closed.
Explicit exclusive recovery cleared that record; the same loaded Q8 instance
remained present. No model reload or real inference was used for that recovery.
Future disconnected requests remain unresolved until completion is confirmed.

Verification uses private state, the installed DeepSeek 0.2.1-rc.5, simulated
providers, real PTYs, and temporary Chrome pages. It covers three simultaneous
native chats with separate settings and later resume; context reduction and native
compaction; manual compaction after a model switch; oversized input with zero
provider requests; authenticated web edits, stale saves, temporary overrides,
new-chat isolation and preserved drafts; native approvals and cancellation.
Final integrated run: all 296 Python tests passed with QODE_TEST_DEEPSEEK=1 and
QODE_TEST_BROWSER=1. Model-service JavaScript behavior, changed JavaScript syntax,
Python compilation, Bash syntax and staged whitespace checks passed. Native UI
checks used Puppeteer Core 25.16.0 and Linux Chrome 146.0.7680.164. No live model
generation or hardware performance claim follows from these controlled tests.
Unpublished-history and staged-source scans found no credential signatures or
tracked personal configuration/history/model weights. Historical benchmark evidence
paths remain in the existing history. Integration is authorized for dev and origin/dev.

Existing user browser servers and drafts are preserved. Reopen the terminal to
adopt code changes. Save browser drafts, stop the managed server explicitly, then
start it again to adopt new runtime/UI code. Paused, untracked scripts/dev_runtime
work remains untouched. Historical checkpoints below describe their original
branches and verification, superseded by this integration checkpoint.

## Shared models, settings choices and interrupted streams, 2026-11-05

Numeric model settings now offer common presets and a custom editor in both
terminal and web, using the same field definitions, validation and explicit save.
Presets do not assert memory fit. The browser was checked with a 64K preset and a
90,000-token custom value in a private configuration.

Per-client model selection is superseded by the user's single-model requirement.
All local conversations use the sole loaded language-model instance. Both interfaces
refresh labels from current inventory. The native shared-model plugin refreshes
provider metadata and routes each local turn to that instance; the relay verifies
identity under shared access and applies that model's current profile. Zero or
multiple loaded instances block inference. An explicit switch unloads old weights
before loading the new model and retains histories and drafts. A switch racing
request preparation fails visibly without retry. Terminal and CLI loading keep
existing confirmation, memory checks, exclusion and uncertain-outcome recovery.
The browser displays shared state; actual loading still uses terminal `/models`
or `qode load MODEL`. Its settings model list remains a startup snapshot.

`qode resume` and `qode /resume` open terminal history. An ID selects that session;
`--prompt` retains headless continuation. Previously `/resume` at the shell became
a literal model prompt. Cancellation now shuts down the socket without closing a
response from another thread. The stream reader owns its final close, avoiding the
reported Python chunked-reader cleanup race. Unconfirmed inference remains unresolved.

Verification uses private state and controlled providers, without changing personal
models/settings or restarting the user's browser. Browser checks confirmed Q6 to
Q8 switching within one native conversation, preserved earlier messages in the next
provider request, and preserved unsent text through unload/reload status updates.
Native terminal tests cover the same shared switch without reopening `/models`,
custom/preset saves, resumed history, cancellation, tool execution and real PTYs.
The new monitor initializes owned state before creating coordination locks, avoiding
a race with automatic browser startup. The pinned native volatile-config API is
documented in DEEPSEEK_RUNTIME.md and needs revalidation on runtime upgrades.
Clipboard/attachment work remains paused. The silent bare-launch exits in the user's
transcript have not been independently reproduced.

Checks: the combined 257-test Python suite passed with installed DeepSeek checks
enabled. A subsequent guard against an alias being reassigned between inventory
and readiness passed all nine relay tests, including its new regression case.
Model-service JavaScript, changed JavaScript syntax, Python compilation, Bash syntax
and staged whitespace checks passed. Plain startup/interruption and browser reuse
also passed twice after correcting startup ordering and background status output.
This checkpoint lives on `feat/shared-model-settings`, based on the committed
terminal-permissions implementation. The main checkout has ongoing browser-command
edits from another session; these changes have not been applied to that checkout or
its running server. The isolated checkout reuses installed model-service and terminal
dependencies through local, uncommitted symlinks.

## Shared dedicated browser and native web panel, 2026-11-05

Both native compositions now expose a `browser` tool, and the web right sidebar's
Start page offers Browser. The panel shows a live page image with address, tabs,
history, reload, click, text/key entry, scrolling and explicit shutdown controls.
It controls the same persistent browser as terminal requests. `/browser` and
`qode browser open [URL]` open it explicitly. `status`, `stop` and explicit dependency
`install` commands are available. Core setup installs the pinned Node dependency;
it never downloads a browser or opens browsing tabs.

Headless is the default, including when no display variables exist. Explicit
`--headed` opens a Linux window, requiring a display such as WSLg. Switching mode
requires explicit shutdown first. A private Unix-socket worker owns Chrome beyond
per-turn native runtime lifetime. The dedicated profile preserves site data across
restarts and tabs across terminal turns; it never adopts the regular browser
profile. Puppeteer uses a private debugging pipe and the browser's sandbox defaults.
Agent interactions use native one-time approvals unless the session has Full
access. The authenticated panel controls are direct user actions. Opening/reading
pages and browser search do not add action prompts. Browser traffic and site effects
are not confined by the native filesystem workspace setting.

Browser search uses a normal search-engine page, defaulting to Bing and configurable
through QODE_BROWSER_SEARCH_URL. Existing native web_fetch and credential-dependent
DeepSeek web_search remain unchanged. No new hosted model route is introduced.
Snapshots use bounded external text and fresh element references; the panel uses
JPEG frames rather than embedding visited HTML. Disconnects withdraw queued work.
Already dispatched actions can complete, so interruption reports uncertainty and
never retries a submission. Shutdown bypasses a stalled action queue. Tabs are
shared across interfaces, without per-conversation browser isolation. Initial
controls do not provide uploads, clipboard or browser-extension management.
See [browser architecture and limits](BROWSER.md).

Verification: all 256 Python tests passed with QODE_TEST_DEEPSEEK=1 and
QODE_TEST_BROWSER=1, installed DeepSeek 0.2.1-rc.5, Puppeteer Core 25.16.0 and Linux
Chrome 146.0.7680.164. Controlled local pages and simulated model responses verified
native terminal/web tool availability, persistence across turns, native approvals
and rejection, headless operation with no display, real panel navigation/click/type,
images, stale refs, profile persistence, shutdown, cancelled queued navigation and
native authentication/Origin refusals. The actual panel screenshot was inspected.
A separate temporary-profile headed launch passed under WSLg. Public HTML retrieval
and Bing search returned source text/links; DuckDuckGo reset and Google challenged
this network during provider checks. Those are provider/network observations, not
model-quality measurements. An earlier full run hit a timing failure in an unchanged
model-recovery test; it passed alone and in the final full run. Python compilation,
JavaScript syntax/model-service behavior, Bash syntax and whitespace checks passed.
No live LM Studio generation, model changes or existing browser restart was used.
The private browser dependency was installed; all verification profiles were
temporary. The unrelated untracked dev-runtime files remain untouched.

## Native terminal permissions and escalation, 2026-11-05

Interactive `/permissions` now uses DeepSeek's native catalog and effective sandbox/
approval settings. Existing conversations save changes through the native permission
command and persistence flush. Before the first message, a selection stays pending
until session creation; `/new` resets it to the native default. Inspection generates
no model request or empty conversation. Full access retains explicit confirmation.
The native web picker and approval service remain unchanged.

A repository plugin connects native approval requests to terminal controls over a
private inherited socket. Approvals show tool, session/call identity, reason and
arguments. Reject is the initial choice; Allow once grants only the requested action.
Esc rejects and Ctrl+C interrupts. Full-screen details scroll, narrow windows cannot
confirm hidden choices, and drafts survive prompts. Plain and numbered fallbacks
also withdraw stale prompts and discard their buffered input. Native services retain
tool execution, policy and audit ownership; model/tool stdout is never approval input.

Child pipes drain while the user decides. Signal-safe withdrawal, owner-exit checks,
bounded frames/output and normal process-group cleanup prevent a stale or malformed
request from becoming a grant. Native idle inspection/settings have a 15-second
timeout; generation and human approval do not. One-shot tasks still lack interactive
approval input. Native interactive questions, attachments and cross-profile web
session adoption remain outside the terminal integration.

Verification: all 249 Python tests passed with installed DeepSeek 0.2.1-rc.5 checks
enabled and simulated providers. New native checks cover empty inspection, saved
policy/resume, unchanged new-session defaults, approved writes, subsequent unapproved
write refusal, rejection/cancellation/unavailable answers and invalid changes. Control
checks cover fragmented/replayed/oversized frames, concurrent requests, forged stdout,
pipe drainage, signal reentry and owner exit with a descendant retaining the socket.
Actual PTYs exercised Allow once, Reject, Esc, Ctrl+C and resize at 100x28, 80x24
and 60x22; Enter at 35x12 could not confirm a hidden action. Terminal settings and
drafts were preserved. Python compilation, model-service JavaScript, Bash syntax
and whitespace checks passed. An earlier full run hit the already documented setup
PTY interrupt timeout; it also reproduced with unmodified HEAD prompt code, and the
final full run passed. No live LM Studio inference, personal settings/model changes
or existing browser restarts were performed. The untracked dev-runtime files remain
separate.

## Terminal model-settings input repair, 2026-11-05

Numeric `/settings` fields now use a dedicated editor. Previously they reused the
chat composer, which ignored the field prompt, rejected blank Enter despite the
keep-current instruction, recorded numeric entries as chat input, and returned to
the settings menu after invalid input. The new control displays the current value
and range, retains invalid input with an inline error, supports blank Enter and
Esc cancellation, and preserves chat drafts/history. The menu retains its selected
row. Values remain drafts until the explicit model-defaults save action. Plain
input also retries invalid values. Both paths retain the existing field definitions
and transactional store used by native web. Token counts still require full integers.

Verification: all 213 Python tests passed with installed DeepSeek checks enabled
and controlled providers. New keyboard tests cover integer/decimal edits, invalid
input, blank Enter, cancellation, interrupted waits, shutdown, resize, chat-draft preservation, and
save-only persistence through the complete editor flow. Real PTY previews at
80x28 and 60x22 confirmed the field/error/menu display; the narrow preview also
completed cancellation and exit. Model-service JavaScript, Python compilation,
Bash syntax and whitespace checks passed. No personal settings, models or existing
browser processes were changed. No live inference was needed. Paste/attachment
work remains paused at the user's request.

## Automatic native browser startup, 2026-11-05

Interactive `qode` now starts or reuses one native browser server asynchronously,
without opening a tab or blocking terminal input. `qode web` opens that same server
and exits. Closing the terminal leaves it available. `--no-web` skips automatic
startup; one-shot tasks, setup and history browsing do not start it. `qode web
--status` reports the managed owner/address, `--stop` stops it when inference is
idle, and `--foreground` retains the former dedicated-process launch. `web_port`
and LOCAL_HARNESS_WEB_PORT configure automatic startup, defaulting to 8765.

The new service owner uses the existing native launch/relay path and browser lease.
Startup/stop is serialized separately. Readiness checks process identity and the
native launch-token/cookie exchange. PID creation time, command identity and Linux
pidfds guard managed shutdown; reused/unrelated processes are not signalled.
Foreground/older servers and occupied ports are preserved. The transient effective
config snapshot, status record (including the URL token) and bounded diagnostic
log are private. URL announcements are omitted from that log. Settings source
identity survives the snapshot so the existing web model-settings extension still
uses the actual user config. Browser opening reuses the pinned native platform
handoff. Startup failure keeps terminal input available; timeout requests cleanup.

This starts the installed native HTTP server, not a source watcher. Source edits
still require explicit `qode web --stop` then `qode web`; loaded-model state now refreshes live.
No source reload, existing-browser restart, model load or automatic prompt is added.
The separate untracked nodemon dependency files remain untouched.

Verification: all 198 tests passed in the isolated feature checkout and all 207
passed in the combined checkout after the per-model settings commit, with installed
DeepSeek 0.2.1-rc.5 checks enabled. Real plain/full-screen PTYs started the browser
against a controlled inventory endpoint. Tests checked authenticated HTML, repeated
and simultaneous launch reuse, survival after terminal exit, private files, busy
inference refusal, foreground ownership, port conflicts and cleanup. No provider
POST occurred during startup. Model-service JavaScript, Python compilation, Bash
syntax and whitespace checks passed. Browser-tab handoff was reused from native
code but not opened in a user's browser for this change. Live LM Studio inference,
source reloading and process-isolated offline behavior were not tested. Existing
user processes, settings and histories were not restarted or rewritten.

## Editable per-model defaults in terminal and native web, 2026-11-05

`model_profiles` now stores user-owned defaults by canonical downloaded model key.
Both interfaces, inventory, loading, readiness and request output/temperature resolve
the same settings. Explicit environment settings override profiles; profiles override
global fallback values. Fresh installations retain an empty profile map. No startup
or setup process reapplies machine recommendations over user edits.

Terminal `/settings` edits and saves the current model. Native web **Settings >
Local model defaults** provides the same fields through a local settings extension,
using native owner authentication and Host/Origin checks. The shared store holds
the config lock across read/merge/save, makes an exact-byte backup, preserves other
models and rejects stale same-model edits. Setup context/output edits respect an
existing selected profile. Request caps and temperature follow the requested model,
including native terminal model changes within one conversation.

Saving never loads, unloads or interrupts inference. `/models` shows effective
defaults before an explicit load, and offers reload when an existing instance
does not satisfy them. Native web still loads through `qode load MODEL`; restart
the web interface to refresh its catalog and request settings. Operation journals
retain a settings snapshot so edits during loading cannot change recovery criteria.

Saved these initial machine-specific profiles only where no user profile existed:

| Model | Context | Slots | GPU offload | Output | Evidence for this combination |
| --- | --- | --- | --- | --- | --- |
| Qwen3.5 9B Q6_K | 128K | 8 | 8% | 2K | Requested; exact combination not inference-tested |
| Qwen3.5 9B Q8_K_XL | 128K | 8 | 8% | 2K | Earlier short SDK eight-request check passed |
| Qwen3.5 9B BF16 | 32K | 1 | 8% | 2K | Earlier short SDK one-request check passed |
| Qwen3.8 27B Q4_K_M | 64K | 4 | 8% | 2K | Latest short SDK four-request check passed |
| Qwen3.8 27B Q5_K_M | Global 64K | Backend default | Global 8% | Global 2K | No saved profile; fit unverified |

The four saved profiles share temperature 0.1, unified Q8_0 K/V cache, eval/physical
batch 512/128, zero checkpoints, flash attention and GPU KV offload. Prior short
tests used small prompts, temperature zero and 128-token caps; they establish
limited allocation/concurrency evidence, not full-window, 2K-output or sustained
agent behavior. Machine values belong in private configuration, not built-ins.

The explicit save backed up config.json to
config.json.before-setup-20261105-200213-706f7aa4. Global settings and model state
files stayed unchanged. Read-only SDK snapshots before and after matched exactly:
Q6 remains loaded at 65,536 context/four slots under
qode-load-f6c6dd5b302740b9be409e14118cd29d. Its new 128K/eight-slot profile needs
an explicit reload. No live load, unload or generation ran for this implementation.

Verification: all 197 Python checks passed with installed DeepSeek 0.2.1-rc.5 checks
enabled, using simulated providers. They cover profile selection, journal recovery,
stale/failed saves, setup preservation, distinct request limits after native model
switching, and authenticated native web saves/conflicts. Unauthenticated and hostile
Origin web writes were rejected. Model-service JavaScript, Python compilation,
Bash syntax and whitespace checks passed. A real terminal keyboard check saved
64K to 96K in a private fixture. An isolated browser checked the native settings
page, saved the same change and recovered it after switching models; no console
errors. Owned preview processes were stopped. No user web process was restarted.
The previously reported combined-checkout fixture/menu failures are resolved by
this run. Native compaction headroom and long-context behavior remain the separate,
unresolved limitations recorded below and in DEFAULTS_AUDIT.md.

## Saved terminal chat picker, 2026-11-05

Left Arrow on empty idle input, or `/chats`, opens compatible saved terminal chats
grouped by workspace. Enter opens recent user/assistant text, Esc keeps the current
chat, and New conversation clears the selection/view while preserving history.
Explicit selection passes the saved workspace to the native child process; the
parent directory and current model stay unchanged. Normal Left Arrow editing and
busy input remain intact. Workspace headings wrap fully and hidden choices cannot
be accepted. No invented background-agent status counts are shown.

The read-only adapter uses the pinned native persistence package and optional
existing cached titles, with no agent/provider/user-plugin mounts or second history
database. It excludes web-preset/child/forked sessions the headless runner cannot
adopt. The browser retains its native picker. Limits: 200 recently created sessions,
8 MiB log file, 60 text messages/100,000 characters, eight-second child timeout;
custom persistence roots/encodings and tool/attachment replay remain unsupported.
`/resume ID` remains available without preview for larger logs.

All 188 Python tests passed in the isolated feature checkout with native checks
on DeepSeek 0.2.1-rc.5 enabled. Controlled native history checks verified compressed
storage, unchanged file hashes after browsing, excluded web sessions, and successful
continuation from another workspace with prior context and selected model retained.
Terminal tests cover empty/busy/draft Left Arrow, cancellation, failure preservation,
preview replacement and resize. Real 80x28 and 60x20 PTY previews exercised the
picker and opening saved text. Model-service JavaScript, compilation, Bash syntax
and whitespace checks passed. No real inference, personal history writes or user
browser restart ran. Per-model settings were a separate draft at that checkpoint;
their completed verification is recorded above.

## Model-switch progress display, 2026-11-05

Terminal model switching now shows the target name, current operation stage,
elapsed time and a temporary loading bar above the composer. Only a finite SDK
loading fraction from 0 through 1 becomes a percentage. Unloading, verification
and cancellation cleanup animate without fabricated percentages; verification
replaces the bar even if loading reached 100%. Drafts remain editable and unsent
until the operation settles. Ctrl+C retains the existing bounded cleanup path.

`model_progress.py` supplies common labels, validation and a plain/TTY renderer;
`terminal_progress.py` owns the full-screen panel. Shared operation polling now
refreshes roughly three times per second instead of hiding progress changes for
ten seconds. CLI `qode load` and plain mode update one line on supported terminals
or emit sparse plain progress when redirected. The browser's loading workflow
still uses `qode load`; no in-page browser panel is implemented.

Validation used an isolated checkout to separate this change from paused per-model
profile drafts. The isolated suite passed 177 of 178 checks, including all eight
installed-runtime checks with simulated providers. An unchanged setup PTY test
timed out waiting five seconds for cancellation, also on a targeted rerun; this
remains unresolved. The earlier 177-test run passed before the final CLI stale-percent
regression was added, and that regression passed in its targeted CLI suite.
At application time, the combined checkout passed 167 checks, skipped eight native
checks and retained three profile-related fixture failures. The combined profile
verification above now passes those checks and the setup PTY test. Model-service
JavaScript, Python compilation, Bash syntax and whitespace checks passed. A real
60x20 PTY preview in both checkouts exercised unloading, loading, verification and
successful header updates with a controlled adapter. No real model operation,
personal-settings change or user-browser restart ran for this feature.

## Q4 64K/four-slot live check, 2026-11-05

Qwen3.8 27B Q4, using its configured native preset, passed four concurrent
direct SDK tasks at 65,536 shared context, four prediction slots and 8% GPU
offload. All four exact JSON checks passed in 236.01 seconds, with four
overlapping client-observed decoding intervals. Prompts used 2,049 to 2,050 tokens;
each reply used 59 tokens under a 128-token cap. Temperature was zero, thinking
disabled and overflow policy stopAtLimit. This is a short-request capacity test,
not a full-window or DeepSeek agent evaluation.

Load settings: unified Q8_0 K/V cache, eval/physical batch 512/128, zero
checkpoints, flash attention and GPU KV offload enabled. Initial free RAM was
20.079 GiB. Minimum free RAM/VRAM was 2.242/3.701 GiB during loading and
2.840/3.598 GiB during inference. No reactive 2 GiB RAM / 384 MiB VRAM stop
triggered. These sampled values are not guaranteed reserves.

Q4 was unloaded and the original Q6 64K/four-slot/8% settings restored exactly,
under a new instance ID. Saved configuration bytes remained unchanged;
postflight readiness passed with no unresolved inference. The first restoration
verification hit the existing GPU `numCpuExpertLayersRatio` off-versus-zero
comparison: SDK settings already matched the initial snapshot. A private override
containing only the original GPU ratio let the coordinator verify and adopt the
same instance. Evidence retains the initial mismatch and final verification.

The user requested Q6 128K/eight slots as a daily profile. That exact combination
was not tested in this run; the earlier 256K/four result remains separate. The
saved editable defaults are recorded above. This test used immutable model-service
source 83685bc and SDK 2.0.0, independent of the profile implementation.

Evidence: ~/outputs/qode-q4-64k-four-2026-11-05/REPORT.md, summary.json,
q4-64k-four/threads-4.json, telemetry-4.json, loaded.json, outcome.json,
unloaded.json and postflight.json.

## Interactive model selection, 2026-11-05

Terminal `/models` now opens a temporary selection menu instead of appending model
statistics to the transcript. It shows shared readable names, precision variants,
the current selection and unloaded status. Up/Down moves, Enter selects and Esc
cancels. The draft is retained, narrow windows keep the selection visible and
undersized windows block acceptance. The plain terminal uses the same workflow
with the shared terminal/numbered selector. `qode models [--details]` remains the
diagnostic inventory command.

Loaded choices receive a fresh identity/readiness check. All local conversations
now follow the sole loaded instance, as described in the shared-model checkpoint above. Unloaded choices require an explicit load confirmation,
defaulting to Cancel, followed by acknowledgement of any memory warnings. Existing
`ModelOperations` owns loading, coordination, cancellation and recovery. Failed or
uncertain loads do not become successful selections. Browsing sends no model prompt.
Opening the picker initializes owned application state before acquiring locks, so
using it before the first message does not break subsequent launch.

`terminal_picker.py` owns transient menu presentation and reuses the shared menu
viewport helper. `model_picker.py` owns the application workflow. Both interfaces
continue using `HarnessModelCatalog` and the same labels, readiness and coordination
services. Native web now displays the live shared model; unloaded choices still
need terminal `/models` or `qode load MODEL`. The explicit load dialog is terminal-only.

The terminal passes its selection explicitly on every turn, preserving the session
ID. Source inspection and the controlled native runtime test correct the earlier
assumption that headless resume always keeps the previous model: the native
headless runner installs its configured default model into the resumed agent
context, retains earlier messages and emits its own model-change notice. No new
native runtime patch is needed. A later active-model journal update cannot override
an explicit terminal choice. The saved configuration default is unchanged.

Verification: all 171 Python tests passed with `QODE_TEST_DEEPSEEK=1`, including
eight installed-runtime checks on DeepSeek 0.2.1-rc.5 using controlled providers.
The model-switch integration test observed different requested model IDs on two
turns of one native session and retained earlier conversation content. The real
PTY test opened/canceled the picker before the first message, then completed two
turns while preserving a draft. Deterministic coverage includes selection without
loading, warning refusal, failed/canceled loading, stale instance reassignment,
state ownership, client override precedence, resize and renderer shutdown.
Model-service JavaScript, Python compilation, Bash syntax and whitespace checks
passed. Real PTY previews at 110x30 and 60x20 showed names only, current selection,
header updates and the default-Cancel loading dialog. No live LM Studio generation,
load/unload, personal-settings edit or user-browser restart ran for this change;
real-model switching/loading remains unverified.

## Readable model names and grouped inventory, 2026-11-05

`qode models` groups variants under readable names such
as Qwen 3.5 9B, with the smallest files first. Precision and reported UD tags remain
explicit. Model context limits appear separately from reported loaded context,
parallel slots, flash attention and GPU KV cache. The default view no longer dumps
instance hashes or Python dictionaries. `qode models --details` prints exact keys,
instance IDs and all reported settings. File sizes describe weights, not runtime RAM.
The terminal's former grouped `/models` and F2 inventory views have been superseded
by the interactive selection checkpoint above.

`model_display.py` supplies shared labels and ordering to the terminal, CLI and
web/headless model catalogs. The terminal startup label uses the same formatting
when a cached weight key is available; unrecognized instance IDs remain opaque.
The browser launch banner also uses its catalog name. Names are presentation only:
download keys, preset grouping, instance bindings, selection and loading behavior
are unchanged. Inventory now carries each instance's reported config from the same
REST snapshot, removing the separate catalog read previously used for the dump.

Verification: 157 default Python checks discovered, 149 passed and eight native
checks skipped. All eight optional native checks passed separately on installed
DeepSeek 0.2.1-rc.5 with controlled providers, including terminal resume/cancellation
and native web startup. Shared-catalog tests cover both profiles and exact routing;
display tests cover grouping, settings/limit separation, details, unknown metadata,
filename fallback, duplicate precision text and control sanitization. A pre-existing
plain-terminal PTY test now waits for the next prompt before testing idle Ctrl+C,
avoiding a race with help output. Model-service JavaScript, compilation, Bash syntax
and whitespace checks passed.

Live read-only LM Studio inventory confirmed both compact and detailed CLI views.
The full-screen `/models` and F2 views were inspected through a real PTY. An isolated
native web preview showed all five friendly model labels in the actual picker,
including loaded state and retained UD tags. Its temporary server/browser were
closed afterward; the user's browser was not restarted. No live inference, model
load/unload, model-file rename or personal-settings change ran for this work.

## Terminal slash-command picker, 2026-11-05

Typing `/` now opens a live command list with descriptions and prefix filtering.
Up/Down selects, Enter runs, Tab fills without running, and Esc dismisses while
preserving input. `/resume` fills a trailing space for the required session ID.
The menu lists `/help`, `/new`, `/resume`, `/session`, `/status`, `/models` and
`/exit`; `/quit` also resolves to exit. Unsupported names show no matches and
never become model requests. `/plan` remains unimplemented in the terminal.

`terminal_commands.py` is the registry for discovery, help, aliases and argument
validation in both full-screen and plain terminal input. Existing handlers retain
their runtime/shared-model owners. Menu navigation does not invoke a model or change
permissions. Commands cannot run while a task is active. Completion can edit a draft
during work; the user must press Enter after cleanup to run it. Narrow menus keep the
selected choice visible; undersized windows block acceptance. Argument entry and
multiline editing retain their normal arrow keys. Native web retains its own UI;
this change adds terminal discovery, not a new shared application capability.

Verification: 152 default Python tests discovered, 144 passed and eight native
checks skipped. The opt-in native full-screen test passed separately against
installed DeepSeek 0.2.1-rc.5 with a controlled provider, covering menu dispatch,
unknown-command rejection without inference, two-turn recall, retained drafts
and cleanup. Its PTY assertion now requests a redraw when checking text because
raw output bytes do not reconstruct incremental screen updates. Keyboard tests
cover filtering, selection, Tab/Enter, required IDs, aliases, Escape, resize,
unknown names and commands drafted during work. Terminal captures were inspected
at 110x30 and 48x15. Model-service JavaScript, Python compilation, Bash syntax and
whitespace checks passed. No live LM Studio inference or model changes ran.

## Terminal visual skeleton, 2026-11-05

`qode` now uses a full-screen layout in supported terminals: compact Qode/DeepSeek
header, cached model label, workspace/configured context, scrollable conversation,
activity/session row and persistent multiline composer. Enter sends; Ctrl+J or
Alt+Enter adds a line; the slash picker above supersedes initial Tab-only completion;
Page Up/Down scroll; Ctrl+End follows
new output; F2 reveals detail. Errors remain visible. Drafting during a turn does
not submit or queue another request. Below 48x14, input remains preserved but cannot
be submitted unseen. `/status` reports configuration without claiming measured usage.
`qode --plain`, unsupported terminals and missing UI dependencies retain scrollback.

`terminal_screen.py` owns rendering/input on a separate thread. The existing
`terminal_chat.py` loop retains the main-thread runtime/signal owner and uses the
same launcher, relay and native history. Shutdown restores terminal state and
prints the resumable session ID. No approval modes or model lifecycle settings
changed. This is terminal presentation work; native web remains a separate UI
over the shared services. Design reference and expansion boundaries are in
[TERMINAL_DESIGN.md](TERMINAL_DESIGN.md), with official Codex/Claude Code sources.

Explicit setup now installs hash-checked prompt_toolkit 3.0.53 and wcwidth 0.2.13
into ignored `scripts/terminal_runtime/vendor/` using Python pip. Those packages
were installed locally for this work; global Python packages were not changed.
Startup does not download packages. NO_COLOR retains monochrome output. The
paused nodemon work remains separate.

Verification includes real key decoding, multiline/bracketed paste, input preserved
across resize, hidden-input submission refusal, draft retention during work, detail
toggle, interruption routing, rendering-thread shutdown and plain fallback. A real
PTY with installed DeepSeek 0.2.1-rc.5 completed two turns against a controlled
provider, retained the earlier marker and an unsent draft, and left no unresolved
inference. The existing native suite also passed, including authenticated web
startup, cancellation and refusal behavior. Terminal captures were inspected at
110x30 and 60x20, in color and monochrome. Header rows wrap to preserve complete
paths and labels; the minimum usable size also accounts for wrapped headers and
composer height. No live LM Studio generation or model loading ran.
The default suite's existing setup PTY interrupt test intermittently timed out;
three subsequent isolated runs passed without a source change to setup.
The final full run passed: 144 tests discovered, 136 passed and eight optional
native tests skipped. Those eight native tests passed separately (the ten-check
DeepSeek suite includes three unit tests, plus one native full-screen check).
Model-service JavaScript, Python compilation, Bash syntax and whitespace checks
passed. No remaining test failure was observed in the final run.

## Initial interactive terminal and separate entry points, 2026-11-05

At this initial checkpoint, bare `qode` opened scrollback chat, superseded by the
visual skeleton above; `qode web` retains the native
browser. The terminal shows the caller's workspace and startup model, accepts
successive messages, and continues the native session ID. `/help`, `/new`,
`/resume ID`, `/session`, `/models` and `/exit` provide initial controls. Ctrl+C
interrupts a task and returns to input after owned child/relay cleanup; Ctrl+D
exits. One-shot `qode chat "task"`, quoted-prompt shorthand and existing `qode
resume` behavior remain available. Empty `qode chat` now errors instead of opening
a browser. Help and setup guidance describe the separate commands.

`terminal_chat.py` owns presentation and the prompt loop; shared `deepseek_launch`
still owns the native runtime, provider overlay, model coordination and lifecycle.
`process_output.py` drains bounded stdout/stderr lines without blocking signal
handling. Output controls are sanitized, malformed events fail explicitly, and
native history remains authoritative. Startup alone runs no model request or
package download. No UI dependency was added in this initial checkpoint; standard-library readline
provides line editing and in-memory input history. The paused nodemon files in
`scripts/dev_runtime/` remain separate and no `qode dev` integration was added.

Each message currently starts a new native headless process and displays committed
steps, not individual tokens. No approval/question dialog, attachment input,
transcript replay or in-session model switching was implemented at this checkpoint.
Native unavailable approvals still fail closed. Web presets remain incompatible
with headless resume. Existing compaction limitations remain documented below.

Verification: 132 Python tests discovered; 125 passed and seven optional native
checks skipped. All seven native checks also passed on installed 0.2.1-rc.5 with
controlled providers, including terminal follow-up recall and denied writes with
unavailable approval. The denial fixture uses read-only policy because native
workspace-write deliberately permits temporary directories. PTY checks exercised
startup, help, idle Ctrl+C and exit; process tests verified task signal forwarding,
handler restoration, split output, output limits and child cleanup. Model-service
JavaScript, compilation, Bash syntax, CLI help and whitespace checks passed.
The installed `qode` launcher resolves to this checkout. Personal settings and
the existing browser were preserved. No model loads or live LM Studio requests
ran for this change; real-model turns through the new loop remain unverified.

## Context allocation boundaries at 8% offload, 2026-11-05

The initial sweep comprised twelve live attempts with current Windows memory;
the table also includes later BF16 and Q4 trials. The common reduced-memory
profile uses GPU ratio 0.08, unified Q8_0 K/V cache, flash attention, GPU KV offload,
batch 512/128 and zero checkpoints.
The RAM monitoring floor was initially 3 GiB, then 2 GiB for the latest BF16
four-slot/one-slot and Q4 128K/one-slot trials at the user's request. The VRAM floor
remained 384 MiB. These are reactive samples, not reserved memory. Largest completed
configurations are:

| Model | Shared context | Requests | Batch seconds | Minimum free RAM / VRAM GiB | Boundary evidence |
|---|---:|---:|---:|---:|---|
| Qwen3.5 9B Q6_K | 256K | 4 | 96.39 | 6.342 / 1.779 | Earlier same-day pass reused; reported model maximum |
| Qwen3.5 9B Q8_K_XL | 208K | 8 | 249.03 | 3.663 / 0.429 | 224K and 256K cancelled during loading for VRAM |
| Qwen3.5 9B BF16 | 64K | 1 | 56.62 | 2.065 / 1.843 | 128K loading cancelled for RAM; only 66 MiB above RAM floor at 64K |
| Qwen3.8 27B Q4 native preset | 128K | 1 | 64.63 | 2.067 / 3.273 | Highest Q4 context tested; 48K/four also passed; only 68 MiB above RAM floor |
| Qwen3.8 27B Q5_K_M | None established | 4 | n/a | n/a | 12K loading cancelled for RAM |

Q8 also passed 192K/eight in 247.60 seconds. Q4 passed 16K/four in 244.32 seconds.
BF16 at 4K loaded, but the benchmark rejected its undersized shared pool before
submitting a request; it is load-only evidence. The historical BF16 16K/four
success used 22% offload and a 2 GiB RAM floor, so it does not validate this profile.
Q4 uses the saved qwen38-27b-ud-q4-medium native preset. The initial Q4 four-slot
and Q8 eight-slot boundaries were narrowed in 16K steps; exact hardware maxima
and sustained daily defaults are not established. Q8 at 208K had only 55 MiB
above the VRAM cancellation floor.

Each completed batch passed all exact JSON checks; multi-request batches showed
overlapping client streams. Prompts were about 2K tokens with output capped at 128,
temperature zero, thinking disabled and stopAtLimit, through SDK 2.0.0. These are
shared allocation tests, not full-window or native DeepSeek terminal/browser tests. Host conditions
vary; the timings do not establish a controlled model-speed or quality ranking.

All submitted requests settled and every trial instance was unloaded. Restored
Q6 at 64K/four slots/0.08 with every SDK load setting matching the initial snapshot,
including its original FP16 cache, batch 2048/512 and 32 checkpoints. Saved config
bytes are unchanged, readiness passed, the model journal succeeded and unresolved
inference is empty. No restoration prediction ran. Existing clients need restarting
to use the new instance. No per-model defaults or production source changed.

Evidence: ~/outputs/qode-context-limits-2026-11-05/REPORT.md, attempts.csv/json,
limits.json, per-trial settings/results/telemetry and postflight.json. The sweep
used a private source snapshot at 83685bc and the installed pinned SDK.

An explicitly requested BF16 retry retained 8% offload, 16K/four slots and the
same reduced-memory profile and monitoring thresholds. It started with 20.082 GiB
free RAM and was cancelled during loading at 2.837 GiB free RAM (minimum free VRAM
4.381 GiB). No inference ran; this was the operator's 3 GiB RAM stop, not a confirmed
backend OOM. Cleanup was verified and Q6 restored with every load setting matching
the new pre-test snapshot; saved settings stayed unchanged, readiness passed and
unresolved inference is empty. This retry established no completed configuration.
Evidence:
~/outputs/qode-bf16-retry-2026-11-05/REPORT.md and postflight.json.

A subsequent BF16 16K/two-slot run passed 2/2 requests in 98.11 seconds at 8%,
with minimum free RAM/VRAM 3.276/2.365 GiB and the original 3 GiB RAM floor.
After the user lowered that floor to 2 GiB, 16K/four passed 4/4 in 189.20 seconds
(minimum free RAM/VRAM 3.587/2.361 GiB), then 32K/one passed in 54.44 seconds
(3.634/2.266 GiB). Neither later batch actually needed the lower floor. The
four-slot run started with 22.016 GiB free RAM, versus 20.082 GiB in the cancelled
retry; these results do not isolate slot count or the threshold as the cause.
The 16K two/four-slot SDK load settings differed only in maxParallelPredictions.
32K/four remains untested for BF16 at 8%; later 64K/128K single-slot trials follow below.

Cleanup and exact Q6 restoration were verified after these trials; saved settings
stayed unchanged, readiness passed and unresolved inference is empty. Only the
private benchmark monitor used the 2 GiB floor; no application default changed.
Combined evidence: ~/outputs/qode-bf16-2gib-2026-11-05/REPORT.md, summary.csv/json
and postflight.json; earlier two-slot evidence: ~/outputs/qode-bf16-slots-2026-11-05/.

The later Q4 128K/one-slot trial passed its single exact JSON check in 64.63 seconds,
with 2,050 input tokens and 59 output tokens. It retained 8% offload, Q8_0 KV cache,
batch 512/128 and zero checkpoints. Initial free RAM was 21.925 GiB; minimum free
RAM/VRAM during inference was 2.067/3.273 GiB. No stop triggered, but RAM was only
68 MiB above the retained 2 GiB monitoring floor. This validates a short request
with that allocation; full-window, sustained and 128K/four-request behavior remain
untested. Cleanup and exact Q6 restoration passed, saved settings are unchanged,
and unresolved inference is empty. Evidence:
~/outputs/qode-q4-128k-one-2026-11-05/REPORT.md, summary.csv/json and postflight.json.

BF16 later passed 64K/one at 8% in 56.62 seconds, with 2,050 input tokens and
53 output tokens. Initial free RAM was 20.111 GiB; minimum free RAM/VRAM during
inference was 2.065/1.843 GiB, only 66 MiB above the retained 2 GiB RAM floor.
The requested 128K/one follow-up started with 20.678 GiB free RAM and was cancelled
while loading at 1.778 GiB free RAM (minimum free VRAM 1.640 GiB). No 128K request
was submitted. The SDK snapshot was empty, the operation ended as cancelled and
unresolved inference was empty; no backend OOM was established. Intermediate
contexts and full-window/sustained performance remain untested.

After both trials, exact Q6 restoration and readiness passed, saved configuration
bytes were unchanged and no unresolved inference remained. No application default
changed. Evidence: ~/outputs/qode-bf16-64k-one-2026-11-05/REPORT.md and
~/outputs/qode-bf16-128k-one-2026-11-05/REPORT.md, summary.csv/json and postflight.json.

## Q8 128K eight-slot trial at 8% GPU offload, 2026-11-05

Qwen3.5 9B Q8_K_XL completed eight short SDK tasks at unified 128K context,
eight slots and GPU ratio 0.08. All eight exact JSON checks passed in 256.35
seconds, with 424 output tokens and eight overlapping client-observed streams.
Sampled minimum free RAM/VRAM: 3.530/1.179 GiB; no monitoring floor triggered.
The previous FP16-cache/2048-512-batch/32-checkpoint profile failed the backend
memory estimate at 128K and was not loaded. The successful profile used Q8_0
K/V cache, batch 512/128 and zero checkpoints. Flash attention and GPU KV offload
remained enabled. Prompts were about 2K tokens each; full-context, sustained-load
and native agent behavior remain unverified.

Unloaded Q8 afterward and restored the default Q6 at 64K/four slots, now applying
the already-saved GPU ratio 0.08. Its prior loaded ratio was still 0.3; every
other SDK load setting matched. Saved configuration bytes stayed unchanged,
readiness passed and unresolved inference is empty. Existing clients need a
restart to use the new instance. No Q6 restoration prediction ran. No production
source changed; the trial used a private source snapshot at 238f326.

Evidence: ~/outputs/qode-q8-128k-eight-2026-11-05/REPORT.md, summary.csv and raw
per-stage logs, settings, telemetry, request results and final snapshot.

## Saved GPU offload changed to 8%, 2026-11-05

At the user's request, saved model_load_options.gpu.ratio is now 0.08 globally
for future ordinary Qode loads, shared by terminal and web. Context remains
64K and output remains 2K; no other saved field changed. Used the existing
atomic save and verified its exact-byte backup. Generated load configurations
for all five downloaded model keys and configured native presets use 0.08.
The existing Q6 instance remains at 64K/four slots/0.30 until explicit reload;
its full loaded settings were unchanged. No inference or model mutation ran.
Historical benchmark profiles retain their measured settings. At that checkpoint,
only Q6 at the 256K/four-slot profile had completed inference verification at 0.08.
The prior defaults audit is a snapshot taken before this saved-setting change.

## Installed-model discovery in both harness profiles, 2026-11-05

Web and headless launches now populate qode-local from the shared LM Studio
inventory, replacing the single opaque instance entry with readable model names,
quantizations and loaded status. Configured preset aliases are grouped and
embeddings excluded. Catalog metadata respects advertised input modalities and
context capacity. The relay exposes the same catalog at /v1/models and accepts
any cataloged loaded instance only after checking its current identity and settings.
Reservations follow the requested instance, not the startup default. Unloaded,
unknown, stale or reassigned choices never reach inference or trigger JIT loading.
Loading remains explicit; restart the interface to refresh this per-launch snapshot.

Verification: 119 Python tests discovered, 114 passed and five optional native
checks skipped; all eight installed DeepSeek checks then passed on 0.2.1-rc.5
with controlled providers. Model-service JavaScript, Python compilation, Bash
syntax and whitespace checks passed. Chrome inspection of an isolated native web
session using a read-only real inventory snapshot showed all five Qwen variants
with quantization/status, grouped the extra preset, and omitted the embedding.
Changing the picker to Q8 updated the composer label correctly. The existing user
browser/session was not restarted; no model loads, generation or saved-setting
changes were performed. Live LM Studio inference with a non-default picker choice
remains unverified. Snapshot screenshot: /tmp/qode-installed-model-picker.png.

## Q6 256K four-slot trials, 2026-11-05

Follow-up runs at GPU ratios 0.10 and 0 completed all four short SDK tasks
correctly, in 94.65 and 103.62 seconds respectively (zero offload took 9.47%
longer in these single batches). Both produced 212 output tokens and four
overlapping client-observed decoding streams. Sampled minimum free RAM/VRAM:
8.418/1.871 GiB at 0.10, 6.033/3.457 GiB at 0. Full SDK load configurations
differed only in GPU ratio; pre-load host memory availability also varied.
No memory cancellation triggered. Each prompt used about 2K tokens, with
thinking disabled and output capped at 128; these are not full-context or
DeepSeek agent tests. A later 0.08 run also passed all four tasks in 96.39 seconds,
with 212 output tokens and four overlapping streams. Its minimum free RAM/VRAM
was 6.342/1.779 GiB, but it started with less free host RAM. The 1.83% time
difference from 0.10 in single batches establishes no meaningful advantage or
optimum. It used a private source snapshot at 54c8d6b because unrelated edits
were arriving in the shared checkout; the SDK and benchmark fixture were retained.

After each follow-up, restored the original 64K/four-slot/0.30 profile with
every SDK load setting matching its pre-test snapshot. Readiness passed,
saved configuration bytes stayed unchanged, and no unresolved inference
remains. Existing clients need restarting to use the new loaded instance.
Evidence: gpu-010/REPORT.md, gpu-008/REPORT.md, gpu-000/REPORT.md and completed-comparison.csv
under the evidence directory below. No production code changed.

Attempted Q6_K with unified 262,144-token context, four slots, Q8 KV cache,
batch 512/128, zero checkpoints, flash attention and GPU KV offload. At GPU ratio
0.15, loading/settings verification succeeded. Four short SDK requests were
submitted, then cancelled when the user specified 0.30 offload. One finished
correctly; three acknowledged userStopped and all cleanup completed. This is
not a completed batch or a full-context test. Sampled minimum free RAM/VRAM:
7.825/1.417 GiB; the cancellation was user-directed, not a memory stop.

At requested GPU ratio 0.30, loading reached 144 MiB free VRAM and triggered the
384 MiB monitoring floor; minimum free RAM was 8.623 GiB. No inference ran.
The initially unknown journal was reconciled only after Windows logs confirmed
cancellation/abort/unload, the SDK snapshot was empty and memory recovered.
Backend estimates (5.154 GiB VRAM) did not predict the observed pressure.

Restored original Q6 settings exactly: 64K context, four slots, GPU ratio 0.3,
original cache/buffer/checkpoint configuration. First restoration verification
rejected an explicitly copied GPU `numCpuExpertLayersRatio: off` because expected
normalization produced 0 while the SDK returned `off`; retry with the original
ratio-only override verified/reused the same instance. This verifier edge case
remains unfixed. Final configuration comparison found no differences, readiness
passed, saved configuration bytes are unchanged and no unresolved inference
remains. Existing harnesses retain the old instance ID and need a restart.

Evidence and per-attempt results:
~/outputs/qode-q6-256k-four-2026-11-05/REPORT.md and attempts.csv. No DeepSeek
compaction changes or long-context agent verification were performed.

## Defaults audit and setup continuation, 2026-11-05

The user returned to the normal setup walkthrough, unloaded the benchmark model
and ran bare `qode load`. Read-only verification now shows Q6_K at GPU ratio 0.3,
64K context and four prediction slots, superseding temporary benchmark loaded
states below. Four comes from LM Studio defaults; Qode's saved load options only
specify GPU ratio. Output cap is 2K and temperature 0.1.

[DEFAULTS_AUDIT.md](DEFAULTS_AUDIT.md) separates all Qode configuration fields,
effective LM Studio load/base-prediction settings, native defaults and interface
differences. The user requires future shared changes to cover terminal and web;
this is now stable guidance in AGENTS.md. No runtime/profile values changed.

Audit findings: native compaction defaults to 65,536-token headroom, invalid for
the current 64K/2K and fresh 32K/4K routes. Source shows the pre-step handler warns
and continues without compaction. LM Studio base prediction reports thinking
enabled and `truncateMiddle`; Qode does not explicitly override either. Legacy
Qode reasoning/permission/network fields do not control native behavior. Headless
does not compose web agent presets and rejects their sessions for CLI resume.
These require policy decisions and paired integration tests, not assumptions
from short direct-SDK benchmarks.

Both native configuration dumps succeeded without booting apps. Headless schema
export was complete; web schema export was partial and exited 1 on four preset
carriers. Installed source supplied standard-preset details. No inference, tool
execution or context-pressure test ran. Private exports:
~/outputs/qode-defaults-audit-2026-11-05/. Native image/tool/cancellation/resume
verification and a compaction correction remain next work.

## Q6 eight-slot GPU 0.33 test, 2026-11-05

After unloading Q8, loaded Qwen3.5 9B Q6_K at GPU ratio 0.33 with unified 64K
context and eight prediction slots. All eight approximately 2K-input direct SDK
retrieval/arithmetic requests passed in 59.34 seconds, with eight overlapping
client-observed decoding streams and 430 total output tokens. SDK 2.0.0 was used;
these were not DeepSeek agent tasks or a general model-quality benchmark.

Sampled minimum free RAM/VRAM: 11.21/1.935 GiB. Neither the 3 GiB RAM nor 384 MiB
VRAM monitoring threshold triggered. All requests returned normal final responses
and cleanup completed. The loaded model/settings were verified afterward; no
unresolved inference remains and saved configuration bytes are unchanged. Q6
remains loaded with this temporary profile, superseding the Q8 loaded state below.

The prior Q8 eight-slot run at GPU ratio 0.22 took 91.82 seconds. Context and
fixtures match, but offload, output counts and host/cache conditions differ;
the timings compare these profiles rather than isolating quantization effects.
Long-context, sustained-load and native agent behavior remain unverified by this
short test. Private evidence, scripts and matching Qode launch command:
~/outputs/qode-q6-eight-2026-11-05/gpu-033/REPORT.md and summary.csv.

## Q8 eight-slot GPU 0.33 trial, 2026-11-05

Retried the same unified 64K/eight-slot Q8 profile with GPU ratio 0.33. The
monitored load was cancelled when free VRAM reached 13 MiB, below the retained
384 MiB floor. Sampled minimum free RAM was 7.63 GiB. No inference ran, so this
attempt provides no speed comparison. The reactive threshold was crossed between
probes; this is a monitored cancellation, not an observed OOM.

Windows logs confirmed cancellation/aborted startup, SDK snapshots were empty
and memory recovered. Qode recorded cancelled without a recovery override.
Restored and verified the prior GPU 0.22, unified 64K/eight-slot profile. No
unresolved inference remains; saved configuration bytes are unchanged. No new
generation test was run during restoration. Private evidence and restoration
logs: ~/outputs/qode-q8-eight-2026-11-05/gpu-033/REPORT.md and summary.csv.

## Q8 eight-slot live test, 2026-11-05

Qwen3.5 9B Q8_K_XL loaded through the shared coordinator using a temporary
profile: GPU ratio 0.22, unified 64K context and eight prediction slots. No model
was loaded before this run. All eight approximately 2K-input retrieval/arithmetic
requests passed strict JSON checks in 91.82 seconds, with eight overlapping
client-observed decoding streams. Each returned 53 output tokens. Pinned SDK
2.0.0 was used directly; these were not DeepSeek agent tasks.

Sampled minimum free RAM/VRAM during inference: 5.31/0.810 GiB. The monitor
paused half a second between host probes; neither the 3 GiB RAM nor 384 MiB VRAM
cancellation threshold triggered. All requests returned normal final responses,
cleanup completed and no unresolved inference remained. Q8 remains loaded with
the temporary profile; saved configuration bytes are unchanged. Previous Q8
four-slot timing was 44.32 seconds, but host/cache conditions were not controlled.
This verifies eight short requests, not eight independent 64K contexts, sustained
load, a hardware maximum or agent reliability.

Private evidence, scripts and matching Qode launch command:
~/outputs/qode-q8-eight-2026-11-05/REPORT.md, summary.csv and test-config.json.
This loaded-state observation supersedes the historical BF16 observation below.

## DeepSeek swap, 2026-11-04

DeepSeek Harness replaced Codex in all interface commands. At this checkpoint,
both `qode` and `web` launched native web; the later initial-terminal checkpoint
supersedes bare-command routing. `chat PROMPT` launches headless;
`resume ID --prompt TEXT` continues a DeepSeek session. Native web owns
workspaces, tools, approvals, attachments and history. Qode retains shared model
management, server startup, locks, uncertainty records and setup.

Private runtime 0.2.1-rc.5 uses a committed npm lock and scoped timeout patches.
See [DEEPSEEK_RUNTIME.md](DEEPSEEK_RUNTIME.md). Schema 1/2 settings migrate to 3
without writing until an explicit save. Old history, installed Codex and weights
are preserved. The custom Codex web/UI, RPC adapter, terminal launcher, branding
patches, build tool and feature-only tests are removed. Transport/coordinator and
setup tests remain, with new native DeepSeek checks.

Verification: 113 Python tests discovered, 108 passed and five opt-in native tests
skipped. The eight-check DeepSeek suite then passed with the real 0.2.1-rc.5
runtime (three unit checks plus five native checks). Native checks used simulated
providers for streamed generation/resume, file-tool execution, interruption with
an unresolved record, upstream failure without retry, and authenticated web HTTP
startup/shutdown. The web test also verified idle model mutation access. Existing
transport tests cover protocol bodies, split events, long prefill, disconnects,
locks and cleanup. Setup tests exercise repeated setup, exact migration backup,
PATH refusal and real PTY selectors. Model-service JavaScript, Python compilation,
Bash syntax, CLI help, prerequisite checks and whitespace checks passed. Targeted
setup/CLI/launch tests passed after the final discovery and argument adjustments.
`./setup.sh --no-setup` then reinstalled both locked dependency sets successfully;
the full Python suite, all eight DeepSeek checks and doctor passed afterward.
Final unresolved inference list was empty. This was a reinstall on the existing
WSL machine, not a clean-machine installation test.

Live Windows LM Studio: generation succeeded through native DeepSeek headless
and Qode's production relay using the already-loaded Qwen3.5 9B BF16 instance,
16K context and the retained temporary gpu-022 profile. The explicit harness
verification marker also passed. The first attempt returned one reasoning token
without a final answer; logs showed a one-token request cap. A subsequent request
with the configured 2048 cap returned QODE_OK, and the final verification command
passed. These runs also encountered long CPU-heavy prefill. No model reload,
load-setting save, or history migration was performed. Native DeepSeek probe
sessions were added in its separate state home. User settings remain schema 2
on disk until an explicit save; runtime migration selects DeepSeek immediately.

Live tool use, images, cancellation, resumed recall and model switching remain
unverified with LM Studio. HTTP web authentication/startup passed; visual browser
interaction was not exercised. Clean fresh-machine installation, native Linux GPU
inference and process-isolated offline operation remain unverified. Earlier model
benchmarks below are historical observations, not a current loaded-state report.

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
