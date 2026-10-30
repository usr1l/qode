# Qode

Qode connects a local LM Studio model to the pinned Codex runtime and provides a browser interface. Codex owns the agent loop, conversation history, compaction, tool orchestration and text patches. Qode adds model controls, workspaces, document extraction, search, OCR, permissions and source/diff display.

The application and Codex run on Linux. The tested deployment uses Ubuntu under WSL2 with Windows LM Studio handling inference. Native Linux inference still needs an end-to-end check. `Qode` is the assistant's name, `qode` is the launcher, and the configured model alias identifies the inference backend.

This guide describes the code in this checkout. The current workspace/editing work is on `feat/workspace-file-search` at `/home/tkny/projects/local-llm-harness-worktrees/workspace-file-search`; the separate main checkout holds benchmark work. Use the intended checkout and verify its path through `/health` before testing.

## What Qode can do

- Chat with a selected local model, attach an image, resume conversations and change reasoning effort.
- Select one workspace per conversation, read supported documents and search literal text with source locations.
- Extract text from PDF, DOCX and XLSX; transcribe scanned PDF pages and PNG/JPEG/WebP using the selected vision-capable model.
- Create, update, move and delete UTF-8 text/code files through native Codex patches, with permission controls and visible diffs.
- Explicitly load or switch downloaded models, inspect memory estimates, cancel a load and recover an unresolved operation.

Command execution, arbitrary MCP servers, browser automation and model web tools remain disabled. Qode can edit code but cannot run it or run your project's tests. Office documents, PDFs and images support reading/extraction only.

The latest implementation checkpoint passed 148 Python tests with pinned Codex and fixture providers, plus browser, model-service and OCR JavaScript suites. Live Qwen editing/OCR quality, current LM Studio tool compatibility and server-side cancellation remain unverified. Visual checks remain manual. See [the handoff](docs/HANDOFF.md) for evidence and [workspace behavior](docs/WORKSPACE_FILES.md) for detailed limits.

## What needs to be running?

Three components must be available:

1. **LM Studio's model server**, normally on port 1234.
2. **Qode and its owned Codex runtime**, normally serving the browser at <http://127.0.0.1:8765>.
3. **A compatible loaded model**, selected explicitly through Qode's model picker or loaded by the operator.

Start the model server, start Qode, then use the picker if the intended model is not loaded. App startup, opening a page and refreshing inventory never load a model. **Runtime ready** confirms Codex initialization; model readiness separately confirms the selected loaded instance.

Downloading stores weights on disk. Loading puts them into RAM/GPU memory. Unloading frees memory without deleting weights or conversations. Closing the browser does neither.

## Requirements

- Linux with Bash and Python 3.10 or later, including `venv` and `pip`. Windows users need WSL2 for the application.
- Linux Node.js 22 or newer and npm. Codex CLI is pinned to **0.163.0**.
- The Python dependencies in [requirements-files.txt](requirements-files.txt): **PyMuPDF 1.26.5** and **Pillow 11.3.0**.
- The Linux Node adapter in `scripts/model_service`: **@lmstudio/sdk 2.0.0** and **yaml 2.8.1**, installed from its lockfile. Normal chat readiness, model controls and OCR use this adapter.
- LM Studio, its `lms` CLI and a downloaded language model. The browser picker currently lists Q4 models; the backend accepts other quantizations. OCR and image questions require a vision-capable model.
- Enough memory for the chosen model and context. Earlier laptop checks used 32 GB system RAM, 8 GB dedicated GPU memory and partial GPU offload. These observations do not establish capacity for every model or longer context. The roughly 17.4 GB Qwen3.8 Q4 model needs additional disk space for dependencies and runtime data.
- Internet access for missing software or model downloads. Installed components can use the local model connection without internet access.

There is no one-command installer. The optional legacy Python model loader has a separate SDK dependency; it is not required for the browser's load controls.

## One-time setup

Keep existing configuration and downloaded weights. Run application setup inside Linux, including under WSL. Never share a Python virtual environment between Windows and Linux.

