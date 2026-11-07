# Response-time experiment ledger

Started 2026-11-06 from `dev` at `e58bcf1`, after fetching and verifying
`origin/dev`. Integration branch: `feat/response-efficiency`. This is the completed
execution record for [the efficiency audit](EFFICIENCY_AUDIT.md), including its
failed/capped attempts and the preceding conversation. The objective is shorter
agent response and completed-task times without losing task correctness,
capabilities, permissions or conversation state.

## Branch and decision rules

All accepted work accumulates on the integration branch. Isolated experiment
branches may start from it and merge back only after their gates pass. Keep
unsuccessful code out of the integration branch, but retain the experiment's
measurements and rejection explanation. Do not merge this branch into `dev`
until the final checklist is satisfied. Preserve unrelated `scripts/dev_runtime`
and all work belonging to other sessions.

Status values: queued, investigating, implemented-for-test, measuring, accepted,
rejected, unsupported-with-evidence. An unsupported item requires an actual
capability/resource check and a recorded reason, not an assumption or lack of
time. A queued item is unfinished. Conditional experiments advance when their
dependencies establish feasibility; uncertainty never counts as a benefit.

Every experiment record must contain its hypothesis, baseline/candidate commits
and effective settings, fixtures and repetitions, response/task times, quality
grades, memory where relevant, failure/cancellation behavior, evidence paths,
decision and retained or removed changes. Record all failed/rejected/truncated
attempts. Changes to measurements alone are supporting test infrastructure;
production diagnostics stay opt-in and must demonstrate negligible overhead.

## Acceptance gates

Use paired tasks and fixed effective settings, varying one factor at a time.
Separate cold, warm, new-chat, resumed-chat and post-tool requests. Counterbalance
candidate/baseline order where possible. Begin with three paired trials to reject
failures, then expand representative cases for a retention decision. Report
ranges and uncertainty; three trials do not establish a tail percentile.

Retain a runtime change only when it reduces measured response/completion time
or removes measured repeated work with no loss on the applicable graded suite.
Prefer a material improvement (target 20% for task changes, 50% for preparation)
but record absolute savings as well; small deterministic overhead reductions can
qualify when they add no complexity or risk. A faster failed/truncated answer is
not an improvement. Do not redefine acceptance after seeing results.

Quality fixtures cover exact output, extraction, arithmetic, multi-step math,
single/multiple-file repairs with hidden assertions, local evidence and citations,
tool discovery, large-result recovery, corrected instructions, resume and
compaction. Integration gates include approvals/denial, untrusted instructions,
cancellation/uncertainty, model changes, independent chats and retained drafts.
Keep held-out cases for combined verification. No finite suite proves universal
accuracy preservation; report its coverage rather than claiming that guarantee.

Shared behavior must pass actual native headless and Standard web composition
checks. Terminal-specific lifecycle work must also preserve the shared backend
and web behavior. Never replace the native agent loop, approval owner or history
store. Do not grant permissions or add automatic generation retries/deadlines.

Live tests use the existing local model and synthetic workspaces. Acquire normal
model coordination, verify idle state before mutations and preserve uncertainty.
Checkpoint/load experiments may temporarily reload the same model under the
user's testing authorization. Record originals and restore them after rejected
variants. Measure memory before and during changes; do not load an additional
model concurrently or consume the user's remaining memory blindly. A checkpoint
is counted per slot. Save an improved machine profile only after its full gate.

Private evidence root: `${HOME}/outputs/qode-response-efficiency/`. Commit only
reviewed measurements, portable fixtures/test code and decisions. Do not commit
raw prompts from users, credentials, histories, instance IDs or personal settings.
Distinguish actual model tokens, rendered-template tokens, native estimates,
serialized bytes, cached input and newly evaluated input. Preserve Windows
backend and WSL client clocks separately; unavailable values remain unavailable.

## Complete experiment inventory

| ID | Point and hypothesis | Required test / retention evidence | Status |
| --- | --- | --- | --- |
| E00 | Stage-level request and turn measurements; reproducible quality suite | Correlate native turn, relay, inference, tools and cleanup without payload changes or material overhead; both interfaces; grade full tasks | accepted |
| E01 | Recurrent-state checkpoints restore warm/new-turn reuse | Compare 0/1/4 and, if headroom permits, 8 checkpoints; identical/replayed/appended/alternating prompts; memory and cancel/resume; keep only proved gains | one-checkpoint option accepted; no saved-default change |
| E02 | Per-chat thinking control avoids needless reasoning on suitable work | Verify accepted API values and capability mapping; off/default on simple and difficult tasks; UI parity; preserve default quality and malformed-call/truncation guards | rejected |
| E03 | Sampling and output budgets prevent wasted thinking or truncated answers | Adequate output budgets; supported temperature/sampling choices one at a time; grade completed answers and tool JSON; no blanket accuracy tradeoff | default changes rejected |
| E04 | Smaller discovery bundles reduce context without adding too many rounds | Current lazy/eager versus file/shell bundles; greeting/read/edit/test/research/mixed tasks; warm and cold total latency and capability retention | rejected |
| E05 | Stable explicitly selected task catalogs avoid repeated discovery/prefix changes | Coding/research/general compositions with persistent selections; compare complete tasks, model calls and cache reuse; preserve session settings | accepted |
| E06 | Skills and executable capabilities need clearer discovery | Reproduce invalid skill("edit files"); test empty/nonempty catalogs, names, skill activation, removal of wasted model rounds | guidance withdrawn at E24; empty-loader filter rejected |
| E07 | Search ranking can improve capability recall | Existing lexical matcher versus aliases/BM25 using exact names, synonyms, typos, mixed/no intent; only retain if actual task behavior improves | rejected |
| E08 | Large/custom MCP catalogs may benefit from generic lazy metadata | Registered custom fixtures, name collisions, server capability changes and permissions; measure schemas, extra discovery and actual task latency | rejected |
| E09 | Web harness-development procedures can load only when needed | Defer detailed HMR/build guidance; retain identity, native rules and existing servers; ordinary chat plus actual development workflows in native web | rejected |
| E10 | Rendered-prefix stability matters beyond message JSON | Loaded-template/token tests across reasoning history, new users, tools, settings and compaction; evaluate supported history/order changes without quality loss | rejected |
| E11 | Append-only schema or incremental provider transport may preserve cache | Verify actual server/template support before prototype; compare semantic equivalence, prefill and failure recovery; reject unsupported emulation | rejected |
| E12 | Persistent native terminal ownership can remove process preparation | Supported native lifecycle only; at least 20 turns, switching, cancellation, approvals, settings refresh, orphan prevention and web coexistence | rejected |
| E13 | Repeated status polling/settings-helper startup may be avoidable | Measure components first; coalesce/cache only with fresh authoritative inference admission, idle lease release and immediate model/settings correctness | accepted |
| E14 | Upstream connection reuse may reduce per-call overhead | HTTP transport A/B, streaming/error/disconnect cleanup and credentials; keep only meaningful measured savings without uncertainty regression | rejected |
| E15 | Token-budget calibration can prevent overflow and unnecessary compaction | Prose/code/JSON/CJK/images/tools versus actual tokenizer/template; exact counting near boundary or immutable-item caching; overhead and headroom | exact admission rejected; measurement reuse accepted |
| E16 | Structured tool previews can reduce subsequent prompt work | Several budgets, decisive facts/errors/citations at start/middle/end; full private output retrievable; grade evidence, context growth and task time | rejected |
| E17 | Safe parallel I/O can reduce serial tool waiting | Independent reads/retrievals versus sequential calls; preserve write ordering, approvals, exceptions and cancellation; distinguish model concurrency | rejected |
| E18 | Selective or lazy PTC may amortize its large SDK prompt | Current PTC/direct modes and selective SDK prototype; live aggregation exposed repeated invalid programs; no passing task pair | rejected |
| E19 | Four simultaneous chats need measured capacity and fairness | Short/4K/16K widths 1/2/4 and cancellation completed operationally; mixed slot/cache timings; no format passes or full-window guarantee | lock fix accepted; allocation defaults retained |
| E20 | Compaction timing and retained history may change total task cost | 16K/32K incomplete controls, completed failing 64K retention; no passing latency pair; detached background transaction unsupported | closed; no policy change |
| E21 | Physical context, offload, batches and KV precision affect serving speed | Serving diagnostics improved, but batch task gates failed; offload/cache/context results supplied no accepted complete-task default | closed; defaults retained |
| E22 | Alternative installed models/quantizations may finish work sooner | Feasible Q8 passed both tasks but was slower; 27B Q4 hit the RAM reserve; BF16/Q5 deferred under current headroom | closed; retain Q6 |
| E23 | Speculative decoding or same-model MTP may improve generation | N-gram drafting active but no task-time gain; 9B MTP heads absent; 27B MTP untested without a viable control allocation | closed; no adoption |
| E24 | Combined changes may interact and lose isolated benefits | Retained Coding passed six held-out repetitions; two passing pairs saved 29.4/46.6%; lifecycle and capacity verified; baseline model/test failures retained | retained subset accepted; known limits documented |

All inventory rows derive from the audit's prioritized experiments and measured
findings. E03, E06, E08, E09, E13, E14, E18 and E23 make previously grouped subpoints
explicit so they cannot disappear under a broad completed heading.

## Experiment records

The records below preserve the sequence of experiments. Earlier pending labels
and live-state descriptions are historical checkpoints; the inventory above and
the final dated decisions take precedence.

### Baseline and branch establishment

`dev` and `origin/dev` both resolved to `e58bcf1` on 2026-11-06 before creating the
integration branch. The original checkout contains only unrelated untracked
`scripts/dev_runtime/`. Current live Qwen 3.5 9B Q6_K remains at 128K physical
context, 0.3 GPU ratio, eight slots and zero checkpoints. The initial SDK snapshot
was idle with zero queued requests; free memory was approximately 5.78 GiB RAM
and 0.61 GiB VRAM. These are snapshots, not guarantees or benchmark minima.

Prior audit evidence is preserved in `qode-efficiency-audit-2026-11-06/` beside
this execution's private evidence directory. Its results seed hypotheses only;
new code and configurations need their own measurements.

### E00: accepted measurement infrastructure

Accepted `1ca2cc9`, merged as `d266625`. The opt-in observer retains bounded counts,
timestamps and whitelisted provider usage, never prompt/output bodies. It has no
ordinary-launch activation or payload changes. The native test hook adds turn,
purpose and tool timings on its separate clock. Correlation is serial request
order, not a cross-process trace ID. Missing usage remains unavailable.

Ten focused tests passed, including actual relay byte equivalence, HTTP 429
cleanup, malformed metadata, concurrent observers and graders that reject faulty
repairs. Twelve controlled native turns (three off/on pairs on each interface)
all completed the same two-request read/reply task. The observer microbenchmark
median was 0.344 ms per request. Terminal off/on medians were 1548.44/1509.94 ms;
web medians were 340.47/344.06 ms, with an 839.38 ms instrumented outlier retained.
These noisy timings establish diagnostic overhead, not faster model inference.
See [measurement usage and limitations](benchmarks/efficiency-measurements.md)
and private `e00-observation-first.json`. The parent independently reran all ten
focused checks after merging. Default launches remain uninstrumented.

