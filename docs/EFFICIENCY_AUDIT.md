# Qode and Codex efficiency audit

Measured and researched 2026-11-06. Qode baseline: `491fa3c`. This report separates
observations, architectural differences and experiments. It does not claim that
a local 9B model matches a hosted frontier model or that reducing tool count
alone produces a particular speedup.

## Scope and comparison boundaries

The tested local stack is Qwen 3.5 9B Q6_K, Windows LM Studio, and DeepSeek Harness
0.2.1-rc.5 through Qode's coordinated relay in WSL2. The loaded model reports
131,072 physical context capacity, eight prediction slots, 0.3 GPU offload,
unified KV cache, Q8_0 K/V caches, flash attention, batch sizes 512/128 and zero
context checkpoints. Its GGUF package is 9,282,363,168 bytes. Available host RAM
was approximately 4.59 GiB and available VRAM 0.65 GiB before testing; these are
point-in-time readings, not sampled minima or an allocation guarantee.

The installed CUDA backend is 2.41.0. Its manifest identifies llama.cpp b11026,
commit `b49650adb`. LM Studio can contain additional integration changes, so an
upstream source match alone does not prove all runtime behavior.

Installed Codex CLI is 0.166.0. The local source inspected is 0.163.0. Public
OpenAI documentation supplies current API capabilities, but those capabilities
are not necessarily enabled in every Codex surface. The locally configured Codex
selection is `gpt-6-astra` with `xhigh` reasoning. That is configuration evidence,
not identification of this hosted conversation or proof of its actual request.
No live hosted Codex benchmark or exact installed-Codex payload capture was run.

Qwen's official architecture combines Gated DeltaNet and full attention. This
makes recurrent-state restoration relevant to prompt reuse. Quantized weight
size, parameter count and advertised context capacity do not establish agent
accuracy. Published full-weight model scores cannot be substituted for a
matched Q6_K versus Codex evaluation. [Qwen model and architecture][qwen].

At the model level, this is a dense 9B quantized checkpoint versus a proprietary
Astra service, whose parameter count and serving allocation are not established
by the public model page. The loaded Qwen instance advertises a model maximum
of 262,144 tokens but allocates 131,072; the Astra API advertises 1,050,000 context
and 128,000 output tokens. Those API limits do not establish Codex's effective
session budget or equivalent long-context accuracy. Both advertise image input,
but this audit tested text only and Qode's terminal still has its attachment
boundary. Astra exposes graded reasoning settings; this Qwen server advertises
on/off. Model training, quantization, reasoning policy and tool syntax can change
the number of corrective steps even if harness overhead is identical.
[Astra API capabilities][astra].

Three experiments answer different questions:

1. Direct Qwen versus Qode/Qwen at identical load and generation settings isolates
   request construction, agent steps and harness overhead.
2. Deterministic providers isolate harness composition, transport and lifecycle
   without model or network variability.
3. Qode/Qwen versus a named Codex model on identical graded tasks measures the
   end-to-end products. It combines hardware, serving, model and harness effects.

This audit performed controlled harness comparisons and complementary direct and
native live probes in bounded synthetic workspaces. The live tasks were not a
matched direct-versus-harness latency A/B, so their elapsed times cannot isolate
harness cost. It did
not reload a model, change saved settings, restart user interfaces, or use user
conversation content as benchmark input. Concurrent terminal-layout work remained
in its original checkout.

## Measured request composition

Three controlled repetitions used the actual installed native runtime and fake
providers. Headless fixtures add one custom `fixture_echo` tool; web fixtures do
not. Schema sizes below are compact UTF-8 JSON bytes, not model tokens. Native
token estimates use a character-based approximation and exclude backend-template
effects. Web timing starts at submitting to an already running native UI; terminal
timing includes launching a headless task. These clocks deliberately measure
different user paths.
Timing samples are exploratory measurements under shared host load. Payload
composition is deterministic for the tested fixtures; the timings are not a
statistically controlled claim of improvement.