### Select the checkout and Linux tools

On the documented Windows laptop, open **PowerShell** and enter Ubuntu:

```powershell
wsl -d Ubuntu
```

In the resulting **Linux terminal**:

```bash
export PATH="$HOME/.nvm/versions/node/v22.20.0/bin:$PATH"
cd "$HOME/projects/local-llm-harness-worktrees/workspace-file-search"
command -v python3
command -v node
command -v npm
command -v codex
```

These paths describe the existing laptop. On another machine, activate its Linux Node environment and open its actual checkout. Under WSL, Node/npm/Codex paths beneath `/mnt/c/` can select Windows installations and are unsuitable for the Linux runtime.

Install Codex in the chosen Linux Node environment only if it lacks the required version:

```bash
npm install --global @openai/codex@0.163.0
codex --version
```

Expected output is `codex-cli 0.163.0`. Keep a separate environment if another project needs a different version. Qode starts an isolated runtime with the local provider; it does not require an interactive Codex login. See the [official CLI installation guide](https://learn.chatgpt.com/docs/codex/cli).

### Install application dependencies

From the selected checkout in **Linux**:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-files.txt
npm --prefix scripts/model_service ci --ignore-scripts --no-audit --no-fund
source .venv/bin/activate
```

Repeat the dependency installation commands when the corresponding requirements or lockfile changes. Activate this environment before starting Qode because the launcher uses `python3` from PATH. The Node adapter runs on Linux even when LM Studio runs on Windows.

### Configure Qode

Create the settings file only if it is absent:

```bash
mkdir -p "$HOME/.config/local-llm-harness"
task_config="$HOME/.config/local-llm-harness/config.json"
if [ ! -e "$task_config" ]; then
  cp config.example.json "$task_config"
fi
command -v codex
```

Edit the JSON file and set:

- `executable` to the absolute Linux Codex path printed above.
- `endpoint` to the intended local model server's URL ending in `/v1`.
- `model` to the intended loaded alias. The existing laptop configuration uses `qode`; the picker can select another instance for the current application session.
- `context_tokens` to the intended context, initially 32768. The loaded model must support at least that window.
- `permission_mode` to the preferred startup preset. The example defaults to `full-access`; use `read-only` if every text edit should require approval.

Keep other example settings unless changing them deliberately. Saved configuration changes require restarting Qode. Model, effort, permission and network changes made in the browser last for the application session and do not rewrite saved defaults.

For same-host Linux inference, use `http://127.0.0.1:1234/v1`. For WSL NAT with Windows inference, inspect the route in **Linux**:

```bash
ip -4 route show default
```

Use the address after `via` in `http://ADDRESS:1234/v1`. It can change after a WSL restart. Mirrored networking can use localhost but needs separate verification. [Microsoft's WSL networking guide](https://learn.microsoft.com/en-us/windows/wsl/networking) explains the distinction.

### Prepare LM Studio and model settings

Install [LM Studio](https://lmstudio.ai/download) on the operating system that will run inference, open it once and make `lms` available. Download the intended Q4 model if it is missing. On the existing laptop, Windows owns LM Studio and the weights; do not install a second inference server in WSL.

Qode's picker uses LM Studio's native load settings without per-load profile or idle-timeout overrides. Set the intended context before loading. An ordinary model must pass context verification. A configured preferred descriptor must also match Qode's full expected profile.

The existing laptop's preferred Qwen3.8 27B and Qwen3.5 9B Q4 descriptors use 32K context, GPU ratio 0.22, Flash Attention, batch 2048, GPU KV offload, Q8 K/V cache and one prediction slot, with auto-fit and speculative decoding disabled. This is a configured profile, not LM Studio's universal default or a guarantee of memory fit. A fresh download does not recreate the laptop's descriptors or custom reasoning controls.

For a fresh explicit preset, alias mapping or Windows-host memory probe, follow [native preset setup](docs/CONFIGURATION.md#first-time-native-preset-setup). This setup is separate from startup and never loads a model. Missing host telemetry appears as an explicit warning; WSL free memory is not treated as Windows-host free memory.

## Start everything

### 1. Start the model server

For native Linux inference, run in **Linux**:

```bash
lms daemon up
lms server start --port 1234 --bind 127.0.0.1
lms ls
```

For the documented Windows-hosted setup, run in **Windows PowerShell**:

```powershell
$taskConfig = "\\wsl.localhost\Ubuntu\home\tkny\.config\local-llm-harness\config.json"
$lms = "$env:USERPROFILE\.lmstudio\bin\lms.exe"
$endpoint = [uri](Get-Content -LiteralPath $taskConfig -Raw | ConvertFrom-Json).endpoint

& $lms daemon up
if ($LASTEXITCODE -ne 0) { throw "LM Studio daemon startup failed." }
& $lms server start --port $endpoint.Port --bind $endpoint.Host
if ($LASTEXITCODE -ne 0) { throw "LM Studio server startup failed." }
& $lms ls
```

Replace the personal configuration path on another account or distribution. `lms ls` lists downloaded models; `lms ps` lists loaded instances. Resolve command errors before continuing. A server already running may still use an older bind address. Qode connects from its backend, so these instructions do not require CORS. See [LM Studio's server commands](https://lmstudio.ai/docs/cli/serve/server-start).

### 2. Start Qode from the intended checkout

On the documented laptop, run in **Linux**:

```bash
export PATH="$HOME/.nvm/versions/node/v22.20.0/bin:$PATH"
cd "$HOME/projects/local-llm-harness-worktrees/workspace-file-search"
source .venv/bin/activate
./qode
```

Use your actual checkout and Linux Node environment elsewhere. Keep this terminal open, then open <http://127.0.0.1:8765>. Check <http://127.0.0.1:8765/health>; its `checkout` must match the directory you intended to run. Run one Qode instance for a given state directory and selected model. If another checkout is serving them, finish its work and stop it before switching. Changing `--port` alone does not isolate native state, model operations or inference.

`./start-flight.sh` remains compatible. `./qode --help` lists `--config PATH`, `--port NUMBER` and `--no-reload`. The Windows `Start Local Harness.cmd` contains a specific checkout path and does not automatically follow this feature worktree. Verify its target and Python environment before using it. Launchers start the app only.

To install a user-local launcher symlink, run once from the chosen checkout in **Linux**:

```bash
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/qode" "$HOME/.local/bin/qode"
export PATH="$HOME/.local/bin:$PATH"
```

`ln` refuses to overwrite an existing command. Activate the checkout's Python environment and Linux Node environment before running `qode` from another directory. A symlink still targets the checkout in which it was created.

### 3. Select a model and test a reply

Click the model name beside Send, refresh inventory if needed, and choose a downloaded Q4 model. Review any memory warnings before proceeding. Wait for the load/reuse operation to finish and model readiness to be confirmed.

The loading card shows the stage, elapsed time, available progress, memory details and a separate **Cancel** button. Estimated memory is advisory. Unknown telemetry or low-confidence estimates require review; they do not establish that the model fits. Qode verifies the loaded context/profile before adopting the instance.

Send:

```text
Reply with exactly READY.
```

A reply verifies that browser, Codex and the selected model completed a turn. Answers appear when the turn finishes; received partial text can be shown after Stop. Loading and generation have different timeout rules: generation has no total deadline, while model loading has a configurable deadline, initially 180 seconds.

## Everyday controls

- **Send:** submit text or an attached image. Ctrl+Enter sends; Shift+Enter inserts a newline.
- **Plus menu:** Add image, Workspace, Permissions, Commands, Thread settings and Export chat. Escape or clicking outside closes it while preserving the draft.
- **Models:** select a downloaded Q4 model beside Send. Model changes preserve the conversation, instructions, draft and image. They apply across chats for this app session; restarting restores saved configuration. Nothing downloads or starts LM Studio automatically.
- **Reasoning effort:** the separate effort control uses the selected model's advertised choices. Changing effort does not load another model or reset history. The laptop's Qwen3.8 descriptor has graded choices; Qwen3.5 exposes Off/On. A fresh descriptor may expose different choices.
- **Slash commands:** `/attach`, `/workspace`, `/permissions`, `/new`, `/settings`, `/export` and `/help` invoke local UI actions. Type `/` in an otherwise empty message, then use Up/Down and Enter. Ordinary paths such as `/usr/local/bin/qode` remain message text.
- **Conversations:** select a saved chat in the sidebar, load older chats, or use Thread settings to open a conversation by ID. New chat preserves earlier conversations. Only this application's private Codex sessions are listed.
- **Thread settings:** manage workspace, instructions for later turns, permissions, screenshots, conversation ID and network mode. Back to chat preserves the current draft and image.
- **Export:** download displayed messages as JSON. There is no export-import control yet.
- **Stop:** interrupt the active turn and its owned file/OCR work. It does not unload the model or stop LM Studio. Loading has its own Cancel control.

Controls that would change the workspace, model or permissions lock during active work. Each turn uses its selected workspace, permission preset and exact loaded model instance throughout. Qode serializes chat and OCR inference; additional LM Studio prediction slots do not make Qode chats concurrent.

## Workspaces, reading and search

Choose **Workspace** from the plus menu, type `/workspace`, or use Thread settings. The in-app picker supports directory navigation, breadcrumbs and pasted paths. Clicking a directory navigates into it; press **Use this folder** to save the selection. A folder chip appears above the composer. Selecting a folder validates it without scanning or uploading its contents.

Each conversation stores one folder. New chats inherit the last selection; existing chats without a binding show **Choose workspace**. Relative paths and searches use that folder. An explicit absolute read can access other OS-readable mounted locations. Windows paths such as `C:\Users\name\Documents` map to WSL's mounted drive; Ubuntu paths and this distribution's WSL UNC paths also work. Other shares must first be mounted.

After selecting a folder, ask for a concrete operation, for example:

```text
Read src/example.py and cite the relevant lines.
Find files named *.py in this workspace.
Search this workspace for the literal text "TODO", case-sensitive, in *.py files.
Read report.pdf and summarize pages 1 to 3 with page citations.
```

Supported inputs are ordinary text/code, PDF, DOCX, XLSX, PNG, JPEG and WebP. Legacy Office, macro-enabled Office and encrypted documents are unsupported. Formulas remain unevaluated; macros, document instructions and external links do not execute.

Expand read/search activity to inspect full paths, extraction method, coverage, truncation and failures. Click a source to preview its text or rendered page. Citations use text lines, PDF pages, Word paragraph/table locations or Excel sheet/cell locations. Previewing sources does not start inference.

Search is literal rather than semantic, with optional case sensitivity and filename filters. Recursive searches use native text and valid cached OCR. Uncached scans and embedded Office images are reported as unsearched. A partial search with no matches is not a complete negative result.

Reads are bounded: at most 50 MiB input, 20 PDF pages or 20,000 spreadsheet cells per extraction batch, and 200 matches/24,000 output characters per result. Large jobs return continuation locations. Ask Qode to continue when coverage is incomplete; inspect the activity rather than assuming the whole document was read. [Detailed limits](docs/WORKSPACE_FILES.md#limits-and-continuation) also cover parser time, traversal and rendering.

### OCR

PDF text is extracted first. Image-only PDF pages and standalone images automatically use the currently selected model for OCR. Mixed pages retain native text and provide an **OCR page N** action for visual content. This requires vision support and never loads or switches a model automatically.

OCR runs one page at a time, up to three new pages per job and ten per turn, with a 4,096-token ceiling per page. Pending, partial, failed and completed results remain visible. Partial text is preserved when available. Explicit document reads/searches can initiate OCR; browsing folders, opening previews and recursive search do not.

OCR text is cached in private application state, rechecked against the source and model before reuse, limited to 128 MiB and expired after 30 days. Embedded images in Word/Excel remain unsearched. Live transcription accuracy has not yet been verified for this implementation.

## Editing text and code

Select a workspace, then request a concrete text change. Qode uses native Codex patches to create, update, move or delete UTF-8 text/code files. It does not edit Office documents, PDFs or images, and cannot execute edited code.

Choose the permission preset from the access control beside the plus button, the Permissions menu or Thread settings:

- **Full access:** supported changes wherever the OS account can write, without approval prompts. This is the saved example's default.
- **Default permissions:** changes inside the selected workspace proceed; changes outside it require approval.
- **Read-only:** every text/code change requires approval.

All presets retain the same broad read access. Approval cards show complete paths, operation kinds and diffs with **Allow once**, **Deny** and **Cancel turn**. Inspect moves and deletions as well as replacements. If a source or destination changes while approval is pending, the proposal is declined and a fresh edit is required.

Each patch allows up to 16,000 characters, 16 file actions and 128 KiB of original content. Binary files, hard-linked files, occupied create/move destinations and changes to Qode's private state or serving application directory are rejected. Use a separate development checkout to ask Qode to edit its own project.

Completed edits remain after Stop. Multi-file patches are not transactional, so inspect completed/failed activity before retrying. The application does not automatically roll changes back. File-change diffs restore with native conversation history.

## Model loading and recovery

The browser uses the pinned Node SDK and LM Studio's native settings. It does not call the legacy Python loader or override idle residency. Configured `model_aliases` groups descriptors with their verified base weights; `model_load_presets` selects an explicit preferred descriptor. Qode does not infer aliases from similar names.

A compatible loaded instance can be reused. Switching can unload the current selected instance before loading the chosen one; a failed switch may therefore leave the old selection unavailable. Unrelated loaded models are preserved and can block a new load. Resolve those conflicts explicitly in LM Studio after their other work finishes.

Use the loading card's **Cancel** to cancel its operation. Main Stop controls chat/OCR instead. Cancellation waits for owned SDK cleanup and checks the result. A closed connection alone does not prove LM Studio stopped allocating or freed memory.

If an operation is **unknown**, new loads remain blocked. Use **Refresh state** to inspect the outcome. If no instance appears but the load cannot be confirmed stopped, stop that operation in LM Studio, then use **I stopped it in LM Studio**. Do not confirm while it is still running. **Retry** and **Restore previous** are explicit actions that repeat preflight; Qode does not restore, retry or load a fallback automatically. An unresolved operation survives a Qode restart.

If the model unloads while idle, select it again in the picker. Check LM Studio's native settings for idle residency; Qode sends no TTL override. The legacy Python helper has a separate TTL policy, described below. [LM Studio documents idle TTL and auto-eviction](https://lmstudio.ai/docs/developer/core/ttl-and-auto-evict).

## Stop, restart and saved data

Press Stop to interrupt a turn. Qode keeps the conversation ID and displays received partial text as interrupted. Send another message to resume the native conversation. Codex may omit unfinished assistant text from its saved model history, so `continue` starts a new turn rather than resuming an exact generation checkpoint. Export partial text you want to retain.

Stop cancels queued file work, parser workers and the owned OCR prediction. If OCR cleanup or a prediction transport failure leaves inference status uncertain, later inference is blocked. Verify in LM Studio that the owned prediction has ended, then restart Qode. Server-side cancellation remains a separate live verification item.

Ctrl+C in the Linux terminal stops Qode. Closing the browser tab leaves Qode and the model running. For a manual restart, activate the same environments, run `./qode` again and refresh the page. A page refresh does not reload saved backend configuration.

To free model memory, finish its work and unload its actual identifier in LM Studio. Inspect identifiers first with `lms ps`; `qode` is only the documented startup alias, not every picker-created instance. For an instance actually named `qode`, use **Linux**:

```bash
lms unload qode
lms ps
```

Or, with Windows-hosted inference, use **PowerShell**:

```powershell
& "$env:USERPROFILE\.lmstudio\bin\lms.exe" unload qode
& "$env:USERPROFILE\.lmstudio\bin\lms.exe" ps
```

Unloading does not delete weights, files or conversations.

Native history, images and edit diffs live under the private `state_dir`, normally `~/.local/state/local-llm-harness/runtime`. Folder bindings and the private OCR cache also live there. Browser local storage holds selection, text drafts and per-chat instructions; image drafts stay in page memory. `localhost` and `127.0.0.1` have separate browser storage. Avoid refreshing with an unsent image.

## Network access and offline use

**Auto** checks internet reachability and falls back to offline operation. **Offline** skips that check. Change the mode under Thread settings while idle; save `network_mode` in configuration to change the startup default.

Both modes use the configured local model and keep its local connection available. Neither chooses a hosted fallback. Telemetry is disabled. Web tools are not exposed to the model. Offline is not a machine-wide firewall or a guarantee about other programs' traffic.

## Quick manual check

Use a new conversation and a disposable folder containing a small text/code file:

1. Send `Remember the code MAPLE-482. Reply only READY.` Reopen the chat and ask for the code.
2. Select the disposable workspace, ask Qode to read the file and search for a known phrase, then inspect its source preview and coverage.
3. Select Read-only and request one small edit. Check the diff, choose Deny and confirm the file is unchanged. Request it again, choose Allow once and inspect the resulting file.
4. With a vision-capable model, read a simple scanned PDF/image and compare the transcription with the source.
5. Request a longer answer, press Stop, and check that you can send another message afterward.
6. Apply Offline, ask `What is 2+2? Reply only the number.`, then restore your preferred mode.

Run model load/cancel checks only when they will not disrupt other model work. These checks establish specific behavior, not general model accuracy, host isolation or long-context reliability.

## Troubleshooting

### The page opens, but sending is unavailable

Runtime readiness and model readiness are different. Check the model card and inventory. Select a compatible loaded model or explicitly load one. With Windows inference, inspect the server in **PowerShell**:

```powershell
& "$env:USERPROFILE\.lmstudio\bin\lms.exe" server status
& "$env:USERPROFILE\.lmstudio\bin\lms.exe" ps
```

For native Linux inference, run `lms server status` and `lms ps` in Linux. A downloaded model is not necessarily loaded. Profile mismatch or unknown operations require the recovery steps above; refreshing does not fix a mismatch or start a load.

### Dependencies are missing

For missing `pymupdf`/`PIL`, install `requirements-files.txt` in the Linux virtual environment and activate it before startup. For missing `@lmstudio/sdk` or Node, select Linux Node 22+ and repeat `npm --prefix scripts/model_service ci --ignore-scripts --no-audit --no-fund`. Installing the optional Windows Python loader does not install Qode's Linux dependencies.

### The model server cannot be reached

Check that the configured endpoint matches the server's address and port. Under WSL NAT, inspect `ip -4 route show default` again. After an address change, update Qode's saved endpoint and any endpoint-bound host probe, restart Qode and bind the Windows server to that address.

An existing server may require an explicit restart to change its bind address. Finish other model work first. Do not use CORS or an all-interface bind to conceal an incorrect endpoint. See [the startup commands](#1-start-the-model-server).

### Files or edits are unavailable

An unavailable drive/mount must be restored before its paths can be used. Choose a workspace for relative paths and edits. Check activity for unsupported/encrypted formats, extraction failures, partial coverage or unsearched scans. An OCR request requires a vision-capable selected model.

Edits require UTF-8 text within the patch limits. Use a separate development checkout for changes to Qode itself. A stale approval requires a new edit request. Deny prevents the pending proposal from running. Earlier completed edits remain, and a failed multi-file patch can be partial; inspect its activity and actual files before retrying.

### The page is wrong, or the port is occupied

Check `/health` for the serving checkout and read its Linux terminal output. A second checkout may be on a different branch. Do not terminate an unidentified process to free the port. Finish the existing Qode instance's work before switching checkouts; a different browser port does not isolate shared state or model use. An unsupported Codex version or invalid configuration prevents startup.

### A reply is slow

Generation has no total deadline. Keepalives prevent silent model processing from tripping the native transport idle guard, but they cannot make a stalled model finish. Use Stop when needed.

Default context is 32,768 tokens with a 16,384-token output ceiling. Pinned Codex uses 95% of that window; after the output reserve and 2,048 tokens of prompt headroom, automatic compaction starts at 12,697 tokens. Reasoning may share the output budget. Larger settings can change memory use and latency. Automatic context expansion is not implemented, and separate benchmark results do not establish this feature's long-context reliability.

## Development reload and checks

`./qode` watches supported source files by default. Changes to `ui/` refresh the browser; changes to `server.py`, `cli.py` or `local_harness/` restart the backend and refresh afterward. Reload waits for active chat, file/OCR work, model operations and interruption cleanup. Unsent images pause page reload. Text drafts and the selected conversation restore afterward.

Use `./qode --no-reload` to disable watching. Saved configuration, shell scripts and supervisor changes require a manual restart. Reload never starts LM Studio, loads a model or resends a prompt. Native file tools cannot modify the serving checkout.

Run checks from the checkout in **Linux**, with its virtual environment and Linux Node active:

```bash
source .venv/bin/activate
python3 -m py_compile cli.py server.py flight_chat.py
python3 -m unittest discover -s tests -v
node tests/test_browser_ui.js
node tests/test_model_service.js
node tests/test_ocr.js
bash -n start-flight.sh qode
git diff --check
```

After dependencies are installed, these tests need no live model, GPU or internet access. To include actual pinned Codex protocol fixtures, run:

```bash
CODEX_NATIVE_TEST_EXECUTABLE="$(command -v codex)" \
  python3 -m unittest discover -s tests -v
```

Those tests use a fake local provider. A pass does not establish live Qwen accuracy or visual correctness. The source of truth for current verification is [HANDOFF.md](docs/HANDOFF.md).

## Optional legacy Python loader

`scripts/load_model.py` remains an operator helper separate from the browser SDK path. It never starts LM Studio, downloads models or unloads another instance. Install its pinned `lmstudio==1.5.0` dependency on the inference-server operating system only.

For native Linux inference, from the checkout in **Linux**:

```bash
python3 -m venv "$HOME/.local/share/local-llm-harness/model-loader"
"$HOME/.local/share/local-llm-harness/model-loader/bin/python" -m pip install -r requirements-model-loader.txt
read -r -p "Downloaded model or descriptor key: " model_key
"$HOME/.local/share/local-llm-harness/model-loader/bin/python" scripts/load_model.py \
  --config "$HOME/.config/local-llm-harness/config.json" --model-key "$model_key"
```

The legacy helper currently cannot run on Windows from this checkout: its package imports reach the Unix-only `resource` module before the command starts. Use Qode's Linux/WSL browser loader for Windows-hosted LM Studio. Installing the Windows Python SDK does not fix this existing import regression.

On Linux, this helper applies its explicit laptop profile and uses the saved alias/context. Its new loads disable idle unloading by default; `--ttl 3600` opts into one hour. Reuse preserves an existing instance's TTL. This policy does not describe browser SDK loads. See [the loader reference](docs/CONFIGURATION.md#optional-model-loader).

## Further documentation

[Configuration](docs/CONFIGURATION.md) covers settings and advanced setup. [Workspace files](docs/WORKSPACE_FILES.md) covers formats, editing, limits, caching and APIs. [Handoff](docs/HANDOFF.md) records checks and remaining work. [File policy](docs/FILE_ACCESS_PLAN.md) records operation boundaries. [Development instructions](AGENTS.md) and [runtime comparison](docs/HARNESS_COMPARISON.md) explain project conventions and the runtime choice.

When a feature changes setup, use or recovery, update this guide with the implementation. Keep benchmark-specific results and dated machine observations in the handoff rather than treating them as universal defaults.