### E01: first checkpoint pair, still measuring

Baseline code is `1de8a1e`; the experiment changes only the loaded checkpoint
count. Saved configuration bytes remain unchanged. Synthetic direct requests
use the normal coordinated relay, temperature 0.1, explicit non-thinking, an
adequate 16-token cap and exact `OK` grading. All initial answers completed with
two output tokens. Private scripts and complete observations are in `e01/`.

At zero checkpoints, four identical 1,867-token requests took 14.1549, 13.6485,
13.2281 and 13.6810 seconds. Three appended follow-ups took 13.6668, 13.6554 and
14.2155 seconds. Backend logs confirm full prompt evaluation each time. At one
checkpoint, the cold request took 14.0195 seconds, repeated requests took 0.3201,
0.3277 and 0.3438 seconds, and appended follow-ups took 0.9728, 1.0887 and 1.1322
seconds. These are initial paired fixtures, not an overall agent speedup claim.
Alternating-prefix, larger counts, memory, quality and cancellation gates remain.

The SDK resource estimate is identical for checkpoint counts 0/1/4/8. It therefore
does not establish their incremental memory cost. Actual memory observations are
recorded instead. One-checkpoint short trials retained roughly 4.45-4.62 GiB free
host RAM and 0.65 GiB free VRAM after requests. These are snapshots, not peaks;
other controlled browser tests shared host memory during this first batch.

The first reload completed in LM Studio but Qode verification rejected copying
the full reported GPU object: its normalizer expects numeric zero for a reported
`numCpuExpertLayersRatio: off`. A read-only SDK comparison proved the model was
idle and checkpoint count was its sole changed load field. The test configuration
then requested only the original explicit GPU ratio, and the normal coordinator
adopted that verified instance without another reload. Both attempts are retained
in `load-checkpoint1-a.json`, `post-load-verification-failure.json` and
`adopt-checkpoint1-a.json`. No recovery record was discarded or verification
bypassed. The experiment helper checks every reported field against the original.

Four checkpoints completed the same direct fixture with a 14.4478-second cold
request, 0.3503-0.3594-second identical repeats and 1.0080-1.0481-second appended
turns. Returning to the original shorter prompt after extensions took 1.8139
seconds, compared with 14.0019 seconds at one checkpoint. After warming separate
prefixes, both configurations reused them in about 0.4 seconds. All 33 direct
answers across the first 0/1/4 batches passed exact grading.

Backend logs identify each partial recurrent checkpoint as 50.251 MiB. Eight
checkpoints across eight slots could retain approximately 3.14 GiB of checkpoint
data alone. That would consume most current host headroom, so an eight-checkpoint
trial is conditional on later memory/slot results rather than started blindly.
Four checkpoints across eight slots imply at most about 1.57 GiB for this data;
this arithmetic excludes other allocations and is not a peak-memory measurement.

Native Qode baseline composition at four versus one checkpoints completed all
five greeting/remember/recall/read/repair turns. Four-checkpoint times were
17.783/10.120/9.874/30.555/140.893 seconds; one-checkpoint times were
16.149/10.065/10.134/42.006/148.644 seconds. Each repair made seven requests,
including an extra read and invalid skill lookup, and passed its two public
assertions. Sampling and shared host load remain confounders; these single runs
do not establish a reliable repair speedup. A return-to-zero batch is underway.
That baseline uses unchanged `dev` application code at `e58bcf1`, equivalent to
the first integration baseline before the later E13 import optimization.

The return-to-zero batch reproduced slow identical requests: 13.6033, 13.6163,
14.0878 and 13.7162 seconds. Host memory then fell below the experiment's 2 GiB
reserve and the guard stopped between completed requests. The queued native-zero
batch did not start. Read-only verification showed idle/zero queued work, no
inference reservations and the original loaded settings, including zero
checkpoints. The stopping appended request's client row was not persisted because
the private helper checked memory before saving; its time is unavailable. The
helper now persists evidence before applying that guard. Other applications share
the host, so this memory drop is not attributed to checkpoint allocation.
Evidence: `e01/checkpoint0-b/` and `zero-return-memory-stop.json`.

The later GPU-0.4 follow-up used physical 32768, eight slots, unified Q8 GPU
cache, flash attention and 512/128 batches. Four and eight checkpoints each
loaded with exact verification and passed all six short diagnostic probes.
Distinct/replay medians were 20.618/0.869 seconds at four and 21.431/0.834 at
eight, versus 21.230/0.829 in the one-checkpoint control. All request hashes
matched. Minimum free RAM/VRAM were 6.990/1.991 and 6.824/1.991 GiB; changing
host activity prevents using those snapshots to infer incremental allocation.
These probes do not fill every checkpoint across eight busy slots. No extra
checkpoint count is accepted from the similar replay times. The earlier
four-checkpoint rollback benefit remains a separate observed case.

Integration's private native session passed remembering a code, explicit
cancellation after provider admission, and same-session recall at four
checkpoints. The cancelled worker exited 130 without forced cleanup, and the
resume returned RIVER-724. All requests retained temperature 0.1 and output
limit 2048. Reloading Q6 with eight checkpoints also preserved the session and
returned the same code. Cleanup after every step verified idle, zero queued
work/reservations and unchanged saved bytes. Switching to a different model and
final combined verification remain open. Evidence: hardware_trials/
gpu04-checkpoints{4,8}-{load,prefill}-a and e24/native-lifecycle-a, including
initial-review.json. These are real terminal lifecycle checks, separate from
the controlled terminal/web permission and session-runner checks.

### E13: accepted import and redundant-polling reductions

Accepted `25f8fe1`, merged as `ce2dd2e`. Extracting the unchanged session-ID
validator removes an unnecessary launch dependency import from settings/history
helpers. Twenty counterbalanced subprocess pairs had median helper times
69.26/61.46 ms; 18 pairs were faster, with a median paired saving of 7.77 ms.
Import tracing attributed 6.245 ms to the removed graph. No state read, revision
check, validation rule or model admission is cached or skipped.

Agent verification covered deterministic and native settings/history behavior,
compaction, oversized-input refusal and actual native web integration. After
merging, the parent reran 21 deterministic checks successfully, with one native
history test skipped in that default invocation (already passed in the agent's
opt-in run). Details and all raw paths are in
[preparation measurements](benchmarks/efficiency-preparation.md). E13's polling subpoint is also accepted as `65ca9a3`, with its measured report
in `7c8d14e`. Removing the autonomous native status timer retains startup,
request/assembly refresh and the existing browser/terminal status owners. Two
out-of-phase native fake-web pairs reduced inventory calls10 to5 per10 seconds;
no-viewer calls2 to0 per4.2 seconds. CPU changes were small/noisy and composer
latency did not improve. A phase-aligned pair showed no difference and remains
recorded. Native authentication/model-switch/unload/recovery and actual Standard
browser checks passed; the parent reran all six focused service tests. This is a
reduction in redundant work, not a claimed user-task latency improvement. See
[polling evidence](benchmarks/efficiency-polling.md).

Decision: retain these two bounded reductions. There is no measured justification
for an additional model/readiness cache that would weaken authoritative refresh.
The separate persistent-process experiment is rejected under E12. E13's isolated
checks are complete; its interaction checks remain part of E24.

### E02: non-thinking candidate rejected by real quality checks

Candidate `121c4cc` exposed native per-chat Off/On/Default choices and passed
controlled terminal/web/default-payload checks. A fixed candidate checkout then
ran seven real fixtures in counterbalanced Default/None order, plus one explicit
Medium arithmetic control. Effective load was Qwen3.5-9B Q6_K, physical32768,
checkpoints0, GPU0.3, eight slots, logical16384, output2048 and temperature0.1.
All15 native turns exited normally, with no length-truncated responses.

Default passed4/7 strict grades in773.163 seconds over27 model requests. None
passed2/7 in402.317 seconds over23 requests. These totals describe different
quality outcomes and are not an accepted speedup. None returned3801 for47*83;
Default and the separate Medium control returned3901. None also returned prose
instead of the requested integer on the multi-step math case. Both modes returned
semantically correct extraction/evidence data inside unwanted Markdown, failing
the unchanged strict-JSON graders. Both failed the two-file repair's hidden
assertions by retaining count=len(items) instead of total quantity. The Default
repair took401.370 seconds and12 model requests; None took181.596 and9. Unchanged
files were repeatedly read before discovery and editing.

Decision: reject this speed optimization and leave production reasoning/default
controls unchanged. Do not exclude arithmetic after seeing the regression, loosen
the graders, or describe a faster failed repair as an improvement. Preserve the
candidate branch and complete evidence in `e02/quality32k-checkpoint0-a/`.
Saved user settings and histories were not changed. Remaining discovery tests
use separate candidates without this implementation as a prerequisite.

### E08: generic custom-catalog machinery rejected for current inventory

The actual eager native compositions expose 26 headless and 32 Standard-web
tools with no unknown/custom schemas. A controlled 100-tool custom registry
adds 206691 bytes, establishing a potential future case but no current saving.
Those unknown tools remain eager. Exact search, dynamic registration/removal,
name collisions and native permissions were exercised successfully. The synthetic
fixture tool is excluded from claims about installed capabilities.

Decision: retain current handling and reject adding generic lazy MCP machinery
for this inventory. Reconsider when an actual large custom registry exists.
Private evidence: `qode-efficiency-candidates-2026-11-06/E08-catalog-boundary.json`
and test candidate `ff1ec01`. No production implementation was added.

### E17: existing native parallelism verified; another scheduler rejected

The pinned native scheduler already runs up to ten parallel-safe tools. A
controlled twelve-read/fetch batch peaked at ten in flight and returned results
in model-call order despite reverse completion. Write and bash calls retained
exclusive ordering barriers. Three focused native tests passed, including a
cancellation/resume case with twelve balanced call/result pairs. Two unstarted
calls remained distinct from nine conservative unknown started outcomes. One
controlled interruption-to-cleanup measurement was 0.111 seconds; it is not a
real model-cancellation measurement.

The first localhost fetch fixture was blocked by the stock private-address
policy. The corrected test provider permits only its owned fixture origin;
production network policy remains unchanged. Decision: reject another scheduler
as redundant. Preserve model-selected independent calls and native restrictions.
Evidence: test/docs candidate `fde849c` and private
`qode-efficiency-candidates-2026-11-06/E17-native-parallel-io.json`.

### E11: provider transport capability and initial live comparison

With physical32768 and checkpoints0, three counterbalanced Responses follow-up
pairs returned the correct retained code. Full replay transmitted5550 bytes;
previous_response_id transmitted346. Both modes reported1542 input tokens and
zero cached input. Replay times were10.261/10.612/10.229 seconds; linked times
were10.597/10.712/10.585. Network payload reduction did not reduce prefill or
completed-answer time in this configuration. A checkpoint-enabled comparison
remains before deciding whether additional native stateful integration is useful.
Evidence: `e11/stateful32k-checkpoint0-a/results.json`.

