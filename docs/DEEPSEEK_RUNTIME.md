# DeepSeek Harness integration

Qode launches the native DeepSeek Harness web and headless profiles. Its initial
terminal UI presents successive headless tasks as one interactive chat. It does not
embed a second agent loop or reimplement DeepSeek's tools, approvals, sandbox,
compaction, workspace picker, image composer, or session persistence.

The tested private distribution is `@deepseek-ai/dsh` 0.2.1-rc.5, installed by
`setup.sh` or `qode harness configure`. Its dependency lock is under
`scripts/deepseek_runtime/`. Startup never downloads packages. A version change
requires adapter verification. Upstream is a developer preview with breaking
changes: https://github.com/deepseek-ai/deepseek-harness.

## Process and configuration ownership

`deepseek_launch.py` creates a private per-launch JSON/YAML overlay. It selects
`qode-local`, sets the installed models' context/output metadata, configures Chat
Completions through an ephemeral loopback relay, and disables provider retries.
The overlay is deleted after the child exits. Ordinary native profile files stay
under `state_dir/deepseek/profiles/`; Qode does not overwrite user plugin patches.
Explicit launch overlays take precedence for Qode's provider/default selection.
The native web owns each conversation's model selection. Headless uses the explicit
default selection on every turn, including resume, while retaining native history.
The terminal passes its client selection explicitly so later global load-journal
changes cannot override a choice made in that terminal.

`model_catalog.py` builds one per-launch catalog from `ModelManager.inventory`
for both web and headless profiles. It groups configured native preset aliases,
excludes embeddings, and provides readable names, quantization, loaded status,
and declared vision support. `model_display.py` supplies shared names, retaining
precision and variant tags, and orders variants by file size within each model.
These are display labels; the exact download keys and loaded instance IDs still
route requests. Terminal `/models` presents names and selection controls without
statistics. `qode models` separates model capacity from reported loaded context;
`qode models --details` exposes identifiers and raw load settings. Loaded
settings come from the same inventory snapshot, not a second REST catalog read.
Context metadata advertises physical loaded capacity. Inference verifies the
actual SDK instance, canonical key and capacity independently of prospective
load defaults. All downloaded language models remain discoverable,
including ones that cannot serve the configured context yet. A failed inventory
read fails launch explicitly, rather than silently supplying a one-model list.

All local conversations share the sole loaded language-model instance. The relay's
`/v1/models` returns live provider metadata for that instance plus shared display
state. Zero or multiple loaded instances block inference. Terminal `/models`
explicitly loads through `ModelOperations` after confirmation and any memory-warning
acknowledgement. A loaded entry with incompatible settings offers an explicit reload.
The browser shows live shared status; loading still uses terminal `/models` or
`qode load MODEL`. Switching preserves native session IDs and conversation history.

`shared-model/` runs in both native launch modes. It refreshes metadata every two
seconds and before local requests, using the pinned Loader's validated volatile
provider-update mechanism. The pi-ai adapter freezes in-flight calls. The plugin
updates assembled model metadata and the outgoing local route; the relay rechecks
identity/readiness under shared model access and validates explicit per-thread
output and temperature. A change racing request assembly fails visibly without retry. This
integration depends on DeepSeek 0.2.1-rc.5's internal volatile-config API and requires
native tests when upgrading it. No user runtime configuration is rewritten.

The web `ui-model-selection` contribution is replaced by the Qode shared-model
control. Its authenticated `/api/qode/model-state` route uses native Connection
authorization. Existing session model metadata follows the loaded instance; all
local routing remains enforced in shared runtime code, including hidden sessions.
Terminal polling uses the same shared-state formatter. Neither poller loads weights
or sends prompts, and unavailable status clears the old loaded-model label.

Model operations retain their shared phase and SDK progress snapshots. Terminal
loading now renders those in a temporary progress panel, with real percentages
only during loading and indeterminate animation during unload/verification/cleanup.
The plain terminal and `qode load` share the formatting; native web loading still
uses that CLI path, without an in-page progress panel. Presentation polling does
not alter model ownership, cancellation deadlines or uncertain-outcome recovery.

The web presets and headless base mount separate compaction trees. Qode's
`thread-settings/` plugin reads each conversation's validated preferences through
`scripts/thread_settings.py`, snapshots them per turn, and sets native output and
temperature. Its authenticated `/api/qode/thread-settings` route verifies native
session identity before editing a settings-only sidecar.