| Composition | Visible tools | Schema bytes | System characters | Native estimated input at captured stage | Median submission to provider |
| --- | ---: | ---: | ---: | ---: | ---: |
| Headless lazy, fresh | 7 | 2,413 | 1,713 | 1,139 | 1.301 s |
| Headless lazy, coding loaded, follow-up | 16 | 9,963 | 2,680 | 3,878 | 1.241 s |
| Headless eager, fresh | 27 | 21,751 | 4,088 | 6,401 | 1.211 s |
| Headless PTC, fresh | 1 | 2,531 | 30,119 | 8,315 | 1.164 s |
| Standard web lazy, fresh | 6 | 2,265 | 4,356 | Not captured | 0.275 s |
| Standard web lazy, coding loaded, follow-up | 15 | 9,815 | 5,323 | Not captured | 0.182 s |
| Standard web eager, existing chat | 32 | 29,799 | 7,134 | Not captured | 0.178 s |

PTC's single exposed tool embeds a large tool SDK in instructions. Counting only
top-level schemas would incorrectly rank it as the smallest request. The web
preset has additional instructions and context; a shared lazy plugin does not
make both complete native prompts identical.

The native web harness-development plugin contributes 1,327 characters about its
implementation checkout, GUI/HMR/Vite/build procedures and replacement servers,
even during ordinary fresh chat. Other web guidance includes file references and
deliverable links that remain useful. The development procedure is a candidate
for deferred loading; app identity, permissions, existing-server preservation and
general file-link guidance must survive that change.

Ordinary follow-ups in both surfaces retained previous messages and schemas.
Discovering coding tools changed the tool list and the first system message.
Loaded capabilities remained available on subsequent turns. Unknown custom tools
remain eager; the current policy is not generic lazy loading of every MCP tool.

A scripted equal-work task called one harmless native shell command and then
returned its result. Across three repetitions per mode, lazy loading required
three provider requests and 8,138 summed estimated input tokens; eager required
two and 12,857; PTC required two and 16,799. The simulated model intentionally
selected the prescribed calls. This demonstrates discovery's extra model step
and input-size tradeoff, not Qwen's tool-selection skill or a latency ranking.
Summed input tokens are also not uncached computation when cache reuse works.

## Live cache and task observations

Direct requests used the normal coordinated relay with no tools, fixed synthetic
messages, temperature 0.1 and a short eight-token output cap for cache probes.
Every response reached a terminal protocol event. The short cap intentionally
truncated reasoning; these cases measure cache behavior, not answer correctness.

Three byte-identical 1,874-token requests each caused the backend to evaluate all
1,874 prompt tokens. They took 13.215, 13.600 and 14.298 seconds by the WSL client
clock; backend prompt evaluation was 12.583, 13.137 and 13.702 seconds. Repeated
requests selected the same slot with LCP similarity 1.000. An appended follow-up
and an early-prefix-change control also processed their full prompt counts.
This directly reproduces full prompt recomputation without any tool schemas.
Client monotonic durations and backend timings use different clocks and do not
always add up exactly; retain them separately rather than subtracting them to
claim precise relay overhead. The host was not otherwise isolated from activity.

The matching backend source disables checkpoint creation when the count is zero.
Its recurrent-state restore path can reset `n_past` when no suitable checkpoint
exists. Repeating an already-generated prompt requires state from before the
generated continuation. Zero checkpoints is therefore a strong causal hypothesis
for this workload, but a checkpoint-on A/B has not established the speedup or
memory cost. The checkpoint count is per slot. [Matching server source][server],
[checkpoint argument definition][args].

The installed prompt-template fingerprint is
`7f0e529032c25183bcd66c7f238da2d377f43be754a94e2725a58c4e16d2ed67`.
Inspection confirms that it puts tool schemas before system text and changes
assistant-reasoning rendering at the latest-user-message boundary. Consequently,
stable message JSON is insufficient evidence of stable rendered model input.
The official template exhibits the same structural behavior. [Qwen template][template].

Actual native headless turns used a private workspace, a 16K logical chat budget,
512 output tokens per request and the unchanged loaded model. Greeting completed
in 15.064 seconds; remembering a synthetic code in 17.385; recalling it correctly
in 17.772. Reading a local fixture and returning its exact marker required two
model calls and 36.183 seconds. A two-line Python repair plus its two assertions
passed in 139.355 seconds and six model calls. These are single smoke trials,
not representative accuracy scores or matched Codex benchmarks.

