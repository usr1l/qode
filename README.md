# Qode

Qode is a local AI coding assistant that lets you work with your own models from the terminal or browser.

Use it to explore unfamiliar codebases, implement features, investigate bugs, run tests, and research solutions. You control which model you run, how much of your hardware it uses, and which actions require your approval.

Switch between models without losing your conversations, customize how the assistant works through skills, and configure individual settings for each chat.

Qode uses [LM Studio](https://lmstudio.ai/) for local inference and [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) for agent tools, permissions, and conversation management.

No API key or paid AI subscription is required for local inference.

## Features

- Run AI models locally on your own hardware.
- Work from your terminal or browser.
- Read, edit, and search project files.
- Run commands and tests with configurable permissions.
- Search the web and interact with websites.
- Save conversations and resume them later.
- Configure model settings, context length, and GPU usage.
- Use custom skills to guide how the assistant handles tasks.

## Requirements

- Linux or Windows with WSL2
- Python 3.10+ with pip
- Node.js 22.19+ with npm
- Git
- [LM Studio](https://lmstudio.ai/download)

Hardware requirements depend on the model you choose.

## First conversation

### 1. Download a model

Install LM Studio and open **Discover**.

[Download a model](https://lmstudio.ai/docs/app/basics/download-model) that fits your available memory and supports tool calling.

### 2. Start the local server

On Linux, start the [LM Studio server](https://lmstudio.ai/docs/cli/serve/server-start) with the following command.

```bash
lms server start --port 1234 --bind 127.0.0.1
```

Use `http://127.0.0.1:1234/v1` during setup.

Windows users should follow the [WSL2 instructions](#wsl2-with-windows-hosted-lm-studio) below before continuing.

### 3. Install Qode

```bash
git clone https://github.com/usr1l/qode.git
cd qode
./setup.sh
```

The setup wizard walks you through connecting to LM Studio, selecting your model, and configuring its settings.

Choose the optional PATH installation to use `qode` from any project directory.

### 4. Start chatting

```bash
./qode doctor
./qode load
./qode
```

Try asking Qode a question about its own codebase.

> Read setup.sh and scripts/install.py. What does ./setup.sh --check do? Does it install anything?

Qode should identify the prerequisite checks and explain where the installer returns before installing dependencies.

## Using Qode

Once installed, open a terminal in any project directory.

Start an interactive conversation.

```bash
qode
```

Open the browser interface.

```bash
qode web
```

Run a single task.

```bash
qode chat "Explain how this project is structured."
```

Resume a previous terminal conversation.

```bash
qode resume
```

## Managing models

List your downloaded models.

```bash
qode models
```

Load your configured model.

```bash
qode load
```

During a conversation, use the following commands.

- `/models` to switch models.
- `/settings` to adjust the current conversation.
- `/model-settings` to configure model defaults.
- `/permissions` to manage permissions.
- `/chats` to browse previous conversations.
- `/help` to see available commands.

All terminal and browser conversations share the same loaded model. Each conversation retains its own history and settings.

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