Actual append-only capability probes used the formats emitted by pinned pi-ai.
Ordinary top-level function definitions produced a valid fixture_echo(value=7)
call through both Responses and Chat Completions. Responses additional_tools
items failed HTTP400 with Invalid type for input. Putting tools on a mid-history
Chat Completions system message returned ordinary JSON text and finish_reason
stop, not a native function call. The installed Qwen template references the
global tools array only, with no message.tools or additional_tools rendering.
Therefore append-only tool transport is unsupported for this loaded backend and
template. Do not enable provider capability flags or invent a text-call fallback.
Evidence: `e11/tool-updates32k-zero-a/results.json`; no production protocol change.

With one checkpoint, a first shared-initial comparison revealed an order effect:
the second identical follow-up reused25 more tokens regardless of transport.
That result is retained, not interpreted as a transport gain. A corrected
three-pair trial regenerated the same initial state independently before each
side. Both modes then reported1513 cached tokens of1542 input. Replay times
were1.819/1.790/1.817 seconds; linked times1.787/1.796/1.819. Every code was
correct. The matched result shows no material stateful-transport advantage;
checkpoint reuse supplies the observed gain. Evidence:
`e11/stateful32k-checkpoint1-a/` and `e11/stateful-matched32k-checkpoint1-a/`.

Decision: reject adding native provider-state synchronization for this local
server. Smaller JSON bodies alone do not justify another recovery/state path.
Append-only tool transport remains unsupported by the tested backend/template.
No runtime transport change enters integration. Existing protocol failure and
cancellation tests remain part of final combined verification.

### E12: persistent ACP prototype rejected

A terminal-owned native ACP prototype completed 120/120 controlled turns across
three 20-turn sequences per mode. Follow-up medians changed from 2.341/2.557/2.574
seconds to 0.140/0.171/0.170 seconds. All 60 paired parsed JSON payloads and tool
arrays matched; this does not assert raw byte equality. The retained owner used
224.6-239.0 MiB RSS and closed at conversation exit. Native approval/denial,
settings refresh, interruption/follow-up, private Standard-web coexistence and
full-screen draft/live-output checks passed.

An extended model-switch gate failed: ACP resumes the saved model selection and
resolves its configuration before prompt hooks can refresh the shared model.
Resuming after the previous instance was unloaded therefore fails. The pinned
public resume API accepts sessionId/cwd/mcpServers but provides no initial model
override. Earlier same-owner immediate switching did not expose this failure.
Independent review also identified incomplete pipe draining during a blocked
protocol upload and shutdown. These are unresolved lifecycle limitations.

Decision: reject the production candidate despite its startup savings. Preserve
its private prototype and failure evidence; retain the existing one-shot native
terminal lifecycle. No ACP runtime implementation enters the integration branch.
A future upstream lifecycle supporting authoritative selection before resume
validation would permit reconsideration. Exact source and reproduced failure
are recorded in the candidate report before its cleanup.

### E14: rejected connection-pool candidate

Thirty counterbalanced pairs of read-only `/v1/models` requests measured medians
9.456 ms with new HTTP connections and 8.265 ms with a reused connection. The
server kept connections open. A native inference trial ran concurrently; these
are catalog-request timings under load, not streaming inference timings. The
approximately 1.2 ms difference did not justify a connection pool with new
cancellation ownership. A second 30-pair measurement with the model idle gave
4.180 ms for new connections and 4.233 ms for reuse; median TCP connection setup
was 0.361 ms. The initial advantage did not reproduce. Evidence:
`e14/results.json` and `e14/results-idle.json`.

Decision: reject adding upstream pooling for the present local HTTP server. No
runtime candidate was retained, and no streaming/cancellation/credential path
changed. These measurements concern a small read-only endpoint, not a claim that
all networks or TLS endpoints have negligible connection costs. Existing relay
stream/error/disconnect tests remain part of final integration verification;
there is no new pooling implementation requiring its own failure-path proof.

### E15: tokenizer calibration evidence

Read-only calls to the loaded Q6 model's SDK renderer/tokenizer measured 15
prose/code/JSON/CJK/mixed/tool-output/schema cases, three repeats each. Token
counts were stable. Combined render/count medians ranged from 4.17 to 14.86 ms.
Native estimate divided by rendered SDK tokens was about 1.38 for longer prose,
0.96 for code, 0.74 for JSON, 0.44 for CJK, 0.50 for mixed-script text, and
0.27/0.48/0.62 for 1/6/32 schemas. A global character ratio is not adequate.

These are SDK-rendered default-template counts, not yet an assertion of equality
with every OpenAI wire request or image expansion. No generation, model load or
saved setting change occurred during calibration. Evidence:
`e15/calibration-comparison.json`, `sdk-counts.json`, `native-estimates.json` and
the bounded fixtures. Native immutable-node caching already exists. Exact count
integration and redundant guard measurement are being evaluated independently.

E15's duplicate-measurement subpoint is accepted independently as `d975822`.
The guard reuses its synchronous measurement and refreshes after an awaited
compaction attempt. Independent 40-pair checks at 16/128/1024 retained nodes
measured median guard times of 0.0687/0.2522/1.6266 ms before and
0.0376/0.1162/0.8111 ms after; these are small CPU savings, not inference gains.
The deterministic runtime policy and asynchronous-compaction-growth checks pass.
Native calibration, spill retention and guarded projection tests also pass on
the integration branch. One initial benchmark invocation omitted its required
JSON stdin and failed before measurement; the documented-input rerun produced
`e15/guard-root-pairs.json`. Exact admission remains a separate open subpoint.

### E21: physical-context allocation trial moved forward

After the memory guard stopped E01, an explicit same-model physical-context trial
changed only loaded capacity from 131072 to 32768 tokens. Before it, available
host RAM was approximately 1.58 GiB and free VRAM 0.64 GiB; after it, they were
2.87 GiB and 2.04 GiB. These snapshots include uncontrolled host activity. The SDK
estimated total model/context memory of 13.831 versus 10.950 GB (decimal), but
those estimates are not measured allocation or guaranteed peak requirements.

The first attempt correctly reused the larger loaded model because Qode accepts
capacity at least as large as requested. Its actual-capacity assertion failed;
no allocation changed. The test then explicitly unloaded through the normal
coordinator before loading the smaller allocation. Every reported setting matched
the original except contextLength. Saved model profiles and per-chat preferences
remain unchanged. This is temporary test capacity, not an accepted reduction of
user context limits; long-task retention and compaction costs still need testing.
Evidence: `e21/context-estimates.json`, `load-context32k-a.json` and
`load-context32k-b.json`.

### E23: installed Q6 capability evidence

Read-only parsing of the installed Qwen 3.5 9B Q6_K GGUF found 427 tensors,
32 trunk layers, no next-token prediction layer metadata and no MTP/nextn
tensors. Its bundled same-model MTP candidate is unavailable with these weights.
The matching backend's [Qwen 3.5 loader](https://raw.githubusercontent.com/ggml-org/llama.cpp/b49650adb/src/models/qwen35.cpp)
requires nextn layers and their tensors. SDK 2.0.0 exposes an experimental MTP
switch only for models that support it; a switch cannot supply absent weights.
Evidence: `e23/q6-capability.json` and its bounded metadata reader. Other installed
artifacts and feasible speculative modes remain to be checked before resolving
the full experiment. No weights or load settings changed for this inspection.

The same bounded inspection has now covered all five installed language GGUFs.
All three 9B quantizations lack bundled nextn heads. Both 27B artifacts declare
one nextn prediction layer and contain its tensors, so they have a potential MTP
candidate subject to E22 memory feasibility and actual backend verification.
The backend also declares n-gram speculative modes and the SDK exposes trusted
argument overrides; those modes require a separate capability/test check rather
than assuming all speculation needs another model. Evidence:
`e23/installed-capabilities.json` and the per-artifact metadata reports.

The same-model ngram-simple screen subsequently loaded through trusted static
argument overrides at the GPU0.4/32K/checkpoint1/eight-slot/512-128 control.
Exact SDK verification passed, and a read-only host process probe confirmed
--spec-type ngram-simple. No separate draft model loaded. Native math and repair
both passed the original grades and private file scope, taking 32.013 and
160.120 seconds versus the earlier control's 30.619 and 156.833. Repair used six
requests instead of five. Those ordered results supply no complete-task gain.

The initial math log window contained no draft counter. After the repair, six
timestamped backend counters showed 71 accepted of 93 drafted tokens (76.3%),
across 1052 generated repair tokens. These counters verify active drafting;
acceptance is not an accuracy score or a task-speed guarantee. Minimum free
RAM/VRAM were 7.141/1.991 GiB. Cleanup verified idle, zero queue/reservations and
unchanged saved bytes. Reject ngram-simple adoption from this screen. Conditional
27B MTP was not attempted after its control allocation crossed the RAM guard. Evidence: hardware_trials/gpu04-ngram-load-a,
ngram-task-a-{math,repair}, ngram-task-a-{review,draft-review}.json and
gpu04-ngram-process-flags-a.json. Only selected host flags were recorded.

### E09: deferred web instructions rejected after native discovery stall

Actual Standard-web baseline `7c8d14e` completed the three exact-JSON stages in
22.903, 39.093 and 19.987 seconds, each using one request. Candidate `79a211f`
completed the greeting in 21.044 seconds with 133 fewer input tokens. During
the development-instruction stage it loaded the complete required procedure,
then tried a nonexistent skill and four unreadable or nonexistent paths. Root
stopped the observed stall during its seventh stage request. All subsequent
captured prompts had contained the full procedure, so missing retrieval was not
the cause. This interrupted attempt is not a completed wrong answer or latency
sample. The follow-up and four remaining paired arms were not started.

Decision: reject this candidate. The single greeting saving does not compensate
for failure to complete the required workflow. No production change is retained.
Cleanup verified the same idle model, zero queue/reservations, unchanged saved
configuration and no owned browser/server left. User interfaces were preserved.
See [the web-guidance report](benchmarks/efficiency-web-guidance.md) for exact
settings, controlled checks, limitations and private evidence.

### E10: stable tool order rejected at one checkpoint

Candidate `0456c95` on `exp/efficiency-stable-tool-order` is based on
`7c8d14e`. It reuses the native request header's order for still-admitted tools,
preserving current schemas and appending newly admitted tools. Controlled native
terminal and Standard web checks passed, including discovery, resume, model
switching, eager mode and isolation. No separate order/history store is added.

Read-only SDK rendering/tokenization of four captured discovery transitions
increased their shared prefix from 32 to 639 tokens with identical total counts
and schema sets. Evidence: `e10-ordering/tokenized-prefixes-a.json`. This does
not alone establish cache reuse: the recurrent backend must retain a checkpoint
inside that prefix. The pinned backend source skips ordinary mid-prompt
checkpoints, predicting no reuse for this changed tool preamble before the first
user boundary. The installed engine then confirmed full evaluation of all 6,173
post-discovery tokens for the baseline and both measured candidate requests.
Increasing the shared prefix did not reach a reusable recurrent checkpoint.

The capped prefill diagnostic completed six of twelve planned requests. Its one
complete paired transition took 41.0755 s baseline and 40.1438 s candidate; the
next unpaired candidate took 41.8751 s. Identical before-request reuse evaluated
only four tokens in 0.3606 s, demonstrating that actual reusable state behaves
very differently. The three post-discovery requests all evaluated 6,173 tokens.
These deliberately one-token outputs are not quality or completed-task evidence.