The repair sequence was two reads in one request, an invalid `skill` call for
`edit files`, `search_tools`, `edit`, `bash`, then the final answer. The mistaken
skill selection consumed a model round before recovery. This identifies a
specific discovery/skill ambiguity to test instead of assuming all delay comes
from serving speed.

Cache reuse DID work in several tool continuations. The file-read continuation
had 1,561 logical input tokens but evaluated only 81 new prompt tokens. The repair
evaluated 188 and 25 new tokens on two continuations, then all 4,350 tokens after
coding-schema expansion (31.852 seconds of prompt processing), followed by 45
and 21 new tokens on subsequent continuations. The supported conclusion is that
replay/new-turn rollback and early schema changes are problematic here, while
append-only continuation can reuse live state even without checkpoints.

The request-level thinking experiment held temperature at 0.1 and the output cap
at 256 tokens. The accepted Chat Completions wire value is `reasoning_effort:
"none"`; raw `"off"` returned HTTP 400 with no generation. This differs from the
native capability label `off`. The negative compatibility attempt remains in the
ledger. An initial successful `none` pilot is recorded separately from the runs
below.

| Direct task | Thinking disabled: elapsed / reasoning tokens / result | Default: elapsed / reasoning tokens / result |
| --- | --- | --- |
| 17 multiplied by 23 | 1.121 s / 0 / 391, correct | 32.087 s / 256 / output limit, no visible answer |
| Exact JSON object with a count and ordered colors | 4.428 s / 0 / correct object | 32.699 s / 256 / output limit, no visible answer |
| Evaluate a short Python sum expression | 1.125 s / 0 / 30, correct | 33.291 s / 256 / output limit, no visible answer |

These are three small tasks with one measured sample per mode, not an accuracy
benchmark. Mode order was not counterbalanced. The default runs were truncated,
so their times are not completed-answer baselines and do not yield a completed-
task speedup ratio. Earlier 96-token pilots also exhausted their budgets in
reasoning and are retained. The normal saved output limit was not changed.

All five native smoke turns completed; the repair's two public assertions passed.
No hidden repair suite was used. Final SDK observation confirmed the same model
instance and load configuration, idle with zero queued requests, and no remaining
inference reservations. No concurrency stress, checkpoint-on reload, live web
inference, live cancellation, real web-search quality or hosted Codex quality
benchmark was performed. The native web/permission/cancellation tests below used
controlled providers.

## What Codex does differently

Codex's logical input includes instructions, applicable workspace guidance, tool
metadata, environment/permissions, active history, the new message and selected
tool results or attachments. Skill bodies load when activated. Both systems
already have lazy skill loading; neither needs every repository file in every
request. Codex's documented stable ordering and append-only updates aim to retain
reusable prefixes. [Codex cache design][cache], [skills][skills].

Installed capabilities, API-transmitted definitions, model-visible definitions
and uncached input are different quantities. OpenAI's documented tool-search API
adds discovered definitions at the end of context. Qode currently changes its
top-level Chat Completions tools/system prefix. This is a provider/template
integration difference; adding `defer_loading` alone does not reproduce the
OpenAI mechanism. [Tool search][search].

Inspected Codex 0.163.0 selects direct, deferred, hidden and code-only tools based
on model capabilities and configuration (`core/src/tools/spec_plan.rs`). Its
deferred search uses local BM25 (`tools/handlers/tool_search.rs`); Qode uses bounded
keyword matching over known groups. An index upgrade should be justified by
capability-retrieval tests, not assumed to reduce inference time.

The inspected Codex client has session-level state and turn-level reusable
transport (`core/src/client.rs`). OpenAI's Responses WebSocket API supports
incremental inputs and previous-response references. Qode relaunches headless
tasks and currently opens upstream HTTP connections per inference request. The
web process persists. Client-process lifetime, transport lifetime and LM Studio
cache lifetime remain separate; a persistent worker cannot by itself fix a
backend prompt-cache miss. [WebSocket transport][websocket].

Codex retains original tool output in rollout persistence while truncating the
model-facing copy (`core/src/context_manager/history.rs`). Qode already spills
large outputs into native private storage, with a preview budget of 2,048
estimated tokens. This is partial parity. Exact token calibration, structural
previews and evidence retrieval still need measurement.

