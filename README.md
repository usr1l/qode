# Qode

Qode provides local model controls and a Codex-based agent interface. Codex is
currently the only active terminal harness and also backs the browser app.
Shared model commands require no Codex installation. Older alternative-harness
profiles and conversations remain preserved but inactive.

## Prerequisites

Run Qode on Linux, including WSL2, with Bash, Python 3.10+, Linux Node 22+, and
npm. Install system prerequisites using your distribution's package manager.
[Node installation instructions](https://nodejs.org/en/download) include version
manager options. Under WSL, use Linux Python/Node/npm rather than inherited
Windows executables. Native Windows execution of Qode is not implemented.

Install [LM Studio](https://lmstudio.ai/download) on the inference host. The model
and its context must fit that host's available memory. Qode does not download
models at ordinary startup. Native Linux GPU behavior has not been verified by
this project's current checks; see [verification limits](docs/HANDOFF.md).
Codex is required for terminal chat and the browser app. Installation, setup,
and model-management commands work without it.

## Install from a fresh clone

Prepare LM Studio's server on the inference host before beginning guided setup;
see [Linux and WSL2 connections](#linux-and-wsl2-connections). For Windows-hosted
inference, this includes Windows-side server configuration. The current wizard
expects a reachable server and does not perform that configuration automatically.

Linux Bash, from this checkout:

```bash
./setup.sh
```

The installer checks prerequisites, installs the locked project dependencies,
and begins guided setup. It does not install system packages or require Codex.
If LM Studio's server is not reachable yet, the dependencies remain installed;
start the server explicitly, then run `./qode setup`.

To install dependencies separately or check prerequisites:

```bash
./setup.sh --no-setup
./setup.sh --check
```

Setup verifies the chosen endpoint, selects a downloaded model and context/output
settings, and configures Codex directly without a harness chooser. It reuses an
installed Codex or offers an explicit private install or executable path. Reruns save Codex as the terminal interface with the normal settings backup. The model list comes from the
selected inference host's LM Studio. Its bottom entry, `Download a model...`,
opens that host's configured [`lms get`](https://lmstudio.ai/docs/cli/local-models/get)
with LM Studio's own choices and download prompts. Under WSL with Windows
inference, this uses Windows `lms.exe` and its Windows model directory. Without
a model name, `lms get` offers staff-picked models. Qode passes no automatic
approval flag. When it exits, setup refreshes the model list for selection.

When no downloaded language models exist, setup offers downloading or continuing
without a model; continuing is selected by default. You can also download through
LM Studio on the inference host and rerun setup later. Downloads happen only when
explicitly selected. Setup does not load a model, start a conversation, or
transfer history. Model loading remains a separate `qode load` operation.

Use Up/Down and Enter to select the inference host, downloaded model, context
size, output limit, and yes/no choices. Saved choices are highlighted;
confirmations default to No. At a selection, Esc or Ctrl+C exits setup. Paths,
addresses, and custom token counts use text entry. Noninteractive
input streams and dumb terminals show numbered choices. The downloader needs an
interactive terminal. Ctrl+C while it
owns the terminal interrupts the downloader, then returns to a refreshed model
list; LM Studio manages partial downloads. Ctrl+C in setup itself exits setup.
If the CLI is missing, correct its inference-host path when rerunning setup or
download through LM Studio's UI. An already-running wizard needs a restart to
show newly installed setup changes.

Setup uses bold neutral headings, normal text for instructions, and one color
accent for the selected choice. Text fields show their defaults above the entry
line; Enter keeps the displayed value. Paths and commands stay complete, and
keyboard help wraps in narrow windows. Menus below 20 columns or 8 rows request
a resize; resize and press a key to continue, or Esc to cancel. Redirected output
stays plain. Set `NO_COLOR=1` to disable styling while keeping keyboard navigation.

The default is 32,768 context and 4,096 output tokens when the model supports
them. Context choices include 4K, 8K, 16K, 32K, 64K, 128K, and 256K within the
model's supported limit, with 32K labeled as a suggested starting point. A valid
saved value remains selected. Output choices include 256, 512, 1K, 2K, 4K, 8K,
and 16K, with 4K as the suggested starting point. Valid saved output counts remain
selected, and choices stay below the selected context. Both selectors end with
`Custom...` for another whole token count; invalid input is retried. Larger
contexts can require more memory, assessed when
loading. Hardware-specific GPU offload, quantization, paths, and native presets
are optional saved settings rather than fresh-install
requirements. Rerunning setup preserves saved data and backs up settings before
an atomic replacement. Invalid settings are reported and preserved.

## Linux and WSL2 connections

### Native Linux

For native Linux with same-host LM Studio, choose `linux` and normally use
`http://127.0.0.1:1234/v1`. Start LM Studio's server explicitly in its UI or,
with its CLI available, in Linux Bash:

```bash
lms server start --port 1234
```

### WSL2 with Windows-hosted LM Studio

Install LM Studio and make its `lms` CLI available on Windows. Run Qode and its
installer inside WSL, selecting `wsl-windows`. The Windows server must be running
and reachable from WSL before the wizard can verify the endpoint.

Windows loopback and the Windows WSL adapter are distinct addresses under NAT.
A server listening only on Windows `127.0.0.1` cannot accept the connection to
the WSL adapter address. Mirrored networking supports a localhost path; verify
it before using localhost. See [Microsoft's WSL networking guide](https://learn.microsoft.com/en-us/windows/wsl/networking).

For the NAT path, use the following sequence. These examples use port 1234;
use the same port throughout if you configure another one.

In **WSL Bash**, discover the current Windows host address:

```bash
ip -4 route show default
qode_windows_host=$(ip -4 route show default | awk '/via/ {print $3; exit}')
printf 'Windows host address: %s\n' "$qode_windows_host"
```

The host address is the value after `via`. Keep this WSL terminal open. Do not
reuse an address from an earlier boot without checking it.

In a **Windows Terminal PowerShell tab**, check the server and its listener:

```powershell
lms server status
Get-NetTCPConnection -LocalPort 1234 -State Listen -ErrorAction SilentlyContinue |
    Select-Object LocalAddress, LocalPort
```

In that PowerShell tab, enter the address found in WSL and verify its interface:

```powershell
$qodeWslAddress = Read-Host "Windows host address shown by the WSL default route"
Get-NetIPAddress -AddressFamily IPv4 -IPAddress $qodeWslAddress |
    Select-Object IPAddress, InterfaceAlias
```

Confirm that this is the Windows WSL virtual adapter. Binding LM Studio to this
address explicitly allows connections through that interface. If the server is
already running with the wrong listener, finish any active requests, then stop it:

```powershell
lms server stop
```

Start the server on the selected adapter in the same PowerShell tab:

```powershell
lms server start --port 1234 --bind $qodeWslAddress
```

The [LM Studio bind option](https://lmstudio.ai/docs/cli/serve/server-start) selects
the listening address. This startup step does not load a model. Qode does not
change CORS, firewall rules, or server exposure to bypass connection failures.

Back in the **same WSL Bash terminal**, verify access before returning to setup:

```bash
LOCAL_LLM_ENDPOINT="http://${qode_windows_host}:1234/v1" ./qode server status
printf 'Endpoint to enter in setup: http://%s:1234/v1\n' "$qode_windows_host"
./qode setup
```

The status command should report `Connected`. Enter the printed endpoint at
the setup prompt; successful setup verification prints `Verified LM Studio
endpoint`. If status fails, inspect the listener, current route, and existing
network policy before changing settings. A running server alone does not prove
that its address is reachable from WSL.

Setup saves the host's LM Studio CLI path for `qode server start`. A Windows
Node path can provide Windows-host memory telemetry; Linux/WSL memory is not
reported as Windows availability. Connection verification and model inventory
do not establish that inference or cancellation works.

`qode server start` runs that host CLI with an explicit port and bind address.
By default, it uses the saved endpoint's IP; `localhost` becomes `127.0.0.1`.
For Windows-hosted inference, WSL launches Windows `lms.exe`, and Windows owns
that listening interface. Setup displays the address. No usernames or host IPs
are hard-coded into startup.

A saved `lms_server_bind` can override the default interface. For a temporary
change, run in Linux/WSL Bash:

```bash
qode server start --bind 'WINDOWS_INTERFACE_IP'
```

Replace the placeholder with the current Windows interface IP. This does not
change the saved endpoint, which must remain reachable through the listener.
Qode rejects wildcard/multicast binds and checks the connection after startup.
If an existing server uses a different interface, inspect it on Windows before
explicitly stopping/restarting it. Qode does not restart it automatically or
change firewall/CORS settings. After a network change, recheck the WSL route,
Windows interface, saved endpoint and any bind override. HTTPS/proxy servers
require host-side startup rather than this managed command.

## Launcher and PATH

Setup offers a `~/.local/bin/qode` launcher. If its directory is absent from
PATH, setup displays the exact Bash/Zsh addition and asks before editing the
supported shell configuration. Other shells receive manual instructions.
Declining either choice leaves `./qode` usable from the checkout.

Open a new shell after accepting a PATH change. To skip registration entirely:

```bash
./qode setup --no-path
```

All commands below can use `./qode` instead of `qode` from the checkout.

## Codex integration

Setup detects Codex or offers a private installation. To change the executable:

```bash
qode harness configure codex
```

`qode`, `qode chat`, and `qode resume` always use Codex, including with old
configuration files naming another harness. Harness list/select and `--harness`
are no longer supported. Alternative implementation code is removed; saved data remains untouched.

Codex runs directly in your current directory with its own tools, approvals,
sandbox, project instructions, MCP servers, and plugins. Qode supplies the local
model connection and coordinated inference access. There is no exact version
requirement; upgrades still need compatibility verification. Setup never replaces
your general-purpose Codex installation. The current binary retains upstream
branding; a Qode-branded derivative remains planned. Existing caches and Codex
conversations remain preserved. See [integration details](docs/CODEX_RUNTIME.md).

Codex's Qode-specific native configuration lives at
`~/.local/state/local-llm-harness/runtime/codex/config.toml` with its existing
history. It is separate from your general `~/.codex` profile. Qode stops writing
browser restrictions into this file. On first direct launch, recognizable old
Qode-generated configuration receives a unique `config.toml.before-native-terminal-*`
backup; native defaults then apply. Existing native user configuration is preserved.
The browser keeps its chat-only tool policy separately.

## Start the server and load a model

These remain explicit operations, separate from opening chat. Run them after
setup has saved the intended host executable and endpoint.

For WSL NAT, the saved endpoint must name the current Windows interface IP.
`qode server start` passes that IP to Windows LM Studio as its bind address.

In Linux Bash:

```bash
qode doctor
qode server start
qode server status
qode models
qode load
qode
```

`doctor` checks prerequisites, dependencies, connections, Codex availability,
and recovery records. `server status` checks the configured server. `models`
lists downloaded language models and loaded instance IDs; downloaded does not
mean loaded. `load` without an argument uses the saved default download key.

To choose an explicit download or unload one instance, replace the quoted values
with identifiers printed by `qode models`:

```bash
qode load 'MODEL_KEY'
qode unload 'INSTANCE_ID'
qode unload
```

Bare `unload` targets the selected instance. Loads reuse verified instances when
possible, assess memory before allocation, and preserve uncertain outcomes.
If the assessment reports warnings, review them before explicitly accepting:

```bash
qode load 'MODEL_KEY' --accept-warnings
```

A load changes the verified instance available to new clients. Already-open
clients keep their own selection and report a readiness error if that instance
is unloaded. Loading does not redirect their active conversations. Active
inference blocks model changes; idle terminals can remain open. Concurrent
requests remain subject to LM Studio's configured capacity.

## Verify the Codex connection

After the server is running and the intended model is loaded, run an explicit
probe in Linux Bash. For example, to verify Codex generation and a file-read tool:

```bash
qode harness verify codex --tools
```

Codex opens normally with a test prompt. Let the reply finish, then exit normally
to save the result. The optional `--tools` probe reads a temporary test file using
the harness's own tools and approvals. Qode does not bypass them. Omit `--tools`
to check generation only. This command never installs a harness, starts the server, or loads a
model. Qode does not retry or choose a fallback model.

The command reports the result and stores evidence scoped to the version, model,
settings, and adapter. Passing covers the observed generation/file-read probes;
images, resume, interruption, other tools, and model quality require separate
checks. Partial or unresolved responses do not pass. Review the output before
explicitly testing again. Verification does not guarantee general compatibility.

Results live privately under `state_dir/harness-verifications/`; the test
conversation stays in its normal history. See [verification details and limits](docs/TERMINAL.md).

## Daily Codex use

Linux Bash:

```bash
qode
qode chat "Explain this idea"
qode chat --image /path/to/image.png "Describe this image"
qode resume
qode resume --last
qode resume CONVERSATION_UUID
```

Codex manages its own slash commands, tools, permissions, and conversations.
`qode resume` opens its native history picker; `--last` resumes the latest session.
Image support depends on the selected model. Resuming starts another turn, not
an exact generation checkpoint. Native interruption can omit unfinished assistant
text from saved history. Qode imposes no total generation deadline or idle-unload
timer. Provider cleanup still needs confirmation after uncertain interruptions.

## Interruption and recovery

CLI Ctrl+C cancels its own model operation. Browser Cancel controls browser-owned
operations; other clients show the owner and status. A lost connection or child
exit does not prove upstream inference stopped, even if the harness reports its
own turn interrupted. Uncertain outcomes block new inference and model changes.

Inspect/reconcile the current records in Linux Bash:

```bash
qode model recover
```

If cleanup remains unknown, check LM Studio and stop any pending work there.
Only after confirming that it stopped:

```bash
qode model recover --confirm-stopped
```

Recovery does not delete conversations or model files. It does not clear another
client's live active request. Do not remove live lock files or manually overwrite
the operation journal. There is no automatic retry, model fallback, or restoration.

## Browser app

After configuring Codex, start the browser app:

```bash
qode web
```

The server prints its loopback URL. `qode web --no-reload` disables development
watching. Preserve unsent images and displayed partial text before a manual
refresh. The existing browser uses native Codex history and its retained tool
restrictions. Retired built-in SQLite conversations remain untouched.

The legacy `flight_chat.py`, `start-flight.sh`, Windows shortcut, and separate
Python model loader have been removed. Use `qode web` for the browser and
`qode load` for coordinated loading. After updating from a version using an old
browser supervisor, stop that supervisor and restart with `qode web`.

## Settings and troubleshooting

Settings remain at `~/.config/local-llm-harness/config.json`. Private state remains
at `~/.local/state/local-llm-harness/runtime`. Retired built-in history and
attachment copies remain under `basic/`; native Codex history remains under
`codex/`. Previously used harnesses retain their own stores. These locations can contain private
prompts, replies, and images. Export anything needed before removing state;
never remove model weights or the user's ordinary `~/.codex` as Qode cleanup.

Use `--config PATH` for another settings file. Environment overrides affect a
session; setup edits saved defaults. See [configuration and precedence](docs/CONFIGURATION.md).

If the endpoint is unavailable, check the chosen inference host, server status,
port, bind address, and current WSL route. If a model is unavailable, compare
loaded instance IDs with the current client's selection and check its context.
If memory telemetry is unknown, configure the probe on the actual inference
host and review the assessment. A responding inventory endpoint or ready Codex
process does not establish completed inference. Test a prompt, recall, and
interruption separately.

After updating Qode's relay, exit Codex and run `qode` again before retrying
a prompt. Existing terminals retain their original relay code.

The Codex integration accepts different releases and reports the detected version.
The terminal uses Codex's native tools and configuration; the browser additionally
validates its restricted app-server integration. Future releases can still require
adapter changes. See [compatibility and tested versions](docs/CODEX_RUNTIME.md).
A missing Linux Node or SDK dependency is repaired with the Linux prerequisites and
`./setup.sh --no-setup`. A damaged configuration is preserved; inspect it or its
private `before-setup` backup before changing it.

The relay forwards only to the configured local server. It coordinates requests
sent through it, without imposing process-wide network or tool restrictions on
external harnesses. Auto/Offline remains separate from model routing; neither
mode selects a hosted fallback. Offline mode is not a host-wide firewall claim.

## Development verification

Linux Bash, from the repository root:

```bash
python3 -m py_compile cli.py server.py
python3 -m unittest discover -s tests -v
node tests/test_browser_ui.js
node tests/test_model_service.js
bash -n setup.sh qode
git diff --check
```

Enable separate native checks with
`CODEX_NATIVE_TEST_EXECUTABLE=/path/to/upstream/codex` for the version under test.
Default tests use controlled fixtures and require no GPU or running model.
Native fake-provider tests do not establish real inference or GPU cancellation.
Current results and remaining clean-host/live checks are in [HANDOFF.md](docs/HANDOFF.md).
