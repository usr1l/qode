# Qode

Qode connects **DeepSeek Harness** to local models served by LM Studio. DeepSeek
provides the agent interface, tools, permissions, workspace selection, attachments
and conversations. Qode manages setup, server startup, model loading, memory
assessment and coordinated access to the model.

`qode` opens terminal chat and starts DeepSeek's native local browser server in
the background. `qode web` opens that same server. `qode chat "task"` runs a one-shot task.
Both interfaces use the same DeepSeek runtime and Qode model services. No
DeepSeek account or hosted model is needed for Qode's configured local provider.

## Requirements

- Linux Bash, Python 3.10+ with pip for setup, Linux Node 22.19+ and npm, including inside WSL2.
- LM Studio installed on the selected inference host, with its local server
  enabled and a downloaded model available before loading.
- Enough RAM/VRAM for the selected model, context and concurrent predictions.
- For website browsing, an installed Linux Chrome/Chromium. Headless browsing needs
  no desktop; visible windows require a Linux display, such as WSLg under WSL2.

Windows-hosted inference with Qode in WSL2 has been exercised. Clean native Linux
installation and native Linux GPU inference remain unverified. The Python
application does not run natively on Windows.

## Install

In a Linux or Ubuntu/WSL terminal, from a fresh clone:

```bash
./setup.sh
```

This checks prerequisites, installs locked LM Studio SDK and browser-control dependencies and a private
DeepSeek Harness distribution, then begins setup. Missing prerequisites receive
platform-specific instructions. It does not download models automatically.

To split installation from configuration:

```bash
./setup.sh --check
./setup.sh --no-setup
./qode setup
```

DeepSeek Harness 0.2.1-rc.5 is the tested developer-preview release. The private
installation lives under `~/.local/share/qode/deepseek`. Its source/license and
Qode's narrow timeout patches are described in
[DEEPSEEK_RUNTIME.md](docs/DEEPSEEK_RUNTIME.md). Runtime startup never installs or
upgrades dependencies. Existing Codex installations are not replaced.

## Prepare LM Studio

Setup verifies an already-running server. Installing and starting LM Studio on
its host is a separate step.

### Native Linux inference

Run in the Linux terminal on the same machine as LM Studio:

```bash
lms server start --port 1234 --bind 127.0.0.1
```

Use `http://127.0.0.1:1234/v1` in setup.

### WSL2 with Windows-hosted LM Studio

Install and run LM Studio on **Windows**. Install Qode, Python, Node and npm
inside **Ubuntu/WSL**. Windows owns model files and inference.

Under WSL NAT, discover the Windows host address in the Ubuntu/WSL terminal:

```bash
ip -4 route show default
```

The address after `via` is a connection candidate. Verify it belongs to the
Windows WSL adapter with `Get-NetIPAddress -AddressFamily IPv4` in Windows
PowerShell. Start the server in **Windows PowerShell**, replacing the placeholder:

```powershell
lms server start --port 1234 --bind <Windows-WSL-adapter-IP>
```

If an existing server uses a different bind, stop it explicitly with
`lms server stop` before restarting. Do not run the Linux `lms` executable with a
Windows-only interface address. `EADDRNOTAVAIL` means that address does not belong
to the host running the command, or it has changed.

Use `http://<Windows-WSL-adapter-IP>:1234/v1` in Qode setup. WSL mirrored networking
can behave differently; verify localhost rather than assuming it works. A VPN may
change routing. Recheck the route, Windows listener and configured endpoint. Do
not bypass connection errors by enabling CORS, binding all interfaces, or relaxing
firewall policy.

Once setup has saved the Windows `lms.exe` path, `qode server start` can initiate
that same host-side startup from Ubuntu. It passes the configured IP and port,
then verifies the endpoint. It does not stop an existing server or load a model.

## Guided setup and PATH

Run in Linux/Ubuntu:

```bash
./qode setup
```

The wizard configures the inference host, Linux Node, verified endpoint,
inference-host LM Studio CLI, optional host-memory probe, downloaded model,
context/output limits and DeepSeek installation. Model downloads are an explicit
menu action using the inference host's CLI and its own confirmations. Setup can
finish without a model and explain the remaining step.

The portable starting values are 32K context and 4K output where supported.
GPU offload, slot counts and native presets are optional machine-specific settings;
there is no laptop-specific offload default in a fresh configuration. Models can
have their own saved defaults; otherwise they inherit the global settings.
Setup preserves existing profiles and edits the selected model's context/output.

Setup optionally creates `~/.local/bin/qode`. If that directory is already on
PATH, no shell edit is needed. Otherwise it shows the exact PATH change and asks
before editing supported Bash/Zsh startup files. It supplies manual instructions
for other shells. Declining keeps `./qode` usable from the checkout.

Reruns preserve model files and conversations. Existing settings migrate in memory;
an explicit save backs up the original file and atomically writes the new settings.
See [configuration](docs/CONFIGURATION.md) for paths and precedence.