Codex's inspected parallel scheduler admits safe tools concurrently and other
tools exclusively (`core/src/tools/parallel.rs`). Parallel I/O, parallel model
requests and multiple agents are different workloads. PTC can batch predictable
operations and filter results, but the local PTC baseline is currently large and
requires model-quality validation. [Programmatic tool calling][ptc].

Both systems compact active context. The inspected Codex source also contains
feature-gated speculative asynchronous compaction. Running speculative inference
on this shared local model could delay foreground work. Qode already uses native
compaction and a cache-aware summary prompt, so another summarizer/history store
would duplicate ownership. Summary accuracy, total task cost and cache resets
matter more than the smallest configured context cap.

Reasoning effort, output caps and temperature are distinct. Qode's current local
model metadata omits reasoning capabilities and its chat editor has no thinking
control. LM Studio advertises on/off for this loaded Qwen model, with thinking on
by default. Native request captures omit an explicit reasoning effort. Low
temperature does not disable thinking. A small total output cap can consume its
entire allowance in reasoning before any answer appears.

## Prioritized implementation experiments

Every item below is a proposed experiment, not an implemented optimization.
Develop each independently on a feature branch, test both shared compositions,
review the measured result, and merge only successful changes. Preserve native
permissions, uncertain-operation recovery, histories, drafts and the one-loaded-
model rule. Proposed numerical thresholds are decision gates, not predictions.

### P0. Trace where the time and tokens go

Extend existing observer/native event hooks with monotonic stage timestamps,
request purpose, schema/system/history sizes, actual usage when reported, finish
reason, first model event, first visible text and tool/cleanup duration. Keep
diagnostics opt-in and private; log counts/hashes instead of prompts, reasoning,
credentials or raw tool content. Distinguish unavailable cache metrics from zero.

Test success, denied tools, cancellation, stream loss, compaction and model
switches with controlled providers in terminal and web. Require every model call
to have a purpose and account for wall time within a declared residual. Reject
instrumentation that changes the payload or materially increases latency.

### P0. Restore useful recurrent-state cache reuse

Schedule controlled reloads of the same model at checkpoint counts 0, 1 and 4;
consider 8 only after measuring headroom. Hold GPU ratio, context, slot count,
batching, template and output settings fixed. Repeat identical prompts, appended
turns, changed early text, tool-list expansion and alternating chats at 1K/4K
input. Then repeat with four active chats if memory permits.

Record checkpoint creation/restoration, actual prompt tokens processed, warm
prefill time, peak RAM/VRAM, answer correctness and cleanup. Use exact answer
identity for deterministic fixtures and constraint-based grades elsewhere. A candidate should
demonstrate reproducible warm-prefill savings, retain required reserve and pass
cancel/resume tests. Do not blindly restore 32 checkpoints across eight slots.
If checkpoint changes fail, compare an explicitly approved backend revision or
alternate supported runtime using the same tests and a recorded rollback.

### P0. Expose verified per-chat thinking control

Test the actual LM Studio request values against measured reasoning-token counts
and visible answers. Only advertise values accepted by the selected model/server.
Compare off/default modes on exact formatting, extraction and simple arithmetic,
then debugging, multi-step math and tool calls. Measure completed task time and
correctness, not just the first stream event. Check output-cap failures explicitly.

Implement a shared capability mapping and per-chat preference, with matching
terminal/web controls, only after the wire behavior is established. Preserve the
native conversation and the global loaded model. Do not silently classify every
task as simple or force reasoning off globally. Require zero new malformed tool
calls and no quality regression on the intended quick-task suite.

Also compare model-supported sampling settings and adequate thinking budgets on
the difficult-task suite. Hold one parameter fixed at a time. The current
temperature 0.1 and short-budget probes do not establish that default thinking
would fail with a larger budget, or that disabling it preserves hard-task quality.

### P1. Choose a tool catalog for total task cost

Compare current lazy/eager modes, smaller file/shell bundles, and an explicitly
chosen stable coding or research catalog at chat creation. Keep commonly used
compact tools eager where that avoids a costly discovery step. Evaluate cold and
warm sessions, since stable prefixes can change the winner.

Use greetings, file reads, edits plus tests, research and mixed tasks. Measure
successful-task latency, all inference calls, schema growth and unnecessary tools.
Target at least 20% median task improvement with no lost required capability or
new denied-operation bypass. Twenty repetitions support exploratory medians and
ranges; use substantially more samples and uncertainty estimates for tail claims.