The predeclared 3 GiB guard stopped before request seven after available RAM
fell to 2.78 GiB. No in-flight request was interrupted. Subsequent SDK checks
verified idle, queue zero and no reservations. Evidence is in
e10-ordering/cache-checkpoint1-a/review.json, including metadata recovered from
the rotated backend log. The partial matrix does not establish a statistical
latency difference. The observed checkpoint mechanism supplies no retained-work
benefit, so 0456c95 remains outside integration. Reconsider only if the backend
can reuse state inside the changed preamble; do not rewrite native history to
manufacture that condition.

### E15: exact-admission prototype remains isolated

Candidate `6728f82` on `exp/efficiency-exact-admission`, based on `e9ebd91`, adds a
private authenticated SDK counter and a final-payload admission experiment.
Its adapter changes apply only to an isolated copy of the pinned native adapter;
the installed runtime is unchanged. Unknown templates/fields, unsupported image
projection, absent hooks and output clamping explicitly retain native admission.
The candidate never rewrites the output cap or request payload to make it fit.

Controlled tests cover exact-fit admission, pre-HTTP overflow rejection, native
compaction/rebuild/recount, unchanged tools/history, Standard web forwarding,
missing-hook fallback and pending native approval/denial. These are simulated
counts, not proof of real SDK overhead or live boundary quality.
Earlier read-only projection matched all 29 checked captured requests, including
reasoning history, through approximately 6,600 input tokens. Larger contexts and
the later full capture corpus remain separate validation work.

Resume review added cancellation checks after every awaited SDK boundary, a real
stdio-service test with a controlled SDK, invalid-authentication coverage and a
long tool-trace regression. It removed the prototype's excessive retained-tail
rule, allowing native pruning and balanced compaction within a long turn. Native
headroom remains an integer. The ten-test installed-runtime suite passed without
skips, including Standard web and approval denial; two affected compaction checks
passed again after the final headroom adjustment. Default discovery passed 396
tests with 97 explicit skips, and model-service/projection checks passed.

The first long-trace assertion expected a summary even though native pruning had
already reduced the surface. The corrected fixture verifies reduced serialized
size, the pruning marker, latest evidence and balanced tool pairs. That failed
assertion remains in private evidence. No live quality grader changed. The live
counter result below supplies the captured-corpus and route-overhead checks.
Native live boundary/compaction comparisons remain open.

### E06/E07: action guidance retained; empty-loader filtering and ranking not retained

The fixed discovery baseline and action-guidance candidate bc65425 ran the
predeclared alternating-order matrix at physical 32K, one checkpoint, GPU 0.3,
eight slots, unified KV, logical 16K, output 2048 and default reasoning. Both
arms completed three local-evidence trials in two calls each. All six failed
the original strict JSON requirement because of Markdown fences. Baseline
times were 40.21/44.75/46.31 s; candidate 46.09/48.63/44.42 s.

All six single-file repairs passed independent assertions. Baseline took
256.36/296.72/217.07 s with 7/10/7 calls; candidate 189.76/243.60/234.75 s with
7/9/8 calls. The next baseline read/edit/test case performed twelve successive
web searches instead of making the local edit, then compacted. Root explicitly
cancelled its sixteenth request at 501.12 s. Exit 130, partial usage and the
unconfirmed final stream remain cancellation evidence, not completed latency
or a missing-token quality failure. Subsequent SDK checks verified idle, zero
queued requests and no reservations. No planned successor trial ran.

Private evidence: discovery_trials/guidance32k-checkpoint1-a. Some controlled
CPU/native checks ran alongside this exploratory matrix; small timing differences
need quiet confirmation. At that checkpoint the guidance remained unaccepted. Its faster
repair median cannot establish a benefit across the unfinished task suite.

The subsequent quiet six-turn read/edit/test block completed all three guidance
candidates correctly. Two baselines passed and one stopped at the native repeated
retrieval guard. Complete passing pairs saved 6.049/14.264 s (3.9%/9.0%). Retain
the two sentences as a modest prompt clarification after thirteen native
discovery checks, a policy check, actual Standard-web coverage and default
verification passed. Isolated source a3dad65 and composition checks a4578de are
integrated; the larger E24 gate remains. The original stopped baseline is not
part of a speed ratio, and the earlier noisy timings are not pooled.

E07 is now rejected for this measured workload. A controlled capture supplied
the 25-tool search inventory. Replaying seventeen executed searches, with four
distinct queries, reproduced every original native result; b67ca22's ranking
also returned identical results throughout. Its curated recall improvement
(validation 22/25 versus 13/25) does not establish faster real tasks, and that
validation corpus was consulted during development. No BM25 runtime was added.
See [the discovery report](benchmarks/efficiency-discovery.md) for full data and
limitations. Empty-skill filtering was isolated as 3e3f955 versus 92ff703;
the combined b67ca22 branch must not be mistaken for that single change.

The isolated twelve-turn matrix stopped after seven attempted turns under
discovery_trials/empty-skills32k-checkpoint1-{a,b,c,d}. Removing the empty loader
reduced first repair input from 1395 to 1304 tokens. Its three repair candidates
passed in 245.486/287.293/240.722 s with eight/ten/nine requests, but still
repeated reads.
The first and third repair baselines stalled and were explicitly stopped at
285.356/240.110 s (nine/eleven requests). The second baseline reached the RAM
guard at 185.051 s and six requests, with 2.243 GiB free. These are incomplete
attempts, not latency pairs or model quality failures. Every stop was followed
by exact idle-instance, queue, reservation and saved-configuration checks;
continuations started the next planned arm without retrying a stopped arm.
The first read/edit/test candidate then reached the native retrieval-loop guard
at 192.669 s and nine requests. It had read both supplied files, but made seven
web searches without editing or running tests. Root did not start the remaining
five planned arms. No complete passing latency pair exists. Do not retain the
filter: schema reduction alone does not meet the task-efficiency gate, and the
candidate still stalled on the requested workflow. This partial screen does not
estimate a reliable speed difference or prove the filter can never help.
The user freed RAM near trial seven; its fresh snapshot was 6.688 GiB RAM and
2.591 GiB VRAM. This host-condition change is retained in the evidence. Final
cleanup again verified the same idle instance, no queued work/reservations and
unchanged saved bytes. All seven first-request schemas matched the intended
arms. See [the discovery report](benchmarks/efficiency-discovery.md), private
empty-skills32k-checkpoint1-review.json and empty-skills-decision.json.

### E15: live counter accuracy and route overhead

The isolated 6728f82 counter used an authenticated private route and copied SDK
adapter against the already loaded model, without generation or configuration
changes. Fifty-one captured wire requests supplied independent server usage;
three further shortest/longest pairs measured repeat overhead. All 56 supported
counts matched server input usage exactly. One unsupported request used the
explicit fallback. Cold route time was 171.8 ms; warm median 75.8 ms, range
53.1-134.5 ms. These include Python HTTP, coordination and SDK overhead, so the
earlier standalone SDK timings are not the cost of production admission.

Evidence: e15/counter-live-a/result.json. Final SDK processing was idle with no
queue or reservations and saved configuration hashes were unchanged. This
validates the supported projection and measures cost. It does not establish
better live compaction timing or retained-state quality; those gates remain.

### E15/E20: estimated-admission retention control interrupted after compaction

The first real sixteen-K logical-budget control used immutable `6728f82` with
its exact counter disabled, default reasoning and unchanged thirty-two-K
physical settings. Six native turns completed with exact ACK answers. Turns
one/two/four/six took 46.243/40.150/39.770/35.798 seconds. Compaction added a
summary request on turns three and five, which took 166.467 and 150.199 seconds.

After a third summary on turn seven, the model read the fixture ledger,
discovered test tools and repeatedly searched/listed the workspace during an
acknowledgement-only turn. The ACK instruction remained in the captured
requests. Root interrupted the observed detour after eight requests in that
turn. Native exit was 130, worker exit 1, with no forced cleanup. The case had
started sixteen provider requests, including three summaries, before stopping.
Its 815.961-second elapsed duration is incomplete and must not enter a
completed-task latency comparison. Turns eight and nine were not started; no
final retention grade exists, so cancellation does not establish lost facts.

Cleanup verified the same instance idle, zero queued work/reservations and
unchanged saved configuration. Evidence: e15/retention16k-estimate-r1 and
e15/retention16k-estimate-review.json. The fresh exact-counting arm is active
under e15/retention16k-exact-r1. No counting or context policy is accepted from
this interrupted control. Native compaction still owns history replacement.

The exact-counting arm also stopped before final retention, this time because
the host RAM guard fired on turn six. Free RAM fell from 3.914 GiB initially to
1.693 GiB at the triggering sample; minimum observed free VRAM was 2.477 GiB.
This is a resource cancellation, not an accuracy failure or proof that the
counter caused the host-memory drop. Five native turns completed with exact ACK.
Native cancellation exited 130, worker exit was 1, and no forced cleanup was
required. Cleanup verified unchanged idle state and saved bytes; free RAM had
recovered to 2.539 GiB.

Seven count operations took 531.1 ms total (62.7 ms median). All five completed
agent requests exactly matched their backend prompt-token counts. At turn three,
13046 counted tokens stayed below the 13107-token threshold, so the candidate
completed in 52.248 seconds without the control's summary. It compacted turn
four instead, which took 171.108 seconds. This establishes changed admission
timing, not a complete-conversation speedup or preserved final facts. Neither
partial arm supplies a completed latency pair. Exact admission remains
unaccepted pending a feasible paired retention run; no installed runtime or
production launch was changed. Evidence: e15/retention16k-exact-r1 and
e15/retention16k-exact-review.json, generated by the read-only review_retention.py.

### E15/E20: separate provider estimate silently clamps a fitting 32K request

The fresh GPU-0.4, physical/logical-32K estimated control completed four ACK
turns, then stopped on turn five after HTTP 200 with finish_reason=length. The
configured output cap was 2048, but the forwarded request contained max_tokens=1.
Measured input was 20805 tokens; the native meter reported 25423, below Qode's
26214.4-token compaction threshold. The installed Pi 1.5.0 simple-options layer
independently estimates context at roughly 3.5 characters/token and reserves
4096 tokens before clamping output. Its estimate exhausted this allowance.
The backend reported no KV truncation; minimum free RAM was 4.290 GiB. This
is a request-admission failure, not a model retention or memory-capacity result.

Elapsed time was 169.842 seconds, with five confirmed requests and no summaries.
Turns one through four took 40.873/32.925/33.925/35.560 seconds. Turn five took
26.069 seconds and generated one token. No final ten-field grade exists, so this
is not a completed-task latency sample. Cleanup confirmed the same idle instance,
zero queued requests/reservations and unchanged saved configuration. Evidence:
e15/retention32k-gpu04-estimate-r1 and its read-only review JSON.