After native request assembly, an `llm/stream` guard measures the complete admitted
surface. A scoped view of the installed BasicCompactionEngine supplies the chat's
context ceiling and appropriately sized headroom without mutating shared services.
Native compaction owns durable summaries; successful reduction permits bounded
request rebuilding. The guard rejects an uncompactable oversized request before
provider dispatch. Summaries use the currently loaded model after a global switch.
Token counts remain native estimates. This replaces the unsuitable 65,536-token
headroom identified in [the defaults audit](DEFAULTS_AUDIT.md). Provider retry zero
still does not disable native compaction/image recovery workflows.

`model_relay.py` reuses `http_relay.py`. It holds shared access before readiness
checks until request cleanup, preserves valid explicit per-thread output and
temperature (defaulting omitted fields for other callers), and keeps
the upstream fixed. Incoming cloud credentials are discarded. Optional
`QODE_MODEL_API_KEY` authenticates only to the local server. The relay forwards
tool schemas/results without an allowlist. A lost final response retains an
uncertain inference record, even if DeepSeek says the local task was interrupted.

The web process alone holds the browser lease. Headless tasks hold no lifetime
lease and can run concurrently. The parent owns the child process group, forwards
signals, waits for exit, and closes all relay workers. Startup does not load models.

## Shared model settings editor

`model_profiles.py` resolves canonical per-model defaults for inventory, loading,
readiness and provider metadata. `profile_store.py` validates and transactionally
saves user edits with backups and per-model revision checks. Terminal `/model-settings`
uses `profile_editor.py`; native web Settings has a **Local model defaults** page
provided by `scripts/deepseek_runtime/model-settings/`. This local extension is
inserted through the native launch overlay and uses the installed React/slot API.
It has no additional npm dependencies and does not replace the native settings UI.

The web extension registers `/api/qode/model-settings` through native Connection,
which supplies authentication, owner access and Host/Origin checks. Only cataloged
model keys and read/save actions are accepted. A bounded structured-argument Python
bridge calls the same store as terminal. The helper inherits only basic process
environment values; no model request, shell evaluation or permission change occurs.
Helpers are tracked and stopped during disposal. The ten-second helper timeout
bounds file access, not generation. Native Models/provider editing remains separate.