## Daily use

Run in Linux/Ubuntu, with the server already started or start it explicitly:

```bash
qode doctor
qode server start
qode models
qode load
qode
```

Skip `server start` when the configured server already runs. `qode load` uses the
saved default download; `qode load MODEL` selects a key from `qode models --details`. Loading
and interface startup remain separate operations.

Terminal `/models` opens a compact model picker. Use Up/Down and Enter to select;
Esc cancels. A check marks the current choice. Names retain precision variants
such as `Q6_K`, `Q8_K_XL` and `BF16`, without memory/context statistics. Selecting
the loaded model keeps the conversation. All terminal and browser chats use the
same loaded model; switching changes their next turns and preserves their histories.
An unloaded choice asks you to **Switch model for all terminal and browser chats**, replacing the current loaded
model through Qode's normal loading workflow. Cancel is the default; memory warnings
require a separate explicit choice. Browsing never loads a model or sends a prompt.
The confirmation shows that model's saved context, output, slots and GPU ratio.
If an existing instance does not satisfy those settings, Qode offers an explicit
reload before selecting it.
The plain terminal offers the same choices through its shared selection menu.

While switching, a panel shows the target model, current stage and elapsed time.
Loading uses LM Studio's reported percentage. Unloading, verification and cancellation
cleanup use an animated indicator because those stages do not report percentages.
The message draft stays editable; Ctrl+C requests cancellation and the panel remains
until cleanup returns. Loading reaching 100% still requires settings verification
before the selected model changes. An already-loaded choice needs no loading bar.
Plain mode and `qode load` show the same stages, updating one line in supported
terminals and printing sparse progress lines when redirected. The native web app
still loads through `qode load`; it has no in-page Qode loading panel.

Use `qode models` for the diagnostic inventory, grouped by model and file size.
Download size is separate from runtime memory, and model capacity is separate from
reported loaded context. `qode models --details` includes exact keys, instance IDs
and all reported settings. The browser picker uses the same readable labels and
variant ordering; loading from the browser still uses the separate CLI command.

Each conversation keeps its own context budget, maximum output, temperature and
reasoning settings.
Use terminal `/settings`, or **Chat settings** beside the web message input. Both
offer numeric presets and custom values, with an explicit save. Resuming a chat restores
its settings; switching the shared model preserves them. New chats start from the
model defaults. Existing chats keep their saved values when defaults change.

