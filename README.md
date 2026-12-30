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

## How it works

Qode manages the connection between your AI assistant and the model running on your computer.

Before loading a model, Qode checks available memory and evaluates the requested settings. You can adjust context length, output limits, and hardware allocation for individual models.

DeepSeek Harness manages tool execution, permissions, and conversation history. LM Studio handles inference.

Qode does not automatically switch to a cloud model. Tools such as web search and browsing can still access the internet.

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