Evaluate BM25, aliases and generic MCP metadata discovery on an offline corpus
of exact names, synonyms, typos, mixed intents and unrelated queries. Prefer a
deterministic router unless another model demonstrably pays for its own cost.
Custom tool definitions remain trusted executable configuration; search results
cannot grant permissions or install capabilities.

Include an empty skill catalog and distinguish skill instructions from executable
capabilities. Test hiding an unusable skill entry or clarifying its available
names against the observed invalid `skill("edit files")` call. Measure whether
this removes a model round without breaking real skill discovery and activation.

Separately defer detailed native web harness-development instructions until that
work is requested. Require ordinary-chat context reduction and passing actual
web development/server-preservation scenarios; keep necessary surface guidance.

### P1. Preserve rendered prefixes, not only message objects

Add tests of the loaded template's output/token boundaries for tool expansion,
reasoning history, new user turns, workspace/settings changes and compaction.
Keep schemas and instructions deterministically ordered and put dynamic updates
late when the provider supports that meaning.

An append-only tool transport needs explicit backend/template support and tool-
validity tests. Do not replace native function calls with an ad hoc text protocol
merely to reduce schema counts. Preserving past reasoning can change token costs
and quality, so evaluate it separately from caching.

### P1. Reduce terminal preparation and redundant polling

Prototype a persistent native terminal task owner through supported runtime
lifecycle APIs. Measure 20 turns, chat switching and settings adoption. Require
at least 50% lower median preparation cost, and correct approvals, Ctrl+C,
shutdown, resume and model-switch behavior. Keep one authoritative native loop.

Profile Python helper spawning, repeated inventory polls, relay admission and
upstream connection setup before optimizing them. Share/coalesce idle status
reads where possible. Never remove the authoritative model-identity check or
retain an inference lease while idle. Test connection reuse separately because
its likely saving differs from process startup and model prefill.

### P1. Calibrate context and tool-result budgets

Compare native estimates with the model's tokenizer/template for prose, code,
compact JSON, CJK, images and tool outputs. Cache counts for immutable items or
perform exact checking near the limit if that avoids costly per-turn RPCs.
Require safe output headroom and predictable oversize errors for every corpus.

Test structural previews at several sizes, retaining full private output and a
read path. Place decisive errors, facts and citations at the start, middle and end.
Require correct evidence recovery and attribution. Avoid a summarization model
call for every result; that can cost more than it saves.

### P1. Batch safe work without expanding model concurrency

Compare direct calls, declared-safe parallel I/O and PTC on independent reads,
deterministic aggregation and adaptive research. Preserve approvals and write
ordering. Track intermediate result size, model steps, result correctness and
cancellation. PTC becomes a default only if representative tasks justify its
larger initial instructions. A single lookup should not need a program wrapper.

### P1. Establish a usable four-chat envelope

Measure one, two and four concurrent independent chats with short inputs first,
then 4K/16K inputs as headroom permits. Record per-chat latency, aggregate output
rate, queue delay, memory, fairness and cross-chat marker accuracy. Separately
compare four versus eight configured slots and unified-cache behavior.

Four slots or a 128K setting does not guarantee four simultaneous 128K prompts.
Reject configurations with memory failures, starvation, session leakage or
unacceptable tail latency even if aggregate throughput improves. Define the
user's acceptable interactive latency before selecting the final default.

### P2. Tune compaction, load settings and model choice

Compare logical context budgets 16K/32K/64K using the same long task. Grade retained
requirements, file state, citations and decisions after compaction. Count summary
calls, rereads and cache resets. A smaller logical budget does not reduce the
already loaded model's physical allocation. Avoid background speculative
compaction until foreground latency and memory permit it.

After cache behavior is understood, vary physical context, GPU offload, slot
count, batch size and KV precision one factor at a time, then test interactions.
Preserve the required RAM/VRAM reserve and explicit reload controls. Rerun the
quality suite for quantization changes. A smaller model that avoids repeated
mistakes can finish sooner; model size or raw decode rate alone is insufficient.

Speculative decoding is a later experiment. Verify support and acceptance rate,
and distinguish same-model MTP from a separate draft model, which may violate the
current memory/one-model constraint. No download or additional model is implied.

## Evaluation and promotion protocol