Use terminal `/effort` or web **Chat settings** to select a reasoning mode or
level supported by the loaded model. **Model default** leaves the choice to LM
Studio. On supported Qwen GGUF runtimes, select **On** or **Medium** and choose
a reasoning token cap or enter a custom value in Chat settings. The total
output limit must leave room for the answer and tool calls after reasoning.
Changes apply on the next turn. See [the preset measurements](docs/MODEL_TESTS.md#november-10-reasoning-caps-and-batch-checks)
for the tested model profiles and caps.
The editors explain whether the model exposes binary thinking or graded effort.
Model default uses the provider setting; Qode does not choose effort from the task.
Thinking, answers and tool calls share the total output allowance. Budget presets
follow the current draft output limit and show the remaining answer/tool allowance.

**Tool loading** defaults to **On demand** in the terminal and Standard web mode.
New chats use **Auto**: `read`, `skill`, `web_search`, `web_fetch`, `bash`, `edit`,
`write`, `glob`, `grep`, `working_directory`, `search_tools` and `load_tools` appear
from the first request. Ordinary work does not require selecting General or Coding.
Optional groups remain discoverable. **Advanced tools** in Chat settings contains
explicit loading and policy overrides, including the previous General and Coding
policies. Existing chats retain their saved policy; established histories without
settings retain the previous General behavior. Tool visibility never grants permission.

Legacy General starts with six tools, deferring the coding bundle. Legacy Coding
includes file editing, commands and jobs immediately. Auto defers job management
while keeping everyday editing and commands available. The agent can call
`search_tools({"query":"background jobs"})` to load additional tools. Search runs locally against registered capability
metadata, without another model or an Internet request. Tools and their usage
instructions become available in the next model request; native permissions
still govern execution. You can ask normally without typing tool calls yourself.

Coding, planning, image reading, structured questions, file presentation,
interactive browsing, goals, delegation and scheduling load when needed and
available. `load_tools` remains a direct group loader. Each chat retains its
loaded groups across resume and compaction. Choose **All tools** in chat settings
to expose the full catalog on the next turn. PTC, Minimal, Creator, custom presets
and subagents retain their existing catalogs. Unknown custom tools remain visible.
Discovery can add a model request; fewer schemas do not guarantee lower latency.
`/tools` shows saved policy, discovered groups and the last admitted request's tools.
The authenticated web Advanced panel provides explicit inspection and idle reset.
Inspection generates no model request and does not change the policy. The last
admitted list does not establish the next request's tools or an execution grant.
See the [efficiency results](docs/benchmarks/efficiency-combined.md) for measured
Coding repairs, concurrency limits and rejected changes.

This repository's `AGENTS.md` keeps essential rules and directs repository tasks
to the full [agent workflows](docs/AGENT_WORKFLOWS.md). Ordinary chat does not
preload those details. Other workspaces retain their own native instruction rules.

Both interfaces supply a clock reading when preparing each local-model turn:
date, weekday, time, UTC offset and timezone. Terminal chats use the system
timezone; web chats prefer the browser's validated timezone. This uses DeepSeek's
native time-context plugin, without tool discovery or full-access permissions.
On a Qode-managed instance with the verified Qwen prompt template, background
clock refreshes preserve the rendered prompt prefix. Other instances keep the
standard clock projection.
The reading describes preparation time, not the time the answer finishes.
Existing interfaces need a restart to adopt this launch change. Save drafts
first; reopen `qode`, and restart the managed web server with `qode web --stop`
then `qode web` when idle. See the [clock verification](docs/benchmarks/time-context.md).

Qode uses text search and page fetching for ordinary internet lookups. Search
defaults to Bing RSS without an account or API key and opens no browser tabs.
Interactive browsing remains available for clicks, forms, sign-in, screenshots
and pages that need JavaScript. Search feeds can fail or return limited results;
Qode reports that without automatically switching providers or opening a browser.
See [web research](docs/WEB_RESEARCH.md) for the provider, limits and verification.

The terminal and Standard web agent can choose the research skill from the
native catalog to verify claims across documents or source installments. It can
answer directly from a sufficient supplied passage. Use `/research` followed by
your question to request the method explicitly. Repeated or failed web retrievals
give the model feedback. Local reads and searches also give feedback when the same
request returns unchanged evidence or when searches within the same scope keep
returning empty results. The model can change sources, continue searching or
answer with the supported findings. The skill includes a local PDF page reader for
preserving table layout when pypdf is available. See the
[research skill](scripts/deepseek_runtime/skills/research/SKILL.md).

Large tool results use DeepSeek's private spill files with a native preview capped at
2,048 estimated tokens. The model receives the file location for targeted reading;
native `read` pagination and tool values remain intact. Existing chat history is
preserved. Start a new chat to retry a lookup without previously collected page
dumps. These changes reduce repeated work; they do not increase model decoding speed.

For successful HTML fetches, both interfaces replace complete inline base64 image
links in the model's preview with their image labels. Canonical tool values and
full spill files retain the original content. Source URLs remain intact. Pages
containing code examples, failed fetches and non-HTML results stay unchanged. This does not
recover facts omitted from the middle of a large page; the model still needs to
read the full spill when the preview lacks required evidence.
See the [measured latency breakdown](docs/benchmarks/latency-stages.md) for timings,
quality checks and the limits of the paired results.

The [27B single-chat experiments](docs/benchmarks/qwen38-27b-speed.md) cover input
batching, hybrid GPU/CPU placement, bundled MTP and complete-task quality. One
controlled task fell from 480.882 to 180.396 seconds with a checkpoint-enabled
candidate. A lower-memory, zero-checkpoint profile passed a later standalone
smoke in 265.701 seconds. Both were temporary profiles. Actual Internet results
and failed attempts are recorded separately. Concurrent and full-64K behavior
remain unverified for this profile.

The [six-model benchmark](docs/benchmarks/model-profiles-2026-11-10.md) compares
batching, offload, quality checks and the three profiles saved on November 10.

Successful dated ESPN NBA scoreboard JSON responses also append a complete game
index, bounded to 4,096 characters. It includes every event's source ID, raw date,
status and away/home scores. Invalid, truncated, ambiguous or oversized responses
receive no index. The index preserves the existing preview, canonical values and
full native spills. Both interfaces retain up to 200,000 decoded HTTP characters
within the native 5 MB byte limit, allowing complete responses beyond the old
100,000-character cutoff. Save drafts before restarting existing interfaces to
load these changes.

For clear NBA-score searches with one explicit date, Qode can append a labelled
ESPN API candidate alongside the original search results. It is identified as
unfetched and separate from search-engine hits. The agent still chooses and
fetches sources through native permissions. Other queries keep their original
search output.

The context budget includes input and reserved output. DeepSeek estimates usage
and compacts older history when needed; an oversized newest message fails visibly.
The effective budget cannot exceed the loaded model's physical context capacity.
For a compaction summary, Qode subtracts the estimated size of the selected
history, instructions and tools from the available chat context. Ordinary
replies keep the output limit you selected. When a summary is cut short or the
model rejects its size, the checkpoint can point to a private, indexed copy of
the original source messages. The agent can read those records after reopening
the chat. If the source cannot be saved, the original history remains available.
Use `/context` to inspect usage estimates and policy, and `/compact` to explicitly
compact older native history while idle. `/tools-reset` clears discovered tool
groups while preserving discovery and explicit task catalogs. Active turns,
queued work and pending tool calls block changes. Automatic expiry stays off.
Context counts remain estimated; backend tokenizer/template accounting has not
been validated for production admission.

With the loaded `qwen3.8-9b-distill` model, terminal and Standard web checkpoints
can carry a rolling summary plus exact quotations from earlier messages.
Qode verifies each quotation against its source and can retain both versions of
a corrected statement. For example, after a deadline moves from June 12 to
June 19, the checkpoint can preserve the original instruction alongside the
correction. Distill can select a whole short original, specific lines or an
exact quotation. Qode also preserves explicit user constraints and corrections
that fit its source checks. With space left after selected evidence, a checkpoint
can also carry the opening request and short, attributed file observations
verbatim. A follow-up can use the attributed originals to check the assistant’s
summary and keep a single requested value in the requested format. The journal timestamp
records when the conversation entry was written. Measurements retain the clock, units and qualifiers in the
source text. The summary still uses the available chat context. When a
generation exhausts that allowance, Qode archives the originals and carries
verified quotations and decision reasons that fit beside the archive locator.

After reopening the conversation, a question mentioning a source such as
`msg:17`, a filename or a distinctive topic can bring a short original passage
into the reply context. For an explicit request to check the original
conversation, a uniquely described phrase can also identify the passage.
The model can use `checkpoint_read` to search the
conversation's compacted public text or page through a specific message. A
literal search for a filename or wording returns up to three matching
originals, oldest first. Repeat the same query with its returned
`next_offset` to read the next versions. An optional local CPU embedding worker
can retrieve an original for a paraphrased question when wording gives no
unique match.

After a later user turn, Qode can abbreviate an older duplicate result, a file
range covered by a wider verified read, or a successful checksum manifest
pinned to an immutable Git object. The original stays available by message
ID. Current-turn results, unresolved failures and the latest read remain
available in full. Changing an earlier passage can require the model to
process a previously cached prefix again.

During a multi-stage task, Qode records brief, source-linked checkpoints for
explicit changes in direction. For example, “We abandoned the mirror crawler
because it lost redirects” records the earlier attempt and its stated reason.
A later reversal creates another record. To recover the history, the model can
call `checkpoint_read` with `{"boundary":"mirror crawler"}` before or after
compaction. The result includes the speaker, original message and passage.
The recorder recognizes explicit English decision, investigation and attempt
statements, including lines beginning with `Decision:` or `Finding:`.
[Checkpoint comparison and evaluation instructions](docs/benchmarks/checkpoint-retention.md)

A smaller chat budget does not reduce the model's allocated memory, and a larger
budget does not allocate more. Native token estimates are not exact tokenizer counts.

Use terminal `/model-settings`, or web **Settings > Local model defaults**, for
model loading and new-chat defaults. GPU offload, prediction slots, batch sizes and
cache options configure the shared model. These defaults live in your existing
configuration file, with separate profiles for each quantization variant. Saving
never reloads the model. Use `/models` or `qode load MODEL` to apply load changes.

For GPU offload, choose **GPU offload (%)** in those model settings. Select a
preset or enter a custom percentage from 0 to 100 (for example, `12.5`). This is
the share of eligible model layers placed on the GPU, not VRAM usage. GPU KV-cache
offload is separate. Save, then explicitly reload through `/models` to apply it to
the model shared by all chats.

With unified cache, context is shared across prediction slots; eight slots do not
mean eight independent full-size context windows. A larger existing allocation may
be reused; explicitly unload before loading to force a smaller allocation.
See [configuration](docs/CONFIGURATION.md#conversation-settings) for precedence,
capacity limits and concurrent-edit handling.

The terminal has a compact model/workspace header, a bordered conversation,
status row and persistent message box. Speaker labels separate You and Assistant
from System, Warning, Error and Tool activity blocks. Model loading has its own panel;
the browser startup summary keeps its authenticated URL under F2 details. Native
web shows model reasoning in its own rows between tool calls. With the default
collapse timing, finishing a turn folds those rows under **Activity** and leaves
the final answer or error visible below it. Select **Activity** to review the steps.
Terminal font sizes follow your terminal application's settings.
Messages and their speaker labels share one gutter. One status row combines the
current phase and research action. Tool activity shows what is
being searched, read or run, with full arguments under F2. After each task, a
footer records `Worked for 5m 32s`, or identifies an interrupted/failed outcome
with its elapsed time. The timer includes startup, approvals, tool work and cleanup.
Mouse-wheel scrolling over Conversation moves its transcript without changing
the message draft or prompt history. The message box ignores the wheel; Up/Down
retain keyboard history and multiline navigation. Page Up/Down also scroll the
conversation, and Ctrl+End returns to the latest output.
Assistant text appears live as it arrives, including in `qode --plain`. The terminal
updates one message and settles it against DeepSeek's committed response. Progress
in both interfaces reports model waits, reasoning activity, response streaming,
tool execution and approval waits. Research checkpoints show changes in source
approach, reopened sources after a change, repeated retrieval results, and
compaction outcomes. The model can also give a short public update alongside
its next tool call. Initial model processing shows a wait until the provider
emits an event. In the web app, checkpoints appear with the current activity and
**Performance details** shows request counts and elapsed time.
Across web and terminal chat, elapsed time
expands from seconds to minutes, hours and days as needed. Chat settings and
model details stay in the toolbar, with compact controls when space is limited.
Open the model details for the full status and loading instructions. Escape closes either popover while
preserving your message draft.
Type a message and press Enter; follow-ups
continue the same native DeepSeek session. Ctrl+J or Alt+Enter inserts a newline;
multiline paste preserves indentation. `/help` lists `/new`, `/resume ID`,
`/session`, `/status`, `/models`, `/settings`, `/effort`, `/context`, `/compact`, `/tools`,
`/tools-reset`, `/diagnostics`, `/export-diagnostics FILE`, `/model-settings`,
`/permissions`, `/browser`, and `/exit`. Type `/` to open the command menu;
keep typing to filter it. Up/Down selects, Enter runs the selected command,
Tab fills it without running, and Esc closes the menu while preserving input.
Selecting `/resume` fills `/resume ` so you can enter the session ID before sending.
The menu scrolls in short windows and never submits hidden choices. `/quit` also
exits. Unknown names show no matches; `/plan` is not implemented in the terminal.
Ctrl+D exits when the input is empty; Ctrl+C clears idle input or interrupts a
running task. Once exit begins, Qode finishes restoring the terminal before
returning to the shell, including when Ctrl+C is pressed again.

Page Up/Down scroll, Ctrl+End returns to the latest entry, and F2 toggles session
details, tool arguments and routine diagnostics. Errors remain visible. You can
draft your next message while the model works; press Enter once the task settles to send it.
Small windows show resize guidance and retain the draft. NO_COLOR disables color.
The header reports the chat context budget and a lower loaded capacity when applicable; its friendly model
label updates from LM Studio's actual loaded instance, including changes made in another terminal.
Drawing the header does not probe availability.

`qode --plain` uses the simple scrollback interface. It is also the fallback for
unsupported terminals or missing UI dependencies. Explicit setup installs pinned
`prompt_toolkit` and `wcwidth` into `scripts/terminal_runtime/vendor/`; startup
never downloads them or changes global Python packages. Run `./setup.sh --no-setup`
after updating an older checkout to install dependencies. Input history stays in
memory; DeepSeek persists conversations. See the [design reference](docs/TERMINAL_DESIGN.md).

Use `/permissions` to choose DeepSeek's native **Read only**, **Workspace write**
or **Full access** preset. The menu shows the effective sandbox and approval policy.
Full access requires confirmation. Changes apply to the current conversation and
survive resume. Before your first message, the choice applies when the conversation
starts; `/new` uses the native default. Opening this menu does not send a prompt.

When the agent requests additional access, the terminal displays the action and
offers **Reject** or **Allow once**, using the same native approval service as the
web app. A one-time grant leaves the conversation's permission preset unchanged.
Up/Down selects, Enter confirms, Esc rejects, and Ctrl+C stops the task. Page Up/Down
and Home/End scroll long action details in full-screen mode. The plain terminal
supports the same decisions. Interrupted or disconnected approval requests do not
grant access. The web app retains its own native permission controls.

The terminal displays completed assistant steps and tool activity. It starts a
headless process for each message, so there is startup overhead and no per-token
text display. Interactive questions and attachments still require the web app.
One-shot `qode chat "TASK"` has no interactive approval input; actions that need an
answer remain blocked. `/resume ID` selects a terminal session for the
next message; DeepSeek then verifies its identity and working directory. It does
not replay the transcript. `/new` preserves existing history.

Press Left Arrow with an empty, idle input, or type `/chats`, to open saved
terminal chats grouped by workspace. Up/Down selects, Enter opens and Esc cancels.
The picker includes a New conversation action. Selecting a saved chat shows its
recent text and uses its original workspace for subsequent tasks; your selected
model stays unchanged. Browsing never sends a prompt. Native web-preset and child
sessions cannot be resumed by the headless runner and are excluded. The browser
keeps its own native history controls; old Codex history is not imported.

The picker reads DeepSeek's default compressed session storage, lists up to 200
recently created chats, and previews at most 60 text messages / 100,000 characters.
It does not replay tool results or attachments. Very large logs require `/resume ID`;
custom native persistence roots/encodings are not indexed.

Starting interactive `qode` also starts the native browser server in the background,
without opening a tab. The terminal remains usable while it starts and displays the
complete authenticated URL when ready. `qode web` opens that same server; repeated
launches reuse it. Closing the terminal leaves the browser available. No model is
loaded and no prompt is generated by browser startup. If startup fails, the terminal
reports the error and remains available. `qode --no-web` skips this automatic start.

The default address is `http://127.0.0.1:8765/?token=...`; use the **complete URL**
if automatic opening fails. `qode web --no-open` prints it without opening a tab.
`qode web --status` shows the managed server. `qode web --stop` stops it when inference
is idle. Stop active responses first and preserve unsent browser drafts before
stopping. `qode web --foreground` retains the dedicated foreground launch whose
Ctrl+C closes the server. An older foreground server is left running; use its
existing address or close it explicitly before switching to managed startup.

This starts the installed native HTTP server. It does not watch source files or
reload a running browser after code edits. After such changes, explicitly stop and
start the server. Configure `web_port` (or `LOCAL_HARNESS_WEB_PORT`) to change the
automatic-start port; `qode web --port PORT` selects a port for a new managed server.
An explicit port mismatch never restarts an existing server.

Choose your workspace in the native interface. Its permissions and approval controls
govern tool actions. The former Qode browser's controls no longer apply.

For a one-shot terminal task, run from the intended working directory:

```bash
qode chat "Explain the files in this directory without editing them."
qode chat --json "Reply with hello."
```

`--json` emits native events including the session ID. Continue a DeepSeek session:

```bash
qode resume SESSION_ID --prompt "Continue our previous task."
```

`qode resume` (also `qode /resume`) opens the terminal conversation picker.
`qode resume SESSION_ID` selects that session for your next terminal message.
Use `qode web` for browser history. Use the
web composer for image attachments. CLI image attachment and `resume --last`
produce explicit errors. Old Codex sessions remain on disk but cannot be resumed
by DeepSeek; no automatic conversation transfer occurs.

## Browsing websites

Open the web app's right sidebar, then select **Browser** on its Start page.
The panel shows Qode's dedicated browser with an address bar, tabs and a live page
image. Click the page to focus controls; use the text field below it to type, Enter
to submit, and the scroll/history controls to navigate. The native pane's fullscreen
control gives the page more space. This browser has its own persistent profile;
you can sign into sites there without importing your regular browser's cookies.

Both interfaces can use the browser for interactive tasks. An ordinary request
such as “Find today's basketball games” uses search results and source text.
Explicit browser search still opens an ordinary Bing page in a tab by default.
Search providers can challenge or block requests; Qode reports that outcome.

Headless mode is the default and works without a desktop display. Terminal `/browser`
opens a blank tab, while these Linux commands choose a URL and explicit mode:

```bash
qode browser open --headless https://pptr.dev
qode browser status
qode browser stop
qode browser open --headed https://pptr.dev
```

The agent can also request a visible window when you ask for one. Stop the browser
before switching modes. Closing Qode preserves browsing tabs for follow-up turns;
`qode browser stop` closes them and preserves saved profile data. Both interfaces share
these tabs, so coordinate work when acting on the same page.

Agent clicks, typing, key presses and closing/stopping request native approval
unless the conversation has Full access. Direct panel controls are your own actions.
An interrupted action may already have completed; inspect the page before repeating
a submission. The first panel supports text, clicks and key controls; file uploads,
clipboard and extension management are not implemented.

Setup installs the pinned browser-control package without downloading Chrome.
For an older checkout, run `qode browser install` once. Missing Chrome produces an
explicit installation message. Set `QODE_BROWSER_EXECUTABLE` to an existing Linux
Chrome/Chromium executable when discovery needs help. See [browser settings,
data locations and limits](docs/BROWSER.md). After updating this checkout, preserve
drafts and restart an existing web server to load the new panel.

## Commands

| Command | Purpose |
|---|---|
| `qode setup [--no-path]` | Configure connections, defaults and installation |
| `qode doctor` | Check prerequisites, endpoint, runtime and recovery records |
| `qode harness configure [deepseek]` | Configure or explicitly install DeepSeek |
| `qode harness verify [deepseek] [--tools]` | Send an explicit generation/file-read probe |
| `qode server start [--bind IP]` | Start the configured inference-host server |
| `qode server status` | Check server connectivity |
| `qode models` | List downloads and loaded instances |
| `qode models --details` | Include exact keys, instance IDs and reported load settings |
| `qode load [MODEL] [--accept-warnings]` | Assess memory and explicitly load/reuse a model |
| `qode unload [INSTANCE]` | Unload through the same model coordinator |
| `qode model recover` | Inspect and reconcile interrupted model operations |
| `qode` | Open terminal chat and ensure the browser server is running |
| `qode --plain` | Use the simple scrollback terminal |
| `qode web` | Open or start the shared native browser interface |
| `qode web --status` / `qode web --stop` | Inspect or stop the managed browser server |
| `qode --no-web` | Open only the terminal |
| `qode web --foreground` | Run the browser server in the foreground |
| `qode web --no-open --port 8766` | Print the authenticated address on another port |
| `qode browser install` | Install the pinned browser-control dependency |
| `qode browser open [URL] [--headless\|--headed]` | Open the dedicated browsing profile |
| `qode browser status` / `qode browser stop` | Inspect or close the browsing worker |
| `qode chat "TASK" [--json]` | Run one native headless task |
| `qode resume [ID] [--prompt TEXT]` | Open terminal history, select a session, or continue a headless task |

`--config PATH` selects a different configuration for any command. No command
selects a hosted fallback when a local model fails.

## Interruption, recovery and model changes

Use DeepSeek's stop control for a web turn. In interactive `qode`, Ctrl+C stops
the task and returns to the prompt after cleanup. It stops a one-shot headless
command or shuts down a `qode web --foreground` process. Managed browser servers
use `qode web --stop`; closing a terminal does not stop them.
Qode waits for child/relay cleanup.
Normal completed generations clear their request records automatically, including
responses stopped by the output-token limit and turns that return tool calls.
Status refresh tolerates records removed by completed requests and keeps existing
unreadable records unresolved.
If a connection ends without that final signal, Qode checks the exact instance on
the configured LM Studio server before another request or model operation. Idle
with no queued predictions, or a confirmed unloaded instance, clears the stale
record automatically. This only removes request bookkeeping; it does not delete
chat history or unload/restart the model. `qode unload` needs no recovery warning
when completion or idle state is verified.
The terminal `/models` menu and status display perform the same idle check before
model access. Restart existing terminal processes after updating Qode to adopt it.

An interrupted request can still leave an uncertain server outcome when the model
is busy or its status cannot be verified. Transport closure alone does not prove
that LM Studio stopped generating. Inspect remaining uncertainty with:

```bash
qode model recover
```

If it reports unverified inference, inspect LM Studio and confirm the request has
stopped. Only then run:

```bash
qode model recover --confirm-stopped
```

Active requests share access and block model changes. Idle interfaces hold no
model lease. Qode uses one loaded language-model instance across all terminal and
browser conversations. Use terminal `/models` or `qode load MODEL` to switch it;
the existing loading workflow unloads old weights before loading the replacement.
Other chats use the new model on their next turns. Their histories and drafts remain.
Both interfaces poll actual loaded state every two seconds; the browser needs no
restart after a model switch. No loaded model, unavailable status or multiple loaded
instances produce a visible status and block inference until resolved.
There is no Qode generation deadline, automatic retry, or idle-unload timer.

Both web and headless launches discover all downloaded language models from
LM Studio. The browser model control shows readable names, quantizations and loaded
status, rather than only a generated `qode-load-...` identifier. Explicit native
preset aliases share a model entry; embedding models are not chat models and do
not appear in this picker. `qode models` lists the same language-model inventory.

Discovery does not load weights. Terminal `/models` offers an explicit loading
confirmation for unloaded choices. The browser reports shared state; use `/models`
or `qode load MODEL` to load a different model. All requests check the actual loaded
instance and its effective settings before inference. Cached session selections and
`LOCAL_LLM_MODEL` do not override this shared policy. A switch racing request preparation
fails visibly; send the message again. No automatic retry, reload or fallback occurs.
The browser's loaded-model control refreshes inventory live. Its settings model list
is captured at startup, so newly downloaded models require a server restart to edit
their defaults in that list.
Native compaction and image-recovery workflows are separate from provider retries.

## Diagnostics, capability evaluation and skills

F2 Details and `/diagnostics` show duration, model requests, first assistant text,
reported tokens/cache, tools, approvals and compaction. The authenticated web
conversation offers **Performance details** in the task progress row. It opens a
dialog with live readings and a JSON export button. Press Escape or select Close
to return to the chat. The terminal command `/export-diagnostics FILE` saves the
same numerical snapshot. Times use client monotonic clocks. Busy categories
overlap. Missing provider usage stays unknown,
and first output does not establish backend prefill/decode time or UI paint time.

```bash
qode harness evaluate --suite core --surface terminal
qode harness evaluate --suite extended --surface terminal --execute-live --max-case-requests 32 --output report.json
qode harness capacity --context-tokens 131072 --concurrency 2
qode skills list
qode skills check NAME
qode skills check NAME --session SESSION_ID --report report.json
```

Evaluation lists cases and prerequisites until `--execute-live` explicitly runs
them serially on the already loaded model. Quick `qode harness verify` remains
available. Versioned reports separate correctness, formatting, permissions,
completion and infrastructure; diagnostic histories/workspaces stay isolated
while real shared model coordination remains active. Current terminal image
cases remain untested because terminal attachments are unsupported.

`--max-case-requests N` explicitly caps model-request attempts across all turns
and compaction in each case. The report records the limit and exhaustion;
uncertain provider outcomes retain their recovery requirements. Grader suite 5
separates bounded JSON/integer semantics from exact output formatting. A correct
value inside a code fence or an explanation still fails the overall case when
the requested format is violated. Interrupted cases keep collected observations.
Native bash exit zero normally omits an exit marker; the scoped-edit grader
recognizes the pinned renderer's completion contract and separately requires the
independent frozen tests. The observer also accepts an exact literal owned-workspace
`cd` prefix and refuses extra shell syntax or ambiguous call IDs. Independent
checks copy the bounded candidate into a read-only fixture with canonical tests;
the sandbox hides host private paths and
isolates networking. Exit zero alone does not establish test completion: a fresh,
bounded completion receipt must confirm all four tests succeeded. This finite
grader does not claim protection against deliberate interpreter or unittest
monkeypatching. Reports identify the parsed native-render observation basis.
The [live Q8 trial record](docs/benchmarks/foundation-adoption-2026-11-13.md)
documents strict-format failures, request-cap exhaustion, compaction retention
limits and the difference between observed speed and completed task performance.

Use `qode skills list` to see which skills the native registry discovered and
`qode skills check NAME` to inspect a skill's declared dependencies. Add
`--session SESSION_ID` to inspect an idle terminal chat's tool availability.
Pass `--report PATH` to `skills check` to include existing evaluation results.

Capacity evaluation is separate from native capability evaluation. Without
`--execute-live`, it only prints workloads and prerequisites. Explicit execution
uses the already loaded model and concurrent coordinated relay requests, isolated
fixtures and private versioned reports; it never loads a model or saves profiles.
Choose `short`, `sustained`, `asymmetric`, `near-full` or `all` with `--workload`.
`--reasoning-effort` is an explicit model-capability-checked override; omission
retains the provider default. Configured slots and client overlap cannot establish
active backend concurrency. Verification requires scoped backend evidence supplied
with `--backend-evidence`, final token usage, correctness and memory-floor checks.
Short requests establish no full-window capacity. Prompt-template counts remain
estimated until actual prediction accounting validates them.
Provider error events stop the measured case through normal owned cleanup;
uncertain backend outcomes remain reserved until explicit reconciliation, with
no automatic retry. Incomplete answers leave isolation unverified unless a
foreign fixture marker was actually observed. The
[final context/concurrency report](docs/benchmarks/context-concurrency-final-2026-11-14.md)
and [sanitized attempt ledger](docs/benchmarks/context-concurrency-2026-11-14-attempts.csv)
separate physical completion, task quality and native-agent coverage. Q6 and
9B distill completed the physical 256K/two-request suite; Q8 completed 128K/two.
Exact citations still failed, and no complete four-request profile qualified.
BF16/27B target windows remain unqualified within the tested memory floors.
Higher and intermediate safety omissions are recorded as unmeasured frontiers.

Real Q6 baseline/candidate pressure comparisons completed two durable automatic
compactions per arm at 32K, 128K and 256K logical budgets. Original quality and
formatting failures remain; the candidate retention directive stays unadopted.
At 128K, wrong final citations appeared despite the correct locator surviving
summaries and admitted requests. All four 256K query citations were correct.
These estimated native measurements do not establish full-window occupancy.
In the finite live tool-policy sample, Coding passed two of three cases after a
provenance-preserving offline grader correction; Auto/General passed one each.
One sample does not establish a universal policy or speed winner. The original
Q8 allocation was restored exactly, and no benchmark profile became a saved default.

See [the foundation controls and coverage](docs/FOUNDATION.md) and
[skill prerequisite metadata](docs/SKILL_PREFLIGHT.md). Explicit
`qode harness configure` prepares the updated guarded private runtime. Preserve
drafts before restarting interfaces when idle to adopt it.

## Troubleshooting and verification limits

A memory warning is a conservative estimate. Review the model/context/offload
settings before using `--accept-warnings`; it does not guarantee fit. If a model
is loaded under a temporary test profile, launch with that profile or explicitly
load the saved defaults. `doctor` reports historical operation memory figures,
not a current memory benchmark.

A ready server or loaded model does not establish successful agent behavior.
Run `qode harness verify` after loading, and test a normal prompt, a tool action,
interruption and resumed recall separately. Native DeepSeek tests use simulated
providers; live LM Studio results and their limits are in
[HANDOFF.md](docs/HANDOFF.md). Benchmark records remain in
[MODEL_TESTS.md](docs/MODEL_TESTS.md).

The [settings and defaults audit](docs/DEFAULTS_AUDIT.md) distinguishes Qode's
defaults, saved machine settings and native DeepSeek behavior. It records the
original compaction-headroom mismatch. The per-chat guard now reserves output
and summary headroom through the native engine; token accounting remains
estimated. Controlled compaction checks do not establish full-window model
quality. Shared behavior changes cover both headless terminal and web profiles.

Qode retains the legacy top-level `reasoning_effort` for configuration
compatibility. Set reasoning in Chat settings or in a per-model profile for
future chats. DeepSeek owns its native permissions and instruction settings.
The relay coordinates requests sent
through Qode; it does not sandbox external processes, block all network access,
or govern providers the user adds directly in DeepSeek. Telemetry is disabled.

For development checks and repository boundaries, see [AGENTS.md](AGENTS.md).