The old exact candidate deliberately falls back on changed output caps and would
not fix this case. Its planned matching arm was not started. A new isolated
efficiency-counting-cap candidate counts a proposed restoration only when the
provider reduced the known per-chat cap. It mutates the wire only after supported
exact counting, identity/capacity checks, cancellation checks and full admission;
unsupported projections and unexpected option changes retain native fallback.
A controlled native reproduction failed on the old code and passed on the
candidate, committed as 7738bfe. Sixteen affected native/counter checks passed,
with one optional web skip in that run. Both separately invoked Standard-web
checks then passed, including the same long-input cap boundary. Default discovery
passed 299 with 99 optional skips; model service, compilation, Bash and whitespace
checks passed. The first long-input UI driver timed out while simulating nearly
100000 individual keystrokes. The revised driver uses one native text-insertion
operation. The failed driver attempts remain evidence and do not count as model
trials. The predeclared revised live arm is e15/retention32k-cap-exact-r1; its
original final grade and count-versus-usage checks remain required.

The 7738bfe live arm completed six exact ACK turns and restored the full output
allowance at the previously failing fifth turn. All six counted agent requests
matched backend input usage, from 5252 through 24654 tokens. Seven counts cost
584.976 ms total, median 75.537 ms. It then failed at turn seven: the native
summary request also received max_tokens=1. That request contained 21195 actual
input tokens and ended with finish_reason=length, without usable summary text.
The first candidate deliberately excluded summary requests, so this separate
dispatch path still used Pi's estimate clamp. The native surface was not replaced
by an empty summary. Elapsed time was 364.849 seconds, including 130.251 seconds
on the failed summary turn. This remains an incomplete retention result, not a
completed-task speedup. No automatic next turn or retry ran.

Cleanup confirmed idle, zero queue/reservations and unchanged saved bytes.
Evidence: e15/retention32k-cap-exact-r1 and retention32k-cap-exact-review.json.
A follow-up isolated branch, exp/efficiency-counting-summary, extends exact
admission to native summaries using their own bounded output allowance. It never
starts recursive compaction while admitting a summary. Unsupported or missing
chat snapshots retain explicit native fallback. Its unit boundary failed before
the change and passed after it. The candidate is committed as 3ed792a. Native
headless and four-turn Standard-web checks each verified one summary, its full
allowance and a rebuilt conversation. The native fixture initially retained its
entire oversized first message because later history did not reach the minimum
retained-tail budget; adding enough later synthetic history exercised a valid
summary region. The live fixture and native retention policy remain unchanged.
The normal relay adds default temperature after summary counting; private
observations now retain a separately labelled hash excluding that sampling field.

All twenty unique affected native/counter checks passed across the main run and
the corrected focused summary checks. Default discovery passed 299 tests with
101 optional skips when run serially. An earlier concurrent run hit the existing
setup-terminal cancellation timeout; preserve both logs. Model-service behavior,
compilation, Bash and whitespace checks passed. The fresh revised live arm is
e15/retention32k-summary-exact-r1, predeclared in retention32k-summary-plan.json.
No E15 production code or installed-runtime mutation is accepted yet.

That first summary-aware live attempt was resource-cancelled during turn one.
Free host RAM fell from 3.419 to 1.753 GiB; elapsed time was 43.589 seconds,
with no completed answer or final retention grade. Owner cleanup required no
forced stop, left no workers, and SDK reconciliation confirmed idle/zero queue/
reservations. Do not classify missing cancelled usage as a counting failure.

Investigation found an owned Chrome from the earlier timed-out individual-key
fixture. It was terminated and its executable/profile identity checked again
to confirm absence. Chromium can rewrite argv as one string; a simple NUL-list
membership check had missed it. The test driver now sends SIGTERM first so
Puppeteer's handler can close detached Chrome before a bounded forced stop of
the private driver group. Three checks passed, including a real detached Chrome
timeout and an inherited descendant holding a listener; normal native web
forwarding also passed. This test-only cleanup is retained independently of E15.

The first same-setting refresh unloaded successfully, then stopped at a
conservative total-memory warning. After browser cleanup, a new explicit
absent-model preflight had no warnings. Load gpu04-screen-baseline-load-b matched
all original control fields, retained saved bytes and reported 5.642 GiB free RAM
and 1.959 GiB free VRAM. A separately declared fresh allocation block is now
e15/retention32k-summary-fresh-r2, using 09eea2a with unchanged 3ed792a admission
code and the original nine-turn fixture. Both earlier stopped blocks remain
separate evidence; no automatic generation retry was introduced.

The fresh block completed all nine turns in 642.122 seconds, with ten provider
requests and one native summary. All eight ACK turns passed exactly. All ten
dispatched requests matched exact counts, including the 21195-token summary;
the counter also priced the replaced pre-compaction request. Eleven counts cost
907.439 ms total, median 75.154 ms. The summary generated 830 tokens, including
395 reasoning tokens, with normal stop. Its turn, including the rebuilt agent
request, took 324.260 seconds. No resource interruption or forced cleanup
occurred; minimum free RAM/VRAM were 5.246/1.918 GiB.

The final answer failed the unchanged strict JSON grade because of fences. Its
separate field diagnostic matched seven of ten values: citation, representation
spelling and test-state value differed. It preserved migration_authorized=false.
Do not relabel the diagnostic as a passing result or attribute all differences
to compaction without a completed passing control. This is a completed failing
task, not a completed passing latency sample. Cleanup confirmed idle, zero
queue/reservations, unchanged saved bytes and 5.844 GiB free host RAM.

Decision: reject exact-admission adoption under the declared complete-task gate.
The isolated candidates establish accurate supported-template counts and repair
the observed output-clamp mechanism, but they do not establish a passing paired
retention/latency benefit. Preserve 6728f82, 7738bfe, 3ed792a/09eea2a and the
private evidence; do not merge their runtime changes. The provider's independent
estimate clamp remains a documented production limitation. E15's independent
synchronous measurement reuse remains accepted. E20's later 64K control is
separate from this rejected policy candidate; its closing decision appears below.
Evidence: e15/retention32k-summary-fresh-r2 and its read-only review JSON.

### E21-E23: hardware runner preparation

The private `hardware_trials/` runner now has eight passing offline lifecycle
checks and five controlled-provider probe checks. These cover unload-before-load,
reviewed warnings, restoration from verified absence, unknown outcomes, resource
cancellation, model-specific template isolation, exact same-model verification,
actual HTTP completion and strict tool/output grading. A failed initial fixture
omitted the fake processing-state API; its corrected run passed and both logs
are retained. No hardware variant was executed during this preparation.

The probe pins stable model identity/configuration while ignoring `lastUsedTime`,
which legitimately changes after a request. It uses normal coordination and
explicit memory cancellation, with no generation deadline or retry. The short
non-thinking prefill case is a diagnostic only; arithmetic, extraction and tool
shape retain default reasoning. Live measurements and quality gates remain
required before accepting any hardware settings.

### E16: contaminated first live baseline, fixture isolation corrected

The first combined-report baseline used the pinned 7c8d14e source and unchanged
field grader, with physical 32K, checkpoint one, GPU 0.3 and logical 16K. The
native report was present and retrievable. A full read was pruned in the middle,
removing the release-code evidence. Subsequent shell grep calls contained
malformed quoting, then the model searched outside the report/workspace and read
unrelated experimental evidence. Root cancelled the eleventh request at 416.73 s;
native exit was 130. SDK cleanup confirmed idle, queue zero and no reservations.
No candidate turn ran. This contaminated, incomplete attempt supplies neither
a completed-task baseline nor a quality/latency advantage for the candidate.
Evidence: e16/live/preview32k-checkpoint1-a/review.json.

A new scoped-report-v2 fixture states that the report alone supplies evidence.
Its private native guard allows fixture_report, capability discovery, and read/
grep in the synthetic workspace and its private temporary report storage. It
denies other tools or paths before execution and records the denial as a grade
failure. This fixture applies equally to both arms and never changes production
permissions or grants access. Actual native tests verified both preview variants,
private spill storage, successful in-scope reading and blocked outside evidence.
The original five field values and format contract are unchanged. Three
controlled tests passed; live v2 trials remain required and must not be compared
against the cancelled unscoped timing. The controller now samples memory during
turns and stops its owned worker at 2.25 GiB RAM or 0.5 GiB VRAM.

The scoped live comparison is now closed without retaining candidate 76f93de.
At GPU 0.4, with the other physical settings unchanged, its two completed turns
took 222.306 and 258.870 seconds, five requests each. Both included all five
correct fields inside JSON but violated the original no-surrounding-prose
contract. The second also attempted a prohibited web_fetch of the private report;
the fixture guard denied execution. The first baseline completed in 649.508
seconds with eleven requests but missed the release code and required citation.
The second baseline stopped at the RAM guard after 18.447 seconds; that is an
incomplete resource cancellation, not a completed wrong answer. Pair three did
not start. There is no passing completed latency pair. Inline evidence coverage
improved, but does not justify accepting a candidate that failed the original
task contract. See [the preview report](benchmarks/tool-preview-experiments.md)
and private e16/live/scoped32k-gpu04-a. Cleanup verified the same idle instance,
zero queue/reservations and unchanged saved configuration. Free RAM was 1.644
GiB at final cleanup; no further inference started under that reserve.

### E21: initial GPU-offload prefill sweep, quality acceptance open

Q6 was explicitly unloaded before each GPU 0.4/0.5 load. Fresh preflight produced
no warnings; exact same-model verification confirmed only GPU ratio changed from
the 32K/checkpoint-one control. Eight slots, unified KV, flash attention, q8_0 KV,
evaluation/physical batches 512/128 and the native template stayed fixed. Saved
configuration hashes stayed unchanged. An earlier 0.4 command supplied an
instance identifier where the private runner requires a download key; it failed
before any unload or load. The corrected operation used a fresh evidence path.

Each ratio ran the same 3,494-input-token PREFILL_OK diagnostic three times with
non-thinking and a 32-token output cap. All nine answers completed correctly
with five output tokens. Initial cold elapsed times at GPU 0.3/0.4/0.5 were
24.147/20.533/16.111 s; warm pairs were 0.871/0.970, 0.827/0.919 and 0.770/0.831 s.
Backend metadata confirmed 3,494 evaluated tokens cold and four warm for each
ratio. These are first ordered loads, not three paired cold-load repetitions.

Minimum observed free VRAM was 2.063/1.507/0.724 GiB. Host RAM minima were
3.402/5.105/5.191 GiB, but reloads and unrelated host activity prevent attributing
those differences to offload alone. GPU 0.5's roughly 33% initial cold improvement
is provisional; its smaller VRAM reserve, default-reasoning quality, concurrency
and larger physical contexts still need checks. None of these temporary ratios
has been saved as a new user default. Evidence: hardware_trials/baseline03-prefill-a,
gpu04-prefill-a, gpu05-prefill-a, gpu04-load-a/b and gpu05-load-a.

E03's fixed three-pair 0.1/0.0 temperature matrix ran at GPU 0.5, with
default reasoning and unchanged output cap 2048. Arithmetic, multi-step math and
strict extraction use the independent original graders. The tested hardware
observer owns coordination, model/configuration pinning, continuous memory
sampling and cleanup. No generation deadline or retry is added. This matrix
also supplies default-reasoning cases for the later matched offload comparison;
it cannot itself establish an offload advantage without that control.

### E21: GPU-0.4 follow-up after host memory pressure

