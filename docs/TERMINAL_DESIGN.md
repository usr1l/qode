# Qode terminal design

## Reference study

The [Codex CLI reference](https://learn.chatgpt.com/docs/codex/cli) shows a compact
model/directory header, a prominent composer and contextual shortcut hints. Qode
adopts that hierarchy: orientation first, conversation next, input always available.

[Claude Code's interactive controls](https://code.claude.com/docs/en/interactive-mode)
pair multiline input with interruption, transcript navigation and command discovery.
Its [status-line design](https://code.claude.com/docs/en/statusline) keeps session
context near the composer. Qode adopts persistent status, keyboard-first editing
and an expandable detail layer. These are design references, not copied source,
logos or claims of equivalent features.

## Implemented skeleton

The full-screen layout has four regions:

1. A compact Qode/DeepSeek header with current model selection, configured context
   and the caller's workspace. Cached weight identity can label a generated load
   alias; no inventory request, model load or prompt runs to draw the header.
2. A bordered, scrollable conversation with explicit You/Assistant labels and a
   consistent inner gutter. Labels and message bodies align; presentation never
   adds a first-line-only indent or a repeated prompt marker to saved messages. System
   notices, warnings, errors and tool activity have separate labeled blocks; adjacent notices
   share a heading. Message contents cannot select their role or formatting.
   Tool names and
   outcomes remain visible; F2 toggles arguments, session IDs and routine diagnostics.
   Errors and refusal results remain visible. The empty state exposes real commands.
3. One status row showing readiness or the current native phase and elapsed task time.
   During work it also shows step, request and completed/failed-tool counts. Labels
   shorten and lower-priority metadata yields space at smaller widths. Activity age
   and the full session identity appear when space permits; idle mode retains a
   short session identity. F2 exposes session/argument/startup details in the transcript.
   Silent model waits retain their phase.
   It does not invent token percentages, throughput, connected state or approval mode.
4. A bordered multiline composer and keyboard help. Enter submits, Ctrl+J or
   Alt+Enter adds a line, `/` opens command discovery, and bracketed paste preserves
   newlines. Input drafted during work remains editable and is sent only by pressing
   Enter after the current task settles. There is no automatic message queue.

Use the terminal's default background/foreground, bold speaker labels, cyan input
and user accents, muted system notices, blue tool activity and red errors. Model
activity uses an amber border. NO_COLOR removes color; labels, indentation and
frames retain the hierarchy. Font sizes belong to the terminal application.
Do not assume a dark background or encode
status only through color. Keep decoration subordinate to text and workspace context.

The mouse wheel over Conversation scrolls that pane without selecting prompt
history or moving keyboard focus. The composer ignores wheel events; Up/Down
retain keyboard history and multiline navigation. Coordinate-free wheel events
also scroll Conversation. Scrolling upward pauses following incoming output;
scrolling back to the bottom or Ctrl+End follows the latest entry. Pickers and
settings fields ignore wheel events. Native prompt_toolkit mouse reporting prevents
the terminal's alternate-screen wheel-to-arrow translation. Selection of terminal
text may require the terminal application's selection modifier, usually Shift.
Page Up/Down also scroll the conversation. Below
48 columns or the layout's minimum height, show resize guidance, retain the draft and block submission
of hidden input. Ctrl+C can still stop work; Ctrl+D exits with an empty idle input.
The render buffer is bounded; native persisted history remains authoritative.

Assistant response text updates live inside one `Assistant (streaming)` block.
Native settlement replaces that block with the committed text; the final event
can correct a bounded preview without appending a second answer. Failed attempts
are removed; an interrupted native commit retains an interruption label. Plain
scrollback streams immediately and marks discarded/interrupted output, since it
cannot erase earlier lines. Reasoning activity changes the progress label without
printing reasoning text. Live updates preserve draft input, indentation, scrolling
and resize handling. Native web already streams replies and adds per-chat progress
above its Chat settings control. Model loading retains its separate activity panel.

Tool calls enter the activity block when their native start event arrives. Bounded
summaries show search queries, page hosts/paths, file paths, search patterns or
command descriptions for known tools. URL credentials, query strings and fragments
are omitted from these short labels; full native arguments stay in F2 details.
Unknown tools show their name without guessing an action. Results use native call
IDs to retain their tool name even when parallel operations finish out of order.
No inferred reasoning, fabricated percentage or tool action is added.

After cleanup, each task gets one timing footer, such as `Worked for 5m 32s`.
Interrupted, failed, blocked, output-limited and unverified outcomes use distinct
labels. Time is measured on the terminal's monotonic clock from task dispatch
through cleanup, including approvals and tools. It is task duration, not a
generation-speed measurement. The native session remains authoritative; timing
footers are display metadata for the current terminal, not a second history store.
The web retains its existing native process disclosure and duration.

## Slash commands

Typing `/` at the beginning of a single-line input opens the supported commands
with descriptions. The menu filters by command-name prefix. Up/Down moves and
wraps the selection; Enter runs it, Tab inserts it without executing, and Esc
closes the menu without deleting input. Editing the command name reopens it.
An argument-taking command such as `/resume` fills the name and a trailing space;
the user supplies its ID and presses Enter. `/quit` resolves to `/exit`.
Unknown prefixes show an explicit no-match message. `/plan` is not supported.

The selected row remains visible when the list shrinks in short windows. The menu
does not intercept arrow keys inside arguments or multiline messages. Hidden
choices cannot be accepted, and Enter cannot run a command during an active task.
Browsing and completion do not call a model or change any runtime permissions.
The plain fallback accepts the same commands and validates their arguments, with
`/help` for command discovery. Model selection uses the shared setup-style menu.

`/models` temporarily replaces the composer with a selectable list. Readable names,
precision and variant tags stay visible, with a check for the current model and a
short marker for unloaded choices. Up/Down selects, Enter confirms, and Esc cancels.
Choices do not become transcript entries; the draft is retained. The selected row
remains visible on resize and hidden choices cannot be confirmed. Technical
inventory remains available through `qode models` and `qode models --details`.
Shared labels and ordering also feed the native web model picker.

An already-loaded selection is verified before updating the terminal header and
next-turn model. Choosing an unloaded model opens an explicit load confirmation,
defaulting to Cancel, followed by any memory warnings. Existing shared lifecycle
operations perform loading, cancellation and recovery. A failed load never becomes
a successful selection. Changing models retains the current native session ID.

During model operations, a separate bordered Model activity panel above the composer shows the target,
phase, elapsed time and loading progress. Only the SDK's finite 0-to-1 loading
fraction produces a percentage. Other active phases animate without inventing
completion estimates. Verification replaces the loading bar even after 100%; the
operation must succeed before the header changes. Cancellation keeps its indicator
through the existing bounded cleanup. Drafts remain editable, while submission stays
blocked until the operation settles. Resize includes the panel in required height.

## Model defaults

`/model-settings` uses the same per-model fields and transactional store as native web.
Selecting a numeric field opens a dedicated value editor with the current value,
type and limits. Enter validates the entry and updates only the draft; invalid
input remains editable with an inline error. Blank Enter or Esc keeps the value,
and Ctrl+U clears the entry. The settings menu retains the selected row after
editing. Only its explicit save action persists the draft.

`terminal_field.py` owns the temporary editor, focus, keyboard bindings and
shutdown cleanup. Its buffer does not touch the chat draft, transcript or input
history. Resize preserves the entry and blocks submission while hidden; cancel
remains available. The plain fallback uses the same parser and retries invalid
input. Numeric token counts use full integers, not K suffixes. The browser keeps
its native numeric controls and the shared model-profile save behavior.
`/settings` edits per-chat context, output, temperature and tool-loading preferences.

Routine browser startup displays a short System notice. F2 reveals the full
authenticated URL and startup instructions without placing that URL among chat
messages by default. Errors remain visible. Prose wraps at word boundaries and
reflows on resize. Fenced code, intentional leading indentation and literal long
paths retain their content; structural gutters keep soft-wrapped lines aligned.

## Saved chats

Left Arrow with empty idle input, or `/chats`, opens an expanded grouped picker.
Current-workspace chats appear first; each group shows its complete workspace path.
Up/Down and Enter open a chat, Esc preserves the current conversation, and New
conversation clears only the current view/selection. Normal Left Arrow editing
continues when a draft exists. Short viewports cannot accept a hidden workspace.

Opening displays recent user/assistant text and changes the explicit child workspace
for the next task. The current model remains selected. This reads DeepSeek history
through its pinned persistence API without mounting an agent or user plugins. It
uses existing cached titles as optional hints and never repairs or rewrites them.
It does not invent task-status counts. Web-preset, child and forked sessions are
excluded because the native headless runner rejects them. Native web retains its
own picker over the same storage and its own compatibility rules.

The adapter bounds list results to 200 recently created compatible sessions, log
files to 8 MiB, previews to 60 messages/100,000 characters, and subprocess time to
eight seconds. The native adapter uses a 128 MiB JS heap limit and six-second abort
signal. These are display/read limits, not limits on native continuation. Custom
history roots or encodings, attachment and tool replay are outside this picker.

## Implementation boundary

`terminal_screen.py` owns layout, editing and rendering through pinned
[prompt_toolkit](https://python-prompt-toolkit.readthedocs.io/en/master/pages/full_screen_apps.html).
The screen runs on a rendering thread; `terminal_chat.py` keeps the same synchronous
chat loop on the main thread. DeepSeek launching, signal forwarding, reservations,
provider cleanup and session persistence retain their existing owners. UI callbacks
submit input or request the existing SIGINT path; they never execute tools.
`terminal_commands.py` defines command names, descriptions, aliases and required
arguments for the picker, help text and dispatch validation. Handlers remain in
the shared terminal chat loop, so full-screen and plain input perform the same
operations. Native web retains its own controls; this picker changes terminal
interaction only and does not introduce a new application or model capability.

`terminal_picker.py` owns temporary choice rendering and keyboard state, reusing
the shared menu wrapping/viewport calculation. `model_picker.py` owns the selection
workflow over the shared catalog, readiness checks and model operations. Renderer
shutdown unblocks pending choices. `deepseek_launch.py` accepts the terminal's
explicit client selection so the active-model journal cannot overwrite it.
`model_progress.py` formats operation evidence for the full-screen panel, plain
terminal and CLI. `terminal_progress.py` owns the full-screen presentation. The
shared poller supplies phase transitions immediately and refreshes progress roughly
three times per second. No loading lifecycle, timeout or permission policy changes.

Pinned, hash-checked Python wheels install into ignored
`scripts/terminal_runtime/vendor/` during explicit setup. Startup never installs
packages. `qode --plain`, unsupported terminals and missing terminal dependencies
use the simple scrollback interface. No global Python packages are changed.

`terminal_transcript.py` renders typed display entries and line styles; it never
infers speaker identity from message contents. Native web retains DeepSeek's
components and adds a private `interface-presentation` client plugin. Stable
`data-chat-flow-kind` attributes distinguish speakers, process groups and notices
without replacing renderers or changing disclosure, permission or input handling.
Chat text uses 15px, activity/notices 13px and captions 11px. The terminal and web
share this hierarchy while retaining controls appropriate to their interfaces.

## Expansion points

The transcript, header, composer and status row can evolve independently of the
agent loop. Native interactive questions, full rich-history rendering,
Markdown/code rendering and token-level streaming need their own runtime/UI work.
Do not add decorative controls for capabilities that are not implemented. Keep
native web/headless session compatibility limits explicit.

## Permissions and approval interaction

`/permissions` presents the native preset catalog through the existing picker.
`terminal_control.py` reads or saves native session policy without invoking a
model; `terminal_permissions.py` owns labels, confirmation and approval display.
The current conversation keeps its saved policy on resume. An unstarted selection
is temporary until the first message, and `/new` restores the native default.

During a native escalation, the full-screen picker expands to show the complete
action details with scrolling. Reject is selected initially. Up/Down changes the
answer, Enter confirms, Esc rejects, and Ctrl+C uses the existing task interruption
path. Page Up/Down and Home/End navigate long details. A terminal too small to
show the controls cannot accept a hidden choice. Closing or withdrawing the prompt
cannot grant the request, and the unsent chat draft survives the modal.

Plain terminals use the same action details and native outcomes, with keyboard or
numbered choices. Withdrawal also clears buffered approval input so it cannot
become a later chat message. Approval transport stays separate from ordinary child
stdout/stderr; the UI never executes the action itself. Native web controls and
sandbox enforcement remain owned by DeepSeek.