Saving preserves user changes for future loads. It never reloads a model or changes
an existing request's catalog. Terminal `/models` refreshes saved profiles and can
explicitly reload through the coordinator. For web, use `qode load MODEL` for changed
load settings. Provider metadata refreshes automatically. Existing conversations retain saved settings. Numeric
fields in both interfaces use common presets plus custom entry, with explicit save.
GPU offload uses shared percentage display metadata; both editors convert custom
percentages to the existing SDK ratio without changing storage or loading policy.
See [configuration](CONFIGURATION.md#editable-model-defaults) for precedence and fields.

### Local request context

Qode mounts `@deepseek-ai/dsh-time-context` in both host compositions. The pinned
headless base and Minimal web preset otherwise omit it. Standard, PTC and Creator
already mount native clock instances; trusted source metadata deduplicates those
readings at the pre-step boundary. User text resembling a reading cannot suppress
the clock. No new tool schema or permission grant is involved.

With `QODE_TIME_CONTEXT=1` and routed provider `qode-local`, a version-guarded
private patch samples every turn's first step. Later tool steps retain the native
ten-minute refresh interval. The timestamp includes the system-computed weekday.
A validated browser timezone takes precedence; otherwise the process's system
timezone is explicitly identified. Mixed browser timezones retain native
clarification behavior. Rejected or cancelled pre-steps do not add a reading.

Native snapshots and projections remain authoritative. Readings append to the
conversation; earlier timestamps and the system prefix are not rewritten.
The launch catalog matches the loaded SDK template hash to a Qode-managed
instance ID. For the verified Qwen template, the adapter gives trusted
time-context snapshots a tool-response text envelope that preserves the
template's prior user boundary. Replacement routes and unverified templates
keep the original projection until a new launch can verify their template.
Each clock reading reports the time at request preparation.
Other providers retain native refresh and missing-browser-zone behavior. Existing
terminal and web processes need a restart after preserving drafts to adopt the
launch flag and composition. See [clock verification](benchmarks/time-context.md)
and `tests/test_time_context.py` / `tests/test_time_context.mjs` for coverage.

The [November 6 efficiency audit](EFFICIENCY_AUDIT.md) compares measured terminal,
Standard web and PTC payloads, live cache boundaries and thinking behavior with
Codex's documented architecture. It contains proposed experiments, not adopted
runtime changes. Terminal and web share catalog policy but retain different
native instructions; one PTC schema can still embed a large tool SDK.

Before Qode's on-demand loader, controlled captures with the pinned 0.2.1-rc.5 runtime found 26 tool definitions
in the headless profile (21,565 bytes of compact JSON) and 32 in Standard web
(29,761 bytes). Each captured initial turn, follow-up and tool continuation sent
the same complete schema set in `tools`, alongside system instructions and active
history in `messages`. These are JSON sizes, not tokenizer measurements. The model
receives names, descriptions and parameter schemas, not tool implementation code.

Native compaction can shorten active history but does not remove these definitions.
The local OpenAI-compatible completions route does not advertise native tool-update
support; the pinned dispatcher strips deferred-loading flags on that route. Merely
adding `deferLoading` therefore does not reduce its catalog. Request repetition
does not prove repeated prefill computation; LM Studio cache reuse was not measured.
Qode now mounts `scripts/deepseek_runtime/tool-discovery/` through the shared
launch overlay. On demand is the default for headless and Standard web agents;
All tools restores the baseline catalog. Other presets, PTC and subagents keep
their native compositions. Unknown custom tools remain visible; an existing
custom `load_tools` or `search_tools` registration keeps the full catalog without being shadowed.

The plugin filters known optional schemas and their matching prompt sections in
the native `system-prompt/assemble` waterfall, before header persistence and
token accounting. Required instructions, runtime contexts and native skill
loading remain intact. The six built-in core tools are `read`, `skill`,
`web_search`, `web_fetch`, `search_tools` and the compatible `load_tools` loader.
Coding and jobs, planning, images, structured questions and presentation now join
the existing browsing/goals/delegation/scheduling bundles. Job instructions travel
with the coding tools. Active plan restrictions and general web file-link rules
remain in the prompt. Only the exact pinned native `present` usage paragraph is
deferred; unrecognized text is preserved.

`search.mjs` ranks registered names/descriptions and curated group keywords locally.
A 1-256 character query selects at most two matches; exact tool names resolve to
their bundle (or report an already-visible tool). It loads matching bundles during
the same call, without remote search, another model, or implementation/schema text
in its index. Empty, invalid and unmatched queries do not expand the catalog.
`load_tools` offers explicit group selection. Both share one activation path and
native session projection, so concurrent selections and repeated loading preserve
the union without granting execution rights. A monotonic native guard rejects
direct calls absent from the admitted header, including calls issued in the same
batch as discovery. Workflow nested dispatch and native permissions stay upstream.

Selections use `appendPluginRecord` and a validated host-only session projection;
arbitrary custom required event types would break native resume. Missing records
permit rediscovery, including after native format migration. No second history
store or source patch is involved. The reader remains mounted in eager mode so
rollback preserves existing histories and selection records. Per-turn preferences
are shared with context enforcement and refresh on the next idle/turn boundary.
Loaded definitions still accompany subsequent Chat Completions requests. Adding
schemas may invalidate the local template prefix; no append-only cache behavior
or latency gain is assumed. Native-provider tests and live-model results must be
reported separately.

### Retrieval loops and tool output

Native `web_search` and `web_fetch` remain in the core catalog. The shared
`web-search/` plugin registers the `qode-bing-rss` search provider through
`ctx.web.registerSearchProvider`; the launch overlay selects it alongside native
anonymous HTTP fetch (`http`). It retrieves Bing RSS through `ctx.web.fetch`, then
uses the bounded Python RSS parser to return titles, source URLs, snippets and
available dates. It creates no browser worker or auxiliary model request and
requires no search API key. See [web research](WEB_RESEARCH.md) for limits and
verification. Installed native dependencies and the runtime lock are unchanged.

The `browsing` discovery group now holds interactive `browser` and its matching
instructions. Existing saved group names remain readable; saved selections keep
their scope. Default instructions prefer search/fetch for factual research and
reserve browser tools for interaction, sign-in, screenshots or JavaScript content.
All tools/PTC/custom compositions retain their existing catalog policy. Browser
actions and permissions remain unchanged. Native web settings still own explicit
provider changes; no search-provider retry or fallback is added.

The shared `retrieval-policy/` plugin observes native tool results for each
local-provider agent. It recognizes browser search/open, web search/fetch and
recognizable shell HTTP commands. It compares normalized requests and source
URL sets. Tool errors, HTTP status codes, empty search results and narrowly
recognized error-only responses can signal a failed retrieval. A bounded
per-turn history of recent signatures keeps the comparison small.

The model receives a short observation after repeated successes, repeated or
consecutive failures, or a search returning an earlier set of URLs. The native
loop admits the next model decision as usual. A model can follow a lead for as
many retrievals as the question warrants, or answer with a supported partial
result. Execution, permissions, cancellation and session storage remain native.
The bundled [research skill](../scripts/deepseek_runtime/skills/research/SKILL.md)
provides the on-demand research method in both launch compositions.

The plugin mounts the pinned native `dsh-spill-policy` at `maxInlineTokens: 2048`.
Native storage retains the complete formatted result while model-facing content
gets a head/tail preview and a real retrieval locator. Canonical tool values and
PTC program access remain intact; native paginated `read` is exempt. Native policy
keeps the original content and logs a warning if safe spilling/pricing fails, so
this is not an absolute request-size guarantee. It does not shrink older tool
results already in a saved conversation. Test fixtures verify both native launch
compositions, private recoverable output, feedback on repeated results, extended
retrieval sequences and recovery after failures. Live-model answer quality remains separate.

`retrieval-policy/web-images.mjs` installs an outer post-execution projection
after native spill registration. It waits for native acceptance and spill
retention, then omits complete base64 data-image destinations only from text
blocks of successful, top-level local-provider HTML fetches. Alt labels and
titles remain. HTTP/FTP URL spans, canonical values, existing additional
contexts, full spill bytes and locators remain unchanged. Code-bearing HTML is
excluded as a whole because a retained tail can lose its opening code fence.
Blocked/error results, non-HTML results, nested dispatch and value-replacement
decisions are excluded. Clipped image destinations and previously omitted facts
are not reconstructed. Controlled tests cover native terminal and Standard web;
they establish projection preservation, not live latency or answer quality.

## Narrow private runtime patches

Upstream has a mandatory five-minute provider-idle watchdog and its OpenAI SDK
interprets zero as an immediate timeout. `deepseek_runtime.py` adds an explicit
zero/no-timeout setting to those paths. The provider uses zero; nonzero behavior
is preserved. The Node preload sets HTTP headers/body timeouts to zero while
retaining a ten-second connection timeout. SDK retries are already zero upstream;
the profile also sets agent retry count to zero. Background model-generated
session titles are disabled because that plugin has a separate fixed deadline;
DeepSeek's fallback titles remain available.

A further scoped patch makes native automatic compaction callbacks defer only
for `qode-local` requests when Qode sets `QODE_THREAD_CONTEXT=1`. This covers both
headless and separately constructed web preset engines, preserving automatic
compaction for other native providers. Qode's per-thread guard then owns automatic
triggering while retaining the native compaction implementation and history format.
Native manual compaction delegates through the same scoped conversation policy,
using the current loaded model and preserving native maintenance, cancellation
and history ownership. A scoped marker prevents recursive delegation.
Both paths compute the checkpoint allowance when DSH assembles the selected
history and its maintenance instruction. Qode prices these messages with the
native meter and adds the current measured envelope overhead for the tool
schemas. The allowance is the positive difference between the effective chat
window and that estimated input. The effective window is the smaller of the
chat setting and the verified loaded instance context. The installed LM Studio
model descriptor supplies a context window without a separate output ceiling.
The provider's reported token use is authoritative after generation. Generation
can stop naturally sooner, and reasoning shares the output allowance.

For the loaded model key `qwen3.8-9b-distill`, ordinary terminal and Standard
web conversations use a checkpoint instruction that asks for the active goal,
constraints, decisions, reasons, corrections and unresolved work. The appended
instruction includes source IDs and physical line counts for the selected public
messages. Distill can select up to eight records before writing its narrative.
`KEEP msg:8` selects a short original. `KEEP msg:8 LINES 2-4` selects one
contiguous passage of up to 640 UTF-16 units within a public text block.
Line numbers start at one and include tool wrappers. A selector can add
`replaces msg:3` with an optional earlier line range. Qode can resolve that
predecessor from a unique verified record, a selected original or a reachable
compacted original. For multiple earlier fields the selector can specify the
range. `KEEP msg:8 "literal passage"` and the original `EVIDENCE` syntax also
select an exact substring within a long line. Qode accepts an exact record only when its quoted text
occurs in an eligible original.
Records carry the speaker or tool role. A successful native file read can also
supply its linked path and line range. A correction can cite the exact earlier
statement. Verification covers the wording and provenance. Choosing the right
field, unit or conclusion still depends on the model.

A bounded fallback can retain up to three direct user constraints or explicit
user corrections from the latest 64 eligible user messages. It quotes the
original wording and stated reason. Approval gates qualify. Bare permission
grants, tool text, quoted examples and hypothetical instructions do not.
Implicit correction links require one earlier user source with matching topic
and literal former value in the same sentence. Checking that match stops at
256 sources or 256 KiB of text; uncertainty leaves the correction unlinked.
Explicit references also require an eligible original and matching former value.
The `retention` field identifies automatically retained user evidence. A budgeted
frame prioritizes current host-selected constraints and up to three recent
retained user records before unrelated observations. Matched evaluations can
report distinct model and host selections and how many of each fit the frame.

If the full verified checkpoint would exceed the selected region's native price,
Qode packs it before DSH's shrink check. It prices the complete frame, including
an existing archive locator. The model keeps its dynamic generation allowance.
Packing preserves complete quotations and their linked predecessor records as
a group. It gives the current selection order priority over older records and
reserves space for the goal and latest decision reason when they fit. A shortened
narrative ends at a complete sentence. Omitted source messages remain available
through `checkpoint_read`. If even the frame and lookup hint cannot fit, native
recovery still applies.

The maintenance prompt can abbreviate an older successful read, grep or glob
when a later call repeats the same arguments and text. It keeps the later result
in full and prices the projected input before reserving generation tokens.
Ordinary direct Distill requests abbreviate qualifying observations from a
completed turn once a later direct user message enters the journal. Within
that completed turn the newest witness remains in full. The projection also
supports a read wholly covered by a later read with identical rows and a
successful, content-addressed manifest check. The provider must receive the
exact original text under a unique tool-call ID for substitution. The native
journal retains each original, retrievable by its `msg:N` before compaction.
The selected witnesses stay fixed through subsequent steps in the open turn.

For later questions, Qode follows committed native compaction replacements to
the original public messages. Exact message IDs, unambiguous filenames and
unique keyword matches can supply a short attributed passage when the chat
has room. The native tool `checkpoint_read` also accepts a literal query or a
message reference. A literal query searches message text and verified read
filenames. It returns up to three matching originals in ascending native
event order, one per message. A query's `next_offset` counts matching results.
Pass it back with the same literal to read the next page. A `ref` offset counts
UTF-16 units within that exact message. Results stay scoped to the invoking
conversation. A new computation or an external file change requires its own
evidence. [Comparison protocol](benchmarks/checkpoint-retention.md)

In the same direct Distill compositions, a completed public user or assistant
message with an explicit change of approach can publish a
`plugin:qode/task-boundary` record in the native journal. Each entry carries
its source event sequence, kind, UTF-16 character offset and a verbatim passage up to 480 characters. The offset and quotation
are checked against the still-visible original before lookup, which also identifies the speaker. A decision,
abandoned attempt, stated investigation result or attempt outcome can supply a
boundary. A closely following, explicit reason can join the passage. Earlier
versions remain in conversation order. The recorder skips tool output,
inherited messages, code fences and quoted lines. Its English sentence
patterns can miss implicit transitions. Eligible native source messages
reconstruct the index when a journal lacks a boundary record.

The latest three boundaries from a successfully compacted span may appear in
its checkpoint. Earlier boundaries remain searchable through `checkpoint_read`
with `boundary` set to a case-insensitive topic phrase or `*`. Pages contain
up to three records, newest first. Pass the returned `next_offset` to read an
older page. A `ref` lookup can open a source from an active boundary before
compaction. The source directory, projection and boundary finder use local
native state and the existing maintenance budget. They add no generation call.
When a later correction quotes part of one previously verified field, Qode
retains the full earlier field as the link. Ambiguous subquotes stay unlinked.

Only a native compaction call can send this reservation. Its local relay
issues an ephemeral key through an inherited pipe. The private adapter
authenticates the exact request, window and input estimate. The relay verifies
the model and physical capacity, consumes the nonce once, and forwards the
signed request body without the local envelope. Ordinary replies retain their
existing sampling controls and output validation.

If the selected input fills the window, the provider reports context overflow,
or the summary ends at its output limit or has no text, Qode writes the
selected user, assistant-visible and tool content to a native private source
file. A completed summary that fails DSH's shrink check gets one attempt using
this same archival method. Files under the native home's `compaction-sources`
directory use DSH's session-scoped names and 0600 permissions. Only complete
files match the archive pattern. Later checkpoints retain a directory locator
from private storage, so the model can use glob to find older archives after
reopening. Each numbered record has a line range in the file's index. A
continuation can use native read or grep under the session's existing
permissions. The file and directory entries are synced before DSH commits
the locator. Partial model output never
becomes the checkpoint. DSH still owns shrink validation, atomic replacement,
cancellation and replay. Transport and storage failures preserve the original
history for a later attempt in the same session.

The per-chat settings plugin snapshots reasoning with the other generation
settings. LM Studio capabilities come from the exact loaded descriptor. The
native pi-ai effort mapping omits the parameter for Model default, sends
`reasoning_effort: "none"` for Off and maps the binary On choice to
`"medium"`. Graded choices retain the model's advertised values.

The pinned adapter passes an optional request callback to pi-ai for Qode's local
Chat Completions route. During a budgeted native agent call, the callback adds
`thinking_budget_tokens` to that request. The relay rechecks the loaded model
and the total output limit before forwarding. Native compaction and other
auxiliary requests use their normal provider settings. Existing private
installations can acquire the updated patch through `qode harness configure`.

Patches validate expected source text and package identity before writing, are
idempotent, and apply only to Qode's private installation. They never modify a
user's global runtime. Reinstalling applies them again. They do not change tool
permissions. Telemetry is disabled with DeepSeek's supported environment switch.

## Foundation observations and native controls

The guarded local Chat Completions adapter composes the existing reasoning hook
with an explicit diagnostics payload scope. The relay removes private metadata
before admission/upstream forwarding. Numerical snapshots correlate by session,
turn and request identity, never arrival order. Native context lifecycle events
share the v1 diagnostics contract. Terminal Details and authenticated web routes
consume it without owning history or permissions.

Native `/context`, `/compact` and `/tools-reset` use the existing command service.
Terminal control adopts only idle ordinary sessions under native writer leases,
refuses unfinished/queued work and pending calls, and preserves cancellation and
durable compaction progress. The compaction policy and estimated token basis are
unchanged. No unvalidated tokenizer/template projection was promoted.

Evaluation's `native_state_dir` isolates histories and sidecars while ModelRelay
retains the production state directory for locks and reservations. Skill preflight
reuses the pinned native registry/parser and the evaluator's report reader.
Only explicit terminal session skill-list and skill-check commands mount the
inspection service.
See [contracts, commands and limits](FOUNDATION.md) and
[skill metadata/coverage](SKILL_PREFLIGHT.md).

## Interfaces and limitations

Model request completion uses native terminal events and Chat Completions finish
reasons. A downstream disconnect after a known end does not create an unresolved
inference record. Startup/admission and model commands can reconcile stale records
using same-server SDK idle/queue state under exclusive access. See
[inference ownership and recovery](CONFIGURATION.md) for the retained failure cases.

Current clients inspect the legacy frontend lock with a shared probe. Simultaneous
terminal/web admission checks can overlap; a running legacy interface's exclusive
lock still blocks both. The separate model-access lock continues to exclude model
changes during active inference.

`qode` opens the terminal frontend in `terminal_chat.py`, using the full-screen
`terminal_screen.py` layout where supported. Each message
uses the shared launch/provider path with native JSON events and continues the
returned session ID on the next turn. `/new` drops only the current session selection;
`/resume ID` defers native validation until the next message. `/session` reports
the identity, `/models` selects from shared inventory, `/settings` edits chat preferences; `/model-settings` saves per-model
defaults, `/permissions` selects native sandbox/approval presets, `/status` reports configuration,
and `/help`/`/exit` control the UI.
The full-screen `/` menu filters supported commands, accepts arrow-key selection,
uses Enter to run or Tab to fill, and closes with Esc. `/resume` waits for an ID;
`/quit` aliases `/exit`. Help and input validation use the same command registry
as the picker. Unknown commands, including `/plan`, never become model requests.
Command discovery does not change permissions. Only the explicit `/permissions`
selection or approval response changes the native permission decision.
Startup shows the caller's directory and configured selection without starting
inference. Redirected stdin requires the explicit one-shot `qode chat` command.
Pinned prompt_toolkit handles the composer, keyboard decoding and resize on a
rendering thread; the existing chat/launch loop retains main-thread signal ownership.
Mouse reporting distinguishes conversation wheel events from keyboard history.
`terminal_scroll.py` routes wheel events to the conversation viewport, ignores
them over editable fields, and overrides coordinate-free wheel-to-arrow fallback.
It preserves keyboard focus, drafts and read position during new output. Pickers,
value entry and undersized layouts ignore wheel scrolling; Up/Down controls remain
native keyboard operations. This is terminal presentation only; the native web
composer, shared runtime and plain fallback retain their existing input handling.
Drafts remain editable during tasks but cannot be submitted until cleanup completes.
UI input history is memory-only; no separate conversation store or tools
implementation is introduced. `qode --plain` and missing dependencies/unsupported
terminals retain the readline scrollback fallback. Explicit setup owns dependency
installation; see [terminal design](TERMINAL_DESIGN.md).

Typed terminal transcript entries distinguish speakers from system notices,
errors and tool activity. Model loading occupies a separate bordered panel.
F2 reveals detailed browser startup URLs; normal startup uses a short notice.
The terminal uses one width-aware phase/counter row and a consistent message
gutter. Native tool starts/results supply bounded action summaries and identified
outcomes; full arguments remain in F2 details. A task timing footer measures the
terminal turn through cleanup and preserves its actual outcome. These are terminal
presentation changes; native web retains its own tools/process/duration views.
The web-only `interface-presentation` plugin styles native chat flow attributes
with speaker labels, smaller activity text and separate notice borders. It does
not replace native components, event ownership or controls. See terminal design
for typography, color and resize behavior.
Activity framing belongs to the native settled-turn disclosure button. Its empty
live wrapper has no caption, padding or border, preserving native collapse/layout
behavior during generation.

The pinned web chat adapter emits each reasoning part as a sibling of tool
groups in transcript order. Standard and Detailed views show its Markdown body
on separate lines. Compact retains a disclosure. Successful, failed and stopped
turns follow the native collapse timing preference. The default folds activity
at completion. The final answer and terminal error render outside the fold.
Manual reopening, Verbose mode and native handling of interleaved user input
continue through the chat renderer, including when it displays saved history.

`process_output.py` drains both child pipes through selectors, caps individual
lines at 1 MiB and decodes split UTF-8 only at line boundaries. Invalid/oversized
events stop the owned child with normal cleanup and an explicit error. The UI
sanitizes terminal controls in events and diagnostics. Native JSON text events arrive
at committed steps. The shared `task-progress` plugin additionally observes native
`agent/assistant-stream` frames and emits bounded `qode_stream` display events only
for headless JSON launches. It forwards text deltas, never reasoning text or tool
arguments. The terminal renders one provisional assistant entry, then reconciles
it with the committed text/final event without duplicating it. Abandoned attempts
are removed from the full-screen display; plain scrollback marks their text as
discarded. Native interrupted commits remain labeled interrupted. A child exit
without settlement discards its provisional display. Neither display events nor
progress metadata create session records or change native execution.

The same plugin observes step, tool, approval and turn events in both compositions.
The live line pairs an observed search, file or source with the native phase.
Checkpoints record changes between source routes, source reads after a change,
retrieval feedback, and durable compactions or compaction failures. The shared
research prompt requests brief public updates at meaningful changes alongside
existing tool calls. Those updates use normal assistant text and preserve native
transcript ownership. The checkpoint projection retains the latest 16 entries
for the current turn in memory. Its display bound does not alter execution or
retrieval feedback.
Terminal progress is emitted over stdout, separately from the approval socket.
An authenticated native web GET route exposes in-memory per-agent snapshots;
it never resumes or mounts a saved agent. The task-progress client
shows progress for the currently selected native web chat and polls every 500 ms,
aborting polling on selection changes. Counts, phases and last-activity timestamps
come from native events. The UI can show an explicitly reported prefill percentage.
The current OpenAI-compatible transport shows the waiting phase until the
provider emits an event. The approval observer delegates the original decision
unchanged; terminal permission controls retain their private transport.
Web progress uses the native full-width `conversation.input.dock` above the
composer, with the same side clearance and maximum width as the message card.
Its counters wrap independently of the native toolbar. The row opens a native
HTML dialog for diagnostics and JSON export. Ended turns show the
observed turn duration. Running turns show time since the last activity. Chat
timers use days, hours, minutes and seconds as needed. Performance details keep
millisecond precision, and the JSON snapshot carries the original timings.
Settings/model controls use the native model-text collapse variables. The model
popover includes full status and switching instructions. Both popovers use opaque theme backgrounds
and support Escape without submitting the composer draft. Chat settings resets
its loading state before reopening and restores focus to its toolbar button.

The final event restores a truncated answer within the line limit.
Ctrl+C forwards to the native process group and returns
to the prompt after cleanup. SIGTERM exits the terminal after cleanup. Session
identity survives failed/interrupted turns; uncertain provider reservations remain
unresolved until the existing recovery workflow verifies them. Idle chat owns no
browser or inference lease. Each turn has a new process/catalog snapshot. Native
headless installs the terminal's explicit model selection into the existing agent
context, preserving earlier messages and recording the native model-change notice.
No additional native runtime patch or conversation store is required.

The terminal has no interactive question answerer or attachments. `/chats` and Left
Arrow on empty idle input select compatible saved terminal sessions by workspace,
show a bounded text preview and route the next task to that workspace. The model
selection stays unchanged. Native persistence remains authoritative; history reads
never mount user plugins or invoke inference. See [terminal design](TERMINAL_DESIGN.md)
for read limits and native profile exclusions.

### Native permissions and terminal approvals

Interactive `/permissions` reads DeepSeek's native catalog, currently Read only,
Workspace write and Full access. Full access retains explicit confirmation. An
existing conversation changes through native `/permission` command execution and
flushes native persistence before reporting success. A choice before the first
message applies when the conversation is created. `/new` discards that pending
choice and uses the native default. Reading the menu creates no conversation and
sends no model request. This does not change the global default or another session.
Web continues to use its existing native picker and approval service.

The repository's `terminal-control` plugin answers native `approval/request`
events over a private inherited Unix socket. It reports the native tool name,
session/call identity, reason and correlated tool arguments. Model stdout and tool
output cannot generate a control event. The terminal offers Reject (default) or
Allow once; Esc rejects and Ctrl+C interrupts the task. The native service owns
grant scope, audit events and execution. Lost/invalid answers never become approval.
There is no new tool allowlist, prompt filter or network policy.

The main thread owns decisions and signals. A control reader can withdraw a prompt
while the UI is active; a separate bounded pipe reader keeps stdout/stderr draining.
Control frames are limited to 256 KiB and pending display output to 4 MiB. Display
failure reports unavailable approval rather than approving an incomplete action.
The initial control handshake and idle permission operation each have a 15-second
bound. Generation and human approval have no total deadline. Cleanup still follows
the existing owned-process and unresolved-inference rules.

Idle changes use a short native composition with headless startup/runner disabled,
then acquire the native session writer through resume. They reject incompatible
web/child sessions, different workspaces and unfinished turns. One-shot CLI tasks
have no interactive approval answerer and retain native fail-closed behavior.

### Browser and one-shot tasks

The shared launch overlay mounts Qode's `browser` tool in terminal and web, plus a
web-only authenticated Browser panel. A private worker owns the dedicated Chrome
profile independently of native per-turn processes. Headless is the default;
explicit headed launch uses a Linux display. Native approval services handle agent
interactions. See [browser architecture and limits](BROWSER.md).

Interactive `qode` asynchronously ensures one native browser server is running;
`--no-web` opts out. `qode web` opens that existing authenticated loopback app or
starts it, then exits. The managed server survives the terminal. `qode web --status`
reports its owner/address and `qode web --stop` explicitly closes it when inference
is idle. `--foreground` retains the previous dedicated-process lifecycle. The
supervisor reuses the existing launch path and pinned native browser opener; it
adds no alternative browser frontend or agent. Readiness checks the owned process
and native token/cookie exchange. Errors leave the terminal usable, and existing
listeners are preserved. This does not restore source watching or automatic reload.
See [configuration](CONFIGURATION.md) for private records, limits and precedence.

`qode web` opens DeepSeek's authenticated loopback web app. Open the
complete tokenized address printed by DeepSeek. The browser exchanges that token
for a cookie. Choose a workspace there; terminal tasks use the invoking directory.

`qode chat "task"` runs one headless task and prints the final answer. Upstream
streams reasoning diagnostics to stderr. `qode resume ID --prompt "continue"`
continues a native DeepSeek session; `qode resume` or `qode /resume` opens terminal
history. Adding an ID selects that session before the first terminal message.
Use the web composer for attachments. There is no CLI attachment mapping in
this integration. Unknown Codex session IDs are not
converted to DeepSeek sessions. The native headless runner also rejects sessions
carrying a web agent preset; shared history storage does not establish cross-profile
resume compatibility. Legacy histories remain on disk.

The previous custom browser, reload supervisor, Codex RPC/Responses adapter,
branding patches, and build tooling were retired. The old browser permission and
network controls are not DeepSeek controls. The relay coordinates only its own
requests; it does not constrain native tools, user-added providers, or process-wide
network access. There is no automatic hosted-model fallback.

## References

- [Native launch profiles](https://github.com/deepseek-ai/deepseek-harness/blob/master/apps/cli/reference/README.md)
- [Headless events and native session continuation](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/bundle/headless/README.md)
- [Provider configuration](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/user/guide/providers.md)
- [Plugin architecture](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/architecture.md)

Implementation decisions were checked against the installed 0.2.1-rc.5 package;
upstream master documentation can change independently.

## Explicit per-chat Coding catalog

`tool_catalog: coding` seeds the coding bundle at each on-demand assembly before
native header persistence. It adds no planning or browser tools. General uses the
absence of this optional setting and retains its original payload. Catalog
selection creates no tool-selection records; returning to General preserves
previously discovered native selections and history. Both shared editors expose
the per-chat choice. Eager, PTC and unsupported presets retain native behavior.
General already has text web search/fetch, so a Research choice adds no capability.
Native headless and Standard-web verification and the measured acceptance are
recorded in [the Coding catalog report](benchmarks/efficiency-catalog.md).