After the E15 resource stop, normal exclusive coordination unloaded the same Q6
instance and loaded GPU ratio 0.4 with physical context 32768, one checkpoint,
eight slots, unified Q8 KV and batches 512/128 unchanged. Preflight passed
without warnings. Exact configuration verification passed and saved bytes
remained unchanged. Initial idle free RAM/VRAM were 4.399/1.959 GiB; the reload
and other host activity also affect the difference from the earlier snapshot.

Three deliberately different early-prefix requests and their exact repeats
all passed. Cold client times were 20.724/19.816/20.724 seconds; corresponding
replays took 0.831/0.819/0.871 seconds. Backend timing windows reported 3499
evaluated input tokens for each cold request and four for each replay, confirming
the intended cache distinction. These are bounded non-thinking prefill probes,
not a complete-task quality suite or an accepted offload default. Windows
backend timing and WSL client timing retain their separate clock domains.
Cleanup verified idle, zero reservations and unchanged saved configuration.
Evidence: hardware_trials/gpu04-memory-followup-load-a and
hardware_trials/gpu04-memory-followup-prefill-a. The subsequent software pairs
pin this same temporary physical configuration in both arms.

The subsequent batch screen found no benefit from evaluation batches 256/1024
or physical batch 64. Physical batches 256 and 512 reduced the distinct-input
median from 21.230 seconds to 11.981 and 7.237 seconds, respectively. All 36
short diagnostic requests passed and matched their request hashes across blocks.
This is an ordered non-thinking serving screen, not complete-task acceptance.
Default-reasoning quality, paired native tasks and larger-context/concurrency
memory gates remain. No defaults were saved. See
[the hardware report](benchmarks/efficiency-hardware.md).

F16, Q4 and CPU-resident Q8 cache each passed six short probes but showed no
latency improvement over Q8 GPU cache. Retain the latter for further controls.
A matched F16 flash-off load crossed the VRAM reserve at 0.474 GiB and was
cancelled before inference. Cleanup confirmed no loaded model or reservation,
with saved bytes unchanged. This is a guarded cancellation, not an observed OOM.

### E03: completed direct sampling screen, native acceptance still open

At GPU 0.5 and the unchanged 32K/checkpoint-one load, all eighteen direct quality
requests passed their original strict graders. Three paired repetitions per
fixture compared temperatures 0.1 and 0.0; reasoning stayed at its native default
and output allowance stayed 2048. Elapsed seconds in execution-paired order:

| Fixture | Temperature 0.1 | Temperature 0.0 |
| --- | --- | --- |
| 47 x 83 | 60.540, 51.493, 62.724 | 62.598, 62.680, 62.407 |
| Tank-volume multi-step math | 70.017, 117.609, 50.773 | 49.569, 49.617, 49.484 |
| Active-ID strict JSON extraction | 81.348, 66.769, 60.999 | 60.813, 59.109, 61.197 |

The temperature-zero side took 517.474 s in total versus 622.274 s, a 16.8%
reduction across these equally repeated tasks. Its arithmetic was slower; the
math improvement was much larger than extraction's. Three repetitions and one
problem per category do not establish a tail percentile or universal quality.
All three zero-temperature runs in each category generated identical counts:
621 arithmetic, 493 math and 602 extraction output tokens. Temperature 0.1 used
505-1169 tokens across the suite. A blanket 1024-token cap would not accommodate
the longest observed successful answer; preserve the existing 2048 allowance.

All six subsequent direct tool-call checks also passed: one fixture_echo call,
integer value 7, correct function-call finish and no actual tool execution.
Temperature 0.1 took 9.90/7.70/8.90 s; zero took 7.60/7.70/7.66 s. These exercise
wire shape, not a completed native coding task or permission approval.

Generation dominated the short direct tasks. The first arithmetic request had
36 input tokens, reached its first event after about 1.21 s, then first visible
text near 60.09 s; 614 of 621 output tokens were reasoning. Extraction had 71
input tokens and 804 of 815 output tokens were reasoning. Provider token counts
and client timings are distinct from backend timing values. The earlier native
extraction fixture had a much larger prompt but fewer output tokens and added
JSON fences. Different instructions/tools/context and load settings prevent
attributing that difference to any single cause. Removing prompt text alone
does not establish a faster complete answer.

Evidence: e03/gpu05-sampling-a and e03/gpu05-tool-shape-a. SDK cleanup was idle,
reservations empty and configuration hashes unchanged after each request. The
zero-temperature setting remains a candidate for native/combined verification;
no user default changed. The matched GPU-0.3 control and native task behavior
are still required before accepting an offload or general sampling change.

### E21/E03: completed GPU-0.3 control and native sampling gate

The reviewed return load gpu03-return-load-c verified the same Q6/32K/one-checkpoint
configuration at GPU 0.3, with eight slots, unified KV and unchanged saved bytes.
The first return attempt had stopped after verified unload at a conservative RAM
warning; the second failed a clean-checkout precondition without mutation. The
third explicitly reviewed that warning and used the fixed baseline checkout.

All twelve requests in hardware_trials/gpu03-control-a completed correctly: three
prefill probes and three repetitions each of arithmetic, multi-step math and strict
JSON extraction. Cold prefill took 25.201 s; identical replays took 0.929/1.221 s.
The nine quality requests took 650.153 s and generated 5,000 output tokens. Their
minimum sampled free memory was within the guards; across the entire control,
RAM stayed at or above 5.168 GiB and VRAM at or above 1.896 GiB. Every request
finished with verified idle/empty reservations and unchanged saved configuration.

The corresponding temperature-0.1 cases in the earlier GPU-0.5 sampling block took
622.274 s and generated 6,242 tokens. Backend decode throughput, computed from
backend token counts and its own clock, was 7.532 versus 9.811 tokens/s. Thus the
observed throughput increased about 30%, while summed task time decreased only
4.3%. Stochastic output lengths, ordered load blocks and temperature interleaving
in the 0.5 run prevent treating this as a counterbalanced offload acceptance test.
The 0.5 block reached 0.555 GiB free VRAM. No offload default changed. Source data
and the calculation are in hardware_trials/gpu03-control-a/comparison-review.json.

E03's next gate is native-gpu03-sampling-a: three AB/BA pairs on each of
repair_bounds and read_edit_shell, with identical baseline revision and only
per-chat temperature changed between 0.1 and 0.0. The original hidden assertions,
required test-execution evidence and 2048 output allowance remain unchanged.
Its private controller now monitors RAM/VRAM continuously and uses normal owned
worker cancellation and SDK cleanup. Four controlled monitor tests cover normal
completion, resource stop, interruption and failed telemetry. This is private
experiment infrastructure, not a production generation deadline or permission
change. The matrix is running; do not infer acceptance from its launch.

### E03: publisher sampling guidance and observed backend defaults

A read-only SDK 2.0.0 getBasePredictionConfig call on the loaded Q6 instance
reported temperature 0.1, topKSampling 40, repeatPenalty 1.1, disabled presence
penalty, minPSampling 0.05, topPSampling 0.95 and unlimited base output length.
These are base settings; the captured HTTP requests separately override
max_tokens to 2048 and temperature to the trial value. The SDK snapshot does not
prove every HTTP-side sampler mapping or describe all internal server defaults.
No model load, inference, saved configuration edit or profile mutation occurred.

The publisher's [Qwen3.5-9B model card](https://huggingface.co/Qwen/Qwen3.5-9B/blob/c202236235762e1c871ad0ccb60c8ee5ba337b9a/README.md)
recommends a coding-thinking combination of temperature 0.6, top_p 0.95,
top_k 20, min_p 0, presence penalty 0 and repetition penalty 1. This supplies
another test hypothesis, not evidence that it improves Qode or that temperature
zero is generally safe. A subsequent 0.6-versus-0.1 temperature-only screen is
recorded separately from the already-running fixed 0.1/0.0 matrix. It would not
constitute a test of the full publisher sampler combination. Additional sampler
experiments require verified provider support and separately controlled changes.

Evidence: e03/base-prediction-gpu03-a.json, the explicit read-only
base_prediction.py helper, and e03/official-sampling-source.json. The archived
model card records upstream revision c202236235762e1c871ad0ccb60c8ee5ba337b9a
and its full-file hash. This research changed no active trial parameters.

### E03: temperature-zero adoption rejected after native stall

The native-gpu03-sampling-a repair_bounds screen completed five graded turns.
All three temperature-0.1 controls passed, taking 265.025, 218.292 and 269.165 s
with 11, 8 and 10 model requests. The first two zero-temperature candidates also
passed, taking 163.201 and 303.482 s with 7 and 8 requests. The first pair favored
zero; the second favored 0.1. Those complete pairs establish no consistent gain.

The third zero-temperature turn entered eight irrelevant web searches after
repeated reads of its two-line fixture and made no edit. Root explicitly
interrupted the observed stall at 244.586 s and eleven model requests. Native
exit was 130; the private worker returned 1 because its completion check rejected
the interrupted turn. Normal cancellation needed no forced cleanup. SDK state
then verified the same instance idle, queue zero, no inference reservations and
the original saved-configuration hash. Neither the unfinished file's failing
assertions nor missing final-stream usage is recorded as a completed wrong answer.
Its elapsed time is not included in successful-task latency comparisons.

Decision: reject adopting temperature zero from this screen. Direct checks had
passed, but the native task-time gain was inconsistent and the stalled third
candidate did not establish usable completion. Six planned read/edit/test turns
were not started after the interruption. No setting or production implementation
changed. Evidence: e03/native-gpu03-sampling-a/review.json, root-stop.json and
root-cleanup.json, alongside all original traces. E03's separately recorded
publisher-temperature hypothesis remains open.

The prepared follow-up under sampling_native compares only temperature 0.1
versus 0.6, with the accepted Coding catalog selected in both arms. Both point
to the same immutable a19d9c8 checkout, use the same 16384 logical context and
2048 output allowance, and retain the original repair/assertion and actual
test-execution graders. This isolates sampling from the General catalog's
observed discovery detours. Its predeclared plan has three AB/BA pairs each for
repair_bounds and read_edit_shell. The native matrix has now completed. This is
not a test of the publisher's entire sampler combination and changes no saved
configuration. Explicit reviewed continuation reuses the catalog controller's
signature check; it never retries an earlier interrupted trial automatically.

The completed temperature-0.6 Coding screen passed all twelve native turns.
Across six pairs, 0.6 was faster four times and slower twice; both arms used
25 requests. Total time was 645.485 s at 0.1 and 604.510 s at 0.6, a 6.3%
reduction. All six read/edit/test turns executed the real tests and preserved
file scope. No resource guard stopped a turn; final cleanup verified unchanged
settings, idle/zero queue and no reservations. The backend log rotated, so
missing old-path timing rows are unavailable, while relay timing/usage survived.
See [the sampling report](benchmarks/efficiency-sampling.md) for every pair and
limitations. This small, mixed gain does not yet justify a default change.
The frozen direct gate subsequently passed all eighteen arithmetic, multi-step
math and extraction requests and all six tool-call declarations. The latter
also passed the predeclared no-ordinary-answer-text contract. Total quality time
fell from 707.248 to 622.425 s (12.0%), but the per-task changes were 6.1% faster
arithmetic, 11.5% slower multi-step math and 35.1% faster extraction. Both
matrices ended idle with unchanged saved configuration. Evidence and per-task
results are in the sampling report and e03/publisher-temperature-{quality,tools}-a.
Decision: retain 0.1 and the existing output allowance; reject an automatic 0.6
replacement in this pass. The modest native gain and task-dependent direct
results do not establish a broad benefit. No accuracy failure was observed in
this 0.6 screen, and the existing per-chat control already supports an explicit
choice. No untested publisher sampler combination is adopted.