Use private synthetic workspaces and retain all attempts, including truncations,
denials, interruptions and failed variants. Reset task fixtures between runs;
record model/runtime/template versions and effective settings. Warm/cold order
should be counterbalanced rather than always running the candidate second.

A starter graded suite should cover exact short output, multi-turn recall,
structured extraction, arithmetic, multi-step math, one-file repair, multi-file
repair with hidden tests, evidence selection from controlled pages, citations,
tool discovery, large-result recovery and long-context recall after compaction.
Add permission denial, injected page instructions, cancellation, resume, shared
model changes and four independent chats as non-negotiable integration gates.

Start with three paired repetitions to reject failures cheaply. Use at least 20
for exploratory latency medians/ranges, then expand samples for tail estimates
and use more varied tasks before claiming general accuracy. Report model
input/output/reasoning tokens, actual prefill, first useful
answer, total time, tools, model rounds, correctness and memory. Report unsupported
metrics as unavailable. Compare a named Codex version/model/effort on the exact
same fixtures separately; hosted service latency cannot isolate harness effects.

The initial implementation order is observability, checkpoint A/B, verified
thinking control, and catalog experiments. Persistent terminal ownership,
output/token budgeting and safe parallel I/O follow. Compaction policy, physical
load tuning and alternate models should use the resulting measurements.

## Verification and evidence

The native/browser integration command was
`QODE_TEST_DEEPSEEK=1 QODE_TEST_BROWSER=1 PYTHONPATH=tests:. python3 -m unittest test_tool_discovery test_thread_settings test_terminal_permissions test_deepseek -v`.
All 51 tests passed with zero skips. These use controlled providers and cover
actual native terminal/web composition, streaming, settings, discovery, required
instructions, spill behavior, compaction, permission decisions, resume and
interruption uncertainty. Model state transitions in these tests are simulated.

Default discovery found 351 tests: 270 passed and 81 skipped, with no failures.
Forty skips arose from checkout-local terminal dependencies missing in the
isolated worktree. A supplemental in-process dependency-path override reused the
existing pinned installation, without installing or editing dependencies: 42 of
43 terminal-screen tests passed, with one native opt-in skipped. Two of those
passes repeat tests already included in the default run; 40 previously skipped
checks were recovered. The other default skips were explicit opt-in gates.
Python compilation, model-service JavaScript behavior, Bash syntax and whitespace
checks passed. The targeted 51-test result is separate and overlaps the default
suite; do not add the counts as unique tests.

Reviewed attempts are appended to [runs.csv](benchmarks/runs.csv), with profiles
in [profiles.csv](benchmarks/profiles.csv). Request-level actual/backend metrics
are in [efficiency_requests.csv](benchmarks/efficiency_requests.csv); controlled
payload observations are in [request_context.csv](benchmarks/request_context.csv).
See the [benchmark evidence guide](benchmarks/README.md) for the private raw
artifact directory and reproduction scripts. All capped, rejected and pilot
attempts remain distinguishable from successful scored answers.

## Sources

Local implementation: `local_harness/deepseek_launch.py`, `model_relay.py`,
`http_relay.py`, `terminal_chat.py`, `thread_settings.py`, and the shared native
`tool-discovery`, `thread-settings`, `retrieval-policy` and `task-progress` plugins.
Cached Codex source pointers above refer to 0.163.0, not a verified 0.166.0 build.

[qwen]: https://huggingface.co/Qwen/Qwen3.5-9B
[template]: https://huggingface.co/Qwen/Qwen3.5-9B/raw/main/chat_template.jinja
[server]: https://raw.githubusercontent.com/ggml-org/llama.cpp/b49650adb/tools/server/server-context.cpp
[args]: https://raw.githubusercontent.com/ggml-org/llama.cpp/b49650adb/common/arg.cpp
[cache]: https://developers.openai.com/cookbook/examples/prompt_caching_201
[skills]: https://learn.chatgpt.com/docs/build-skills
[search]: https://developers.openai.com/api/docs/guides/tools-tool-search
[websocket]: https://developers.openai.com/api/docs/guides/websocket-mode
[ptc]: https://developers.openai.com/api/docs/guides/tools-programmatic-tool-calling
[astra]: https://developers.openai.com/api/docs/models/gpt-6-astra