Root next started catalog_trials/coding32k-checkpoint1-a, the original E05
AB/BA comparison with editing/shell tools explicitly available at the first
request. It retains temperature 0.1 and the same loaded configuration. This
addresses the observed discovery detours without adopting the rejected sampler.

### E05: baseline stall and reviewed continuation

The first coding32k-checkpoint1-a baseline, at the unchanged temperature 0.1,
also entered a web-search loop instead of editing its local two-line fixture.
Root stopped it after ten web calls and sixteen provider requests, at 412.953 s.
Native exit was 130, normal cleanup needed no forced termination, and SDK state
verified the same instance idle with zero queue/reservations and unchanged saved
configuration. This confirms the observed stall is not exclusive to temperature
zero. The incomplete baseline supplies no completed-task latency result.

After inspecting its traces and cleanup, root explicitly continued the next
distinct planned arm under coding32k-checkpoint1-b. The private controller now
supports an explicit start index, preserves the original full plan and skipped
prefix, and requires the reviewed model signature when resuming execution later
in that plan. The next arm is 002-repair_bounds-r1-coding; the interrupted
baseline is not retried. The remaining original order and graders are unchanged.
Its offline plan check verified that only the completed/interrupted prefix is
skipped. Any later unverified outcome still stops execution for root review.

Evidence: catalog_trials/coding32k-checkpoint1-a/root-stop.json,
root-cleanup.json and continuation-signature.json; coding32k-checkpoint1-b records
the continuation's original plan, selected start, source hashes and results.
No E05 acceptance decision or production catalog change had been made at that
checkpoint. The completed comparison below supersedes that status.

### E05: explicit Coding catalog accepted

The twelve-turn plan finished with all six Coding tasks passing, three baseline
tasks passing, two baseline stalls explicitly interrupted and one baseline
stopped by the existing retrieval-loop guard. The three fully completed pairs
showed 67.8%, 58.8% and 40.3% shorter task times. Cancelled/stopped durations were
excluded from those speedups. Coding initially sends fifteen tools instead of
six, but avoids several discovery and correction rounds. Independent repair
assertions, actual test execution and test-file preservation established the
successful outcomes.

Retain the explicit per-chat Coding choice from a19d9c8; General remains the
default. Actual native terminal and Standard-web checks passed, including
next-turn adoption, saved selections, drafts, history, isolation and native
denial/one-time grant scope. Forty-two affected checks passed without skips;
default discovery found 384 tests: 294 passed and 90 were explicitly skipped.
Full measurements, limitations, commits and evidence are in
[the Coding catalog report](benchmarks/efficiency-catalog.md). E24 still gates
the final combined release, dev merge and push.

### E04: compact file/shell bundles rejected

The original twelve-turn plan compared 7c8d14e against 00a9602 under unchanged
model settings. Eleven turns started and eight completed before root stopped
the experiment. The two fully passing pairs showed a 16.7% repair improvement
and an 88.5% read/edit/test regression. Another completed candidate left an
unauthorized test_result.txt, violating the existing instruction to modify only
calc.py. It later ran the actual test, but the extra artifact fails instruction
adherence. The original grader reported a pass because it did not check extra
files; raw grades remain unchanged and the supplementary audit records this gap.

Future private trials include a pinned independent file-scope check, verified
with six offline cases. The same audit found no extra authored files in any
completed E05 read/edit/test workspace, preserving its accepted outcomes.
The already-started eleventh turn was interrupted after rejection; the final
baseline was not started. That interruption and two earlier stalled baselines
are cancellation outcomes, excluded from completed-task timing comparisons.
All cleanup checks verified the same idle model, queue zero, no reservations
and unchanged saved configuration. No attempt was retried.

Decision: reject the compact bundle implementation; it was never integrated.
The full table, original grader limitation, memory observations and evidence
paths are in [the catalog report](benchmarks/efficiency-catalog.md).
Private evidence is catalog_trials/compact32k-checkpoint1-{a,b,c}, its combined
review and file-scope-audit.json. After cleanup, root started the separately
predeclared guidance-read-edit-gpu03-a matrix: three fresh matched pairs on
read/edit/test with existing bundles, comparing only the two discovery-guidance
sentences in bc65425 against baseline 3e3f955. Earlier exploratory timings are
not pooled with this load block. No sampling, model or permission setting changed.

### E03: output allowance is not binding in the initial native suite

Review of all 51 captured requests in the completed E02 native quality suite
found a 2048 output allowance throughout, 36 tool-call finishes and 15 normal
stops. None finished because of length. The largest response used 441 output
tokens. The wrong arithmetic answer, JSON fences and unsuccessful two-file
repairs therefore cannot be attributed to exhausting this allowance. Retain the
current cap; increasing it has no demonstrated benefit on these tasks. The
direct quality screen above needed as many as 1169 output tokens, which also
argues against an automatic reduction to 1024. These observations do not
establish adequate allowance for arbitrary larger tasks. Private provenance and
counts: e03/output-budget-review.json, referencing the unchanged E02 capture.

### E20: detached background compaction is unsupported by the native API

The installed 0.2.1-rc.5 service exposes complete compactIfNeeded/compactNow
operations. Manual compactNow runs through runMaintenance, which requires idle
state and reserves the session until settlement. The basic engine writes the
native compaction/start event before awaiting the summary, validates source
stability and commits within that owned operation. Its internal prepare, summarize
and commit helpers are not public module exports. There is no supported detached
prepare-summary/later-commit transaction that allows the same session to continue
foreground work in between.

All four recorded service/type/implementation hashes were rechecked against the
installed private runtime and matched. The existing controlled native approval
fixture verifies that manual compaction is rejected while an approval is pending
and preserves the permission policy and denial. The source inspection adds no
runtime patch, permission grant, alternate history store or speculative request.

Decision for this subpoint: unsupported-with-evidence. A raw background model
request would not provide a supported native commit mechanism. Revisit only with
a native extension or upstream API preserving transaction, cancellation and stale
source handling. Earlier short concurrent requests also slowed foreground latency;
those measurements do not establish a beneficial background-summary configuration.
Logical-budget timing and retention trials remained open at this checkpoint.

Evidence: e20/background-feasibility.txt and e20/public-api-evidence.json, covering
@deepseek-ai/dsh-compaction/lib/types/index.d.ts, dsh-compaction-basic public types
and implementation, and dsh-agent-loop runMaintenance. Controlled ownership test:
[tests/test_compaction_safety.py](../tests/test_compaction_safety.py).

The later 64K estimated-admission control completed nine turns in 387.839
seconds, with nine requests, no compaction and eight exact ACKs. Its final answer
failed strict formatting and matched six of ten fields exactly in the separate
diagnostic. Three mismatches concern representation/state strings; one is a wrong
citation. Do not equate this with four forgotten facts or relax the original
grader. Actual input reached 32428 tokens, not a full 64K. No resource stop or
forced cleanup occurred; idle/zero queue/reservations and saved bytes verified.
Close E20 without a budget or policy change. No passing complete latency pair
exists, and failures in a no-summary run prevent blaming all errors on compaction.
See [the context report](benchmarks/context-experiments.md) and private
e20/retention64k-gpu04-estimate-a.

### E18: scoped complete-task runner ready, no live acceptance

Candidate 0fca812/e164a67 remains isolated. The private direct/full/selective
runner preserves its original aggregation and executed-repair graders and now
uses identical explicit fixture scope across arms. Five controlled native checks
passed, including denied direct/nested outside reads, denied PTC host imports,
retained parallel reads and actual test execution. A completed failing selective
candidate stops later arms without retry. These checks used simulated providers;
at this checkpoint no live model or Standard-web acceptance existed. See
[the PTC report](benchmarks/selective-ptc-experiments.md) for source hashes,
scope limits and the remaining gates.

The subsequent live screen rejects this candidate. The direct control completed
but failed format and arithmetic checks. Full and selective PTC repeatedly
generated invalid or prohibited programs and were owner-interrupted without
completed answers. Partial durations establish no latency comparison. Exact
idle cleanup and unchanged saved settings were verified after both stops. The
candidate remains isolated; see the PTC report for results and evidence paths.

### E19: four-slot follow-up exposed a compatibility-lock race

A fresh GPU-0.4 anchor and an exactly verified same-model load changed only
maxParallelPredictions from eight to four. Physical context remained 32768,
checkpoint count one, unified Q8 KV and batches 512/128. No preflight warnings
or saved-setting edits occurred. Six fixed prefill probes passed; all three cold
requests evaluated 3499 tokens and each repeat evaluated four. Cold/replay
medians were 21.981/0.835 seconds, compared with the preceding eight-slot
20.724/0.831 seconds. The approximately 6.1% cold slowdown in this ordered screen
does not establish a slot-count effect. Minimum free RAM/VRAM were 4.820/1.990
GiB; reload and host activity confound a memory comparison. Evidence:
hardware_trials/gpu04-four-slots-{load,prefill}-a.

Read-only native calibration measured 1432-token short inputs and 4096-token
padded inputs. The first short width-one batch completed in 42.228 seconds with
all four expected field values inside Markdown fences, failing strict JSON.
The width-two batch ended in 43.475 seconds, with only one request reaching the
model. Its other worker failed during startup with the legacy-interface warning.
It is an incomplete concurrency trial, not a two-chat performance result. Later
batches did not start. Memory stayed above 4.789 GiB during these attempts.
Normal cleanup verified the same idle model, zero queue/reservations and unchanged
saved bytes. Preserve e19/gpu04-slots4-live-a and its root-cleanup.json.

The shared compatibility check took a transient exclusive lock on an existing
.frontend.lock file. Two current clients could therefore reject each other as
legacy interfaces despite both legitimately holding shared model access. A
deterministic cross-process regression reproduced the failure while the first
compatibility probe was held. The candidate changes that inspection to a shared
lock; actual legacy owners hold exclusive locks and remain rejected. The separate
model-mutation lock and recovery checks are unchanged. Both terminal and web use
this shared admission path. A fresh live matrix must verify the correction before
continuing the slot comparison; do not pool its times with this incomplete block.

The fix is isolated as 28fc915 and cherry-picked onto the immutable measurement
baseline as 7a84fda. All six coordination checks and twelve installed DeepSeek
checks passed, including actual headless streaming/resume/cancellation/denial
and native web startup. Default discovery passed 295 tests with 90 optional
skips on a serial rerun. The first broad run had one unrelated setup-terminal
cancellation timeout; its isolated rerun also passed. Model-service JavaScript,
Python compilation, Bash syntax and whitespace checks passed. Preserve the
e19/legacy-lock-*.log files and the original failed live block. Both slot arms
will use the corrected measurement revision so code remains fixed within that
comparison.

The corrected four-slot block e19/gpu04-slots4-fixed-live-a completed every
predetermined batch. Short width-one/two/four times were 40.826/60.689/99.256
seconds; 4K times were 64.828/81.578/161.908 seconds. The fourteen answers all
retained their own four expected field values, with no foreign identity, but
failed the unchanged strict JSON grade because of Markdown fences. Each batch
had the intended one/two/four overlapping admitted requests; this includes
prefill and queue time and does not itself prove simultaneous decoding. No
admission error, forced cleanup or memory stop occurred. Minimum sampled free
RAM/VRAM across the block were 4.412/1.990 GiB. Final SDK state was idle with
zero queue/reservations and unchanged saved bytes. Accept the concurrency
correctness fix and merge it into integration as 22f4476; do not infer a faster
slot profile from this one load block or count its strict-format failures as
passing answers.

The matched eight-slot block then completed all six batches. Short width-one/
two/four times were 41.157/56.379/102.379 seconds; 4K times were
62.587/75.509/165.230 seconds. All fourteen field diagnostics were correct;
all original strict-format grades failed on fences. There were no operational
errors, forced cleanup or resource stops. Minimum free RAM/VRAM were 4.572/1.918
GiB. Cleanup confirmed idle/zero queue/reservations and unchanged saved bytes.
Exact physical comparison found only slot count changed. Corresponding actual
inputs differed by one token from private workspace paths, and output counts
varied. With one ordered block per setting, changes ranged from 7.4% faster to
3.1% slower at eight slots. Reject a slot-default change from this screen; retain
the existing default. Longer-capacity and lifecycle gates remain open. See
[the concurrency report](benchmarks/efficiency-concurrency.md) and private
e19/gpu04-slot-comparison.json. The separate semantic diagnostic does not turn
these timings into passing-task comparisons.

### E19: first concurrency batches and intentional pause

Additional capacity verification: selective read-only Windows process inspection
found the running llama-server arguments `--ctx-size 32768 --parallel 8`, with no
per-slot allocation override. SDK configuration and backend startup both report
unified KV enabled. The pinned backend sets each sequence's maximum to the shared
pool size in unified mode; it does not multiply that pool by the number of slots.
See [context allocation](https://github.com/ggml-org/llama.cpp/blob/b49650adb/src/llama-context.cpp#L261)
and [explicit per-slot sizing option](https://github.com/ggml-org/llama.cpp/blob/b49650adb/common/arg.cpp#L1647).
Only selected context flags were retained, not the full host command line.

Thus the current 32K load has one shared 32K KV pool. Four 16K inputs plus output
headroom cannot all occupy it independently. The remaining long-concurrency
capacity test needs a larger verified pool, with room for output and resource
reserves; extra slots alone do not solve that constraint. Common-prefix sharing
may save some cache cells but is not a guaranteed capacity reservation. This
clarifies the earlier per-slot-limit observation without changing the cancelled
16K width-two attempt's classification. Evidence:
hardware_trials/shared-pool-evidence.json and the frozen backend sources.

Native terminal trials used Q6_K, physical context 32768, one checkpoint, GPU
ratio 0.3, eight slots and unified KV cache. Logical context was 32768, output
limit 2048, temperature 0.1 and default reasoning. Read-only calibration captured
the actual native request and used the SDK renderer/tokenizer; the runner pins
the code revision, loaded instance and all physical settings.

At widths 1/2/4, short-input batches completed in 44.99/62.87/112.89 seconds;
approximately 4K-input batches completed in 61.59/110.17/185.73 seconds. All 14
answers contained their own four expected fields, but all failed the original
strict JSON grade because they added Markdown fences. The separate semantic
diagnostic does not convert those grades into passes. No memory guard stopped
these batches; each ended idle with zero queued work and no reservations.

The 16K width-one batch completed in 156.07 seconds with the expected fields and
the same strict-format failure. Width two was intentionally interrupted when the
user paused the goal. Both workers exited 130, and cleanup established idle,
zero queued work and no reservations. Missing token counts and the resulting
input-size diagnostics belong to that cancellation, not model quality failures.
Width four was not run. Fresh remaining batches, counterbalanced repetitions,
four-versus-eight slot tests and unified-cache variants remain outstanding.

Evidence: `e19/calibration32k-checkpoint1-slots8-a/prepared.json`,
`short32k-checkpoint1-slots8-a/results.json`,
`4k32k-checkpoint1-slots8-a/results.json` and
`16k32k-checkpoint1-slots8-a/results.json`. These results establish limited
observed capacity, not guaranteed four-chat capacity at arbitrary context sizes
or native web concurrency. Resume verification found the same temporary model
settings, idle/zero queued work and unchanged saved configuration.

### E01 final selection and E22/E23 closure, 2026-11-07

Select one checkpoint for final combined testing. Earlier repeated-prefix and
appended-turn measurements showed the large cache benefit over zero, with all
33 direct exact-answer checks passing. Four checkpoints improved one rollback
case, but the latest four/eight-count replay medians of 0.869/0.834 seconds
supplied no advantage over the one-count control's 0.829 seconds. These short
probes do not fill every slot or establish maximum checkpoint memory. Retain
one as a measured optional profile choice; leave saved machine defaults intact.

Integration's private native session passed admitted cancellation, same-session
resume, reload at eight checkpoints, a real Q6-to-Q8 switch and return to Q6.
The final recall took 42.800 seconds and returned its original code. Every
completed recall passed; cancellation exited 130 with no forced cleanup. Native
session identity persisted and cleanup verified idle/zero queue/reservations.
Evidence is e24/native-lifecycle-a, steps 01 through 06. These are lifecycle
checks, not a matched latency comparison across models or checkpoint counts.

Final software comparisons use the original physical Q6 profile with the sole
change of zero to one checkpoint: context 131072, GPU 0.3, eight slots, unified
Q8 GPU cache, flash attention and 512/128 batches. Both software arms must use
that exact instance. Saved profile bytes remain unchanged. Original restoration
is still e01/original.json unless a separately verified profile is adopted.

Close E22 with Q6 retained and E23 without speculation. Feasible Q8 GPU0.2
passed math/repair in 43.218/252.920 seconds, slower than the earlier Q6 GPU0.4
control. This compares feasible profiles, not isolated quantization effects.
Q8 GPU0.3 crossed the VRAM reserve during loading; 27B Q4 crossed the RAM
reserve. BF16/Q5 loads and conditional 27B MTP were not attempted afterward.
The guarded stops establish limited feasibility, not universal impossibility.
See [the model report](benchmarks/efficiency-models.md) for settings, warnings,
quality grades, memory minima and evidence. No saved model defaults changed.

### E24 withdrawal: general action guidance

Withdraw the two action-guidance sentences and their implementation-specific
assertions from the integration candidate. Earlier isolated repair pairs retained
3.9% and 9.0% savings. In the combined held-out terminal JSON gate, baseline
passed three of three and candidate passed two of three, with fences in the
failed answer. Both fully passing pairs were 17-18% slower. Arithmetic passed
three of three in both arms, with mixed timing. This does not establish a
universal causal quality regression, but fails the conservative retention gate.
No prompt rewrite or grader relaxation is attempted. Explicit Coding remains
an independent candidate and General returns to its original discovery text.

After the decision, root stopped only the old matrix controller at its current
child boundary. The already-started trial finished normally and retains its
original result; no later trials of the withdrawn candidate will start. This is
an experimental rejection, not a generation timeout. Preserve the fixed candidate
846fc06 and all earlier results. Verify the revised candidate on both surfaces,
including General wire equivalence and held-out Coding repairs. See the combined
report and e24/combined-general-c/root-{hold,stop}-controller.json. Fourteen
affected native discovery checks passed in 46.579 seconds after the exact revert.

### E24: revised Coding, capacity and original restoration

Frozen revised candidate 90dafb5 restored General's model inputs. Five controlled
terminal payloads matched original dev exactly; web payloads differed only in
their private origin and sampled time. Revised live General passed JSON/math in
both interfaces and both repair file assertions. Its terminal repair still failed
scope through an invalid skill lookup also seen in baseline. This is a retained
model limitation, not a claim that every General task passes.

The predeclared secondary Coding comparison completed all twelve attempts.
Coding passed six repetitions of the held-out repair, three in each interface.
The two fully passing terminal pairs saved 46.6% and 29.4%, with fewer model
requests. Baselines comprised two full passes, one completed scope violation and
three owner-stopped repetitions. Interrupted attempts have no completion time;
there is no passing browser pair and no browser speedup percentage. Retain the
explicit per-chat Coding option and unchanged General default. No grader, prompt
or output parser was relaxed. Native controlled terminal/web checks preserve
settings, drafts, discovery and permission scope.

The final four-chat batches completed operationally in 106.538 seconds for short
inputs and 537.933 seconds for approximately 16K inputs per chat. All eight answers
retained their own four expected fields without foreign identities. All failed
strict JSON formatting through Markdown fences, reproducing the earlier model
limitation. There were no resource stops, coordination errors or forced cleanup.
The minimum sampled free RAM/VRAM was 4.014/1.223 GiB. This verifies the measured
capacity only, not four full 128K windows or universal format correctness.

The original Q6 physical profile was then restored exactly, including zero
checkpoints. Preflight passed without warnings; saved configuration remained
unchanged. One post-restoration native exact-output request passed in 19.674
seconds, and cleanup verified idle/zero queue/reservations. One checkpoint remains
a documented measured option; no experimental machine default was saved.

Final default discovery ran 388 tests with 50 expected opt-in skips; all active
checks passed. Compilation, model-service behavior, shell syntax and whitespace
passed. The first full native/browser run exposed a stale readiness text assertion
and intermittent setup cancellation. Correcting only the assertion passed its
focused check. The final full run passed 386 of 388 tests, with setup cancellation
and a browser snapshot/navigation race still failing. Both reproduced on original
dev in fixed repetitions: eight of ten baseline checks passed, versus ten of ten
candidate checks. These unchanged paths remain explicit follow-up issues; neither
full native run is reported as passing.

Accept the retained efficiency subset with these confirmed baseline limitations.
All change-specific gates passed; no failed model answer or interrupted trial
received speed credit, and no failing grader was relaxed. E00-E24 now each have
a supported decision. See [the combined report](benchmarks/efficiency-combined.md)
for every attempt, settings, failed checks and evidence. Git records the final
integration and publication state.

## Completion checklist

- Every E00-E24 row has a supported accepted/rejected/unsupported decision and
  its evidence, including all grouped subpoints and failed candidates.
- Rejected/unsupported experiments leave no active runtime change behind.
- Accepted experiments have concrete latency/quality comparisons and both
  required interface checks; machine profiles and portable defaults remain distinct.
- Combined change-specific held-out and regression checks pass; the release
  review above explicitly retains two reproduced baseline test failures and
  existing model limitations. User histories, drafts, permissions and
  cancellation/recovery behavior remain intact.
- Final loaded state, idle/queue state and unresolved reservations are checked;
  any adopted machine settings and remaining limitations are documented.
- Review staged changes for unrelated work/private data, update current docs and
  the handoff, merge the integration branch into current `dev`, run applicable
  integration checks and verify the authorized push. Until then the goal remains active.
