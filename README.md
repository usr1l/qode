# Qode

Qode connects a local model server to the open-source Codex runtime and provides a browser interface for interacting with it. Codex manages conversation history and saved sessions. The repository contains the application, configuration, startup scripts, model-loading tools, and automated tests.

`Qode` is the agent's name; `qode` is its terminal launcher. The repository and configuration directory remain `local-llm-harness`. The loaded model alias, `qode` in the documented setup, identifies the inference backend and is independent of the agent's name.

The application and Codex run on Linux. Windows users can run them through WSL2 while Windows LM Studio handles inference. This Windows/WSL2 arrangement has been tested; the native Linux procedure below still needs an end-to-end check on the target machine. Prompts are processed by the configured local model server. Internet access is optional and does not change which model handles requests.

This README covers setup, startup, model loading, daily use, and troubleshooting. Technical settings are documented in [the configuration reference](docs/CONFIGURATION.md), and verified results and remaining work are recorded in [the handoff](docs/HANDOFF.md).

## What needs to be running?

Three separate pieces must be available:

1. **LM Studio server**, which accepts model requests on port 1234.
2. **Qwen loaded into memory.** The configured model name for the documented setup is `qode`. To use a different name, edit the `model` setting in `~/.config/local-llm-harness/config.json`. The loader and application both use this setting. After changing it, unload the model under its old name, run the loader again, and restart the application. Use the new name in any commands that explicitly reference the model.
3. **Qode running on Linux.** Run `./qode` from the repository directory, then open <http://127.0.0.1:8765> in a browser. Windows users can run it through WSL2.

An open browser page does not prove the model is loaded. **Runtime ready means Codex started successfully**, not that LM Studio or Qwen is ready. Loading the model and starting the browser app are separate actions.

Downloading stores model files on disk. Loading puts a model into RAM and GPU memory for inference. Unloading frees that memory without deleting the downloaded files. A running server can have no model loaded.

## Requirements

- Linux with Bash and Python 3.10 or later. Windows users need WSL2 for the application.
- Linux Node.js and npm for the npm installation of Codex; Node 22 is the tested version. This integration requires Codex CLI **0.163.0**.
- LM Studio with the `lms` command and a downloaded Qwen3.8-27B UD-Q4_K_M model. The optional loading helper requires Python with `venv`/`pip` and `lmstudio==1.5.0` on the model-server operating system.
- For the documented Q4 profile: **32 GB system RAM and 8 GB dedicated GPU memory**, with partial CPU/GPU offload. **64 GB RAM is recommended** for longer contexts or other demanding applications. The tested GPU is an NVIDIA RTX 4070 Laptop GPU; these capacities do not guarantee equivalent performance on other hardware.
- **30 GB free SSD space** as an installation allowance for one model and supporting software. The installed model occupies approximately 17.4 GB. Additional models need additional space.
- Internet access for missing software/model downloads. Already-installed components can operate with the local model connection alone.

The application uses Python's standard library. Only the separate model-loading helper needs the optional Python dependency. There is no `setup.sh` installer or repository-level `npm install` workflow yet.

## One-time setup

Use the section for the machine that will run inference. Keep existing settings and downloaded models when repeating these steps. Commands with personal paths in the WSL2 section target the existing laptop; replace them for another account or distribution.

### Linux

Install the requirements using your distribution's package manager or existing language environments. Install LM Studio from its [official download page](https://lmstudio.ai/download), open it once, and make its `lms` command available. Keep the repository on the Linux filesystem and open a terminal in its directory.

Install the required Codex version in the Linux Node environment selected for the harness. Skip this command if that environment already provides 0.163.0. If another project needs a different Codex version, use a separate Node environment rather than replacing it.

```bash
npm install --global @openai/codex@0.163.0
```

The [official Codex installation guide](https://learn.chatgpt.com/docs/codex/cli) documents npm installation; this repository enforces the explicit version above. The application starts its own isolated Codex runtime with the local provider. You do not need to run an interactive `codex` login to use this application.

Create the model loader's environment once, from the repository directory:

```bash
python3 -m venv "$HOME/.local/share/local-llm-harness/model-loader"
"$HOME/.local/share/local-llm-harness/model-loader/bin/python" -m pip install -r requirements-model-loader.txt
```

Create a configuration only if one does not exist:

```bash
mkdir -p "$HOME/.config/local-llm-harness"
config="$HOME/.config/local-llm-harness/config.json"
if [ ! -e "$config" ]; then
  cp config.example.json "$config"
fi
command -v codex
```

Open that JSON file in your editor. Set `executable` to the absolute Linux path printed by `command -v codex`, `endpoint` to `http://127.0.0.1:1234/v1`, `model` to `qode`, and `context_tokens` to `32768`. Keep other example settings unless you intend to change them. Restart the app after changing saved configuration.

Download Qwen through LM Studio's model search, selecting the **UD-Q4_K_M GGUF** variant. Do this only if it is not already downloaded. Run `lms ls` to find its model key. The model key identifies the downloaded model; `qode` is the name assigned to its loaded instance.

The laptop uses a custom medium-reasoning descriptor named `harnessbench20261023/qwen38-27b-ud-q4-medium`. It is already installed there. A fresh model download does not recreate that descriptor or establish identical reasoning behavior. Use the actual downloaded key on another machine and verify its responses.

### WSL2 through Windows

The application and Codex belong in Linux; LM Studio and the loader environment belong in Windows for this arrangement. Do not install a second inference server inside WSL for these instructions.

On a new Windows machine, [install WSL2 and a Linux distribution](https://learn.microsoft.com/en-us/windows/wsl/install), Windows Python 3.10 or later, and [Windows LM Studio](https://lmstudio.ai/download). Open LM Studio once and download the Q4 model if needed. The existing laptop already has these components and the model descriptor.

Open **Windows PowerShell** and enter Linux with:

```powershell
wsl -d Ubuntu
```

The terminal now accepts Linux commands. On this laptop, select the existing Linux Node environment and open the repository:

```bash
export PATH="$HOME/.nvm/versions/node/v22.20.0/bin:$PATH"
cd "$HOME/projects/local-llm-harness"
```

On another installation, activate its Linux Node environment instead. Follow the Linux Codex installation and configuration steps above if they are missing. Skip the Linux LM Studio and loader-environment steps. In WSL, `command -v node`, `command -v npm`, and `command -v codex` should resolve to Linux tools; paths under `/mnt/c/` may select Windows installations. This laptop already has the pinned CLI, and its saved executable path is correct.

For WSL NAT networking, find the Windows host address in the Linux terminal:

```bash
ip -4 route show default
```

Set the JSON `endpoint` to `http://ADDRESS_AFTER_VIA:1234/v1`, using the numeric address in that output. The current saved address is `172.17.240.1`; it can change after a WSL restart. [Microsoft documents this NAT host-address connection](https://learn.microsoft.com/en-us/windows/wsl/networking). Mirrored networking can use localhost instead, but must be verified separately.

Open a **separate Windows PowerShell tab** for the model service. Create its Windows loader environment once:

```powershell
$repo = "\\wsl.localhost\Ubuntu\home\tkny\projects\local-llm-harness"
$modelEnv = "$env:LOCALAPPDATA\local-llm-harness\model-loader"
if (-not (Test-Path -LiteralPath "$modelEnv\Scripts\python.exe")) {
    python -m venv $modelEnv
    if ($LASTEXITCODE -ne 0) { throw "Could not create the loader environment." }
}
& "$modelEnv\Scripts\python.exe" -m pip install -r "$repo\requirements-model-loader.txt"
if ($LASTEXITCODE -ne 0) { throw "Loader dependency installation failed." }
```

This installs the pinned dependency into a dedicated environment. Repeating the package command is sufficient for practice; do not delete a working environment or downloaded model files. Continue with the WSL2 startup block below.

## Start everything

### 1a. Native Linux: start the model service and load Qwen

Run this in a **Linux terminal from the repository directory**, after completing setup:

```bash
lms daemon up
lms server start --port 1234 --bind 127.0.0.1
lms ls
```

The first command starts the inference daemon; the second enables its API server. The third lists downloaded models. If a command fails, resolve it before continuing. Enter the exact Q4 key from that list when prompted:

```bash
read -r -p "Downloaded Q4 model key: " model_key
"$HOME/.local/share/local-llm-harness/model-loader/bin/python" scripts/load_model.py \
  --config "$HOME/.config/local-llm-harness/config.json" \
  --model-key "$model_key"
```

Wait for `Loaded and verified` or `Reusing`, then run `lms ps`. It should show `qode`. This procedure uses the laptop's loader defaults; native Linux hardware and inference behavior still need verification. Continue at step 2.

### 1b. WSL2: start the Windows model service and load Qwen

Run this complete block in **Windows PowerShell**. If a command reports an error, resolve it before continuing.

```powershell
$repo = "\\wsl.localhost\Ubuntu\home\tkny\projects\local-llm-harness"
$config = "\\wsl.localhost\Ubuntu\home\tkny\.config\local-llm-harness\config.json"
$lms = "$env:USERPROFILE\.lmstudio\bin\lms.exe"
$modelPython = "$env:LOCALAPPDATA\local-llm-harness\model-loader\Scripts\python.exe"
$endpoint = [uri](Get-Content -LiteralPath $config -Raw | ConvertFrom-Json).endpoint

& $lms daemon up
if ($LASTEXITCODE -ne 0) { throw "LM Studio daemon startup failed." }
& $lms server start --port $endpoint.Port --bind $endpoint.Host
if ($LASTEXITCODE -ne 0) { throw "LM Studio server startup failed." }
& $modelPython "$repo\scripts\load_model.py" --config $config --model-key "harnessbench20261023/qwen38-27b-ud-q4-medium"
if ($LASTEXITCODE -ne 0) { throw "Model loading failed; read the error above." }
& $lms ps
```

The variables at the top name the repository, configuration, and programs. The `&` operator runs the program at a saved path. `daemon up` starts the inference daemon, `server start` enables its API, and `load_model.py` loads Qwen with the configured name and settings. The final `ps` command lists loaded models; it should show `qode`.

The tested laptop profile is Qwen3.8-27B Q4, 32,768 context, 0.22 GPU offload, q8 K/V cache, flash attention, batch 2048, and one prediction at a time. Do not substitute the Q8 model for this procedure.

Loading can take several minutes. Wait for `Loaded and verified` or `Reusing` before sending a prompt. Run one loader at a time; its discovery check cannot prevent a separate external program from loading another model concurrently.

The loader reuses a matching loaded instance. It stops with an explanation if settings conflict or another LLM is already loaded; it does not unload another model or add an extra copy. An existing server may report that it is already running. That does not prove it uses a newly changed address; see [connection problems](#the-model-service-cannot-be-reached).

### 2. Start the browser app

In a **Linux terminal**, including the WSL terminal:

```bash
cd "$HOME/projects/local-llm-harness"
./qode
```

Use your actual checkout directory if it differs. Keep this terminal open. It should print the browser address. `./start-flight.sh` remains a compatible entry point.

To make `qode` available outside the checkout, install a user-local symlink once in a **Linux terminal**, from the repository directory:

```bash
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/qode" "$HOME/.local/bin/qode"
export PATH="$HOME/.local/bin:$PATH"
```

`ln` refuses to replace an existing command. Keep `~/.local/bin` on PATH through your shell's startup file if your distribution does not already add it. Then run `qode` from any directory. `qode --help` lists launcher options, including `--config` and `--port`. This installs the command only; prerequisites and model loading remain separate.

The command-line entry point is `cli.py`. From the checkout, `python3 cli.py --help` lists the same options. `--config PATH` selects the saved settings file, `--port NUMBER` selects the browser port, and `--no-reload` disables development reload. Model-loading commands remain the separate procedure above.

On the documented laptop, `Start Local Harness.cmd` provides the same launch from Windows. It currently contains a specific distribution and checkout path. Both launchers start the app only; neither starts LM Studio nor loads Qwen.

If the app is already running from this checkout, use that instance. A second launch cannot bind the same port. Check <http://127.0.0.1:8765/health>; its `checkout` should match the repository you intend to run.

### 3. Open and test it

Open <http://127.0.0.1:8765> and send:

```text
Reply with exactly READY.
```

A reply verifies the full path from the browser through Codex to Qwen. Replies appear when finished, rather than one token at a time. Earlier short checks on this laptop took about 70 to 80 seconds; this is an observation, not a response-time guarantee.

## Qwen was unloaded. What do I run?

For native Linux, repeat the loader command from step 1a using the same model key. For the documented WSL2 setup, run this in **Windows PowerShell**, even if the browser app is still open:

```powershell
$repo = "\\wsl.localhost\Ubuntu\home\tkny\projects\local-llm-harness"
$config = "\\wsl.localhost\Ubuntu\home\tkny\.config\local-llm-harness\config.json"
$modelPython = "$env:LOCALAPPDATA\local-llm-harness\model-loader\Scripts\python.exe"
& $modelPython "$repo\scripts\load_model.py" --config $config --model-key "harnessbench20261023/qwen38-27b-ud-q4-medium"
```

If the model service is also stopped, use the full [startup procedure](#start-everything) instead. Reloading the same model name at the same endpoint does not require restarting the app.

For a new load, **idle unloading is disabled by default**. The model stays in memory between prompts, including when the browser or Qode app is closed. It uses RAM/VRAM while loaded; it does not keep generating while idle. Load it again after explicitly unloading it, stopping its LM Studio backend, or restarting the computer. Model files remain downloaded on disk.

To opt into automatic unloading, add `--ttl 3600` to a loader command for a one-hour idle timer, or use another positive duration in seconds. `--ttl 0` explicitly disables the timer. Reusing an already loaded instance preserves its existing setting; unload and reload once to change that instance's timer. See [LM Studio's idle-timeout documentation](https://lmstudio.ai/docs/developer/core/ttl-and-auto-evict).

If Qwen is absent and LM Studio does not automatically load or accept that model name, the next prompt fails and the page shows `Turn did not finish` with the provider error. The app does not load a model or resend the prompt automatically. After reloading, send a new prompt yourself. A failed attempt may remain in the saved conversation, so do not assume it was erased.

## Everyday controls

- **Send:** submit text, or attach one image with a question. Ctrl+Enter also sends.
- **Attachments and actions:** the plus button opens a menu for **Add image**, **Permissions**, **Commands**, **Thread settings**, and **Export chat**. The file picker stays hidden until you choose Add image; paste and screenshot attachment shortcuts still work. The menu closes after selection, on Escape, or when focus/click moves outside it. The composer shows the actual configured model on the right; its circular Send button becomes Stop during generation.
- **Composer layout:** the action and slash-command panels align to the full width above the message box. The action menu groups rows under Add and Controls, with icons, short descriptions, and shortcuts. Narrow screens hide the row descriptions to keep controls readable. The message box grows with your text and scrolls for longer drafts.
- **Models:** click the model name beside Send to list all downloaded language models on the configured LM Studio server, including Q4, Q5, Q8, and BF16 variants. Refresh updates the inventory; rows distinguish Loaded from Downloaded. Native presets sharing a model appear in one row; embedding models are excluded. Models whose maximum context is below Qode's configured window remain visible but disabled. Selecting a model explicitly loads it when needed and verifies that its actual context window covers Qode's configured window. The current conversation, instructions, draft, and image remain in place. The selected model reads the retained native conversation on the next turn. Selection applies across chats for this application session; restarting Qode restores the saved default, so select again if that alias is no longer loaded. No download, model-server startup, or hosted fallback occurs.
- **Reasoning effort:** the separate control beside the model name changes effort for subsequent messages without loading another model or clearing the conversation. Choices come from the selected model's capabilities. The current Qwen3.8 descriptor offers Off, Low, Medium, and Extra high; Qwen3.5 offers Off/On. Off uses Responses effort `none`; binary On uses `medium`. Model changes preserve a supported effort or select the new model's advertised default. Effort changes last for this application session; saved `reasoning_effort` sets the startup default. Controls lock during active requests. If the startup alias is not loaded, select a model first.
- **Permissions:** the orange access control beside the plus button opens the permission chooser directly. You can also choose **Permissions** from the plus menu or use **Thread settings > Permissions and approvals**. All three control the same application-session setting. **Full access** is the startup default, unless saved configuration selects another mode. **Default permissions** uses the native workspace sandbox with approval requests; **Read-only** uses the native read-only sandbox with approval requests. Select a mode while idle; it applies to subsequent turns and remains selected after a page refresh. These presets do not enable shell or file tools yet.
- **Slash commands:** type `/` at the start of an otherwise empty message to filter local actions. Use Up/Down and Enter, or click a result. Escape closes the list without removing the draft; Shift+Enter still inserts a newline. Commands are `/attach`, `/permissions`, `/new`, `/settings`, `/export`, and `/help`. A complete command also works with Send or Ctrl+Enter. Unknown command names remain in the draft with an error. Paths such as `/usr/local/bin/qode`, multiline messages, and slashes within ordinary text stay normal message content. These actions do not send a model turn. The menu's Commands option opens the same list while preserving existing draft text and images.
- **Approvals:** restricted modes display scoped native command/file requests as conversation cards with **Allow once**, **Deny**, and **Cancel turn**. Stop also cancels pending requests. Full access answers supported requests without prompts. Unsupported request types are rejected. Normal chat does not produce these cards while action tools remain disabled.
- **Attach an image:** use the file picker or paste an image into the prompt. Images are resized locally. The screenshot-list shortcut points to a fixed prototype folder; use the file picker if that folder is unavailable.
- **Instructions and context:** choose **Thread settings** from the plus menu, then edit instructions for subsequent turns. This does not change the model's loaded context size.
- **Stop:** request native Codex interruption and wait for confirmation. Qode displays any received partial reply as interrupted and retains the conversation ID. Send `continue` or another message in the same conversation to start a new turn. Codex may omit unfinished streamed text from its saved model history, so continuation is not an exact generation checkpoint. If Codex does not confirm interruption within five seconds, Qode stops its owned process and reports that fallback. Startup/connectivity requests can also be cancelled. Stop does not shut down LM Studio or unload Qwen.
- **Conversations:** the left sidebar lists saved chats, newest activity first. Select a chat to restore its saved messages on the right and continue it. Use **Load older chats** for additional results. On narrow screens, **Chats** opens the sidebar.
- **New chat:** start another conversation. Previous chats remain in the sidebar. The sidebar and main pane stay on the current conversation while a reply is running.
- **Thread settings:** choose this from the plus menu or type `/settings` to open the settings view for screenshots, instructions, opening a conversation by ID, permissions, and network controls. **Back to chat** returns to your conversation, preserving the draft, attached image, and selected conversation. The chat header contains no settings or export actions.
- **Resume a conversation:** select it in the sidebar, or paste its ID under **Settings**, then click **Open conversation**. Opening a conversation or choosing New chat returns to the Chat tab. Only this application's private Codex sessions are listed and opened.
- **Export:** choose **Export chat** from the plus menu or use `/export` to download the displayed messages as JSON. There is no export-import control yet.

Saved messages are restored from Codex when you select a chat or reload the page. The selected conversation, unsent text drafts, and per-chat instructions are saved in this browser's local storage. Image drafts stay in page memory, so send or remove an attached image before refreshing. Browser storage is tied to the browser profile and address; `localhost` and `127.0.0.1` have separate browser storage. Native chat history remains in the application's private runtime directory. Export interrupted partial text you want to keep, since Codex can omit unfinished output from native history.

The picker requires LM Studio's [native model API](https://lmstudio.ai/docs/developer/rest/load). It reuses a loaded instance with sufficient context. Otherwise it unloads the selected instance and any instances of the explicitly chosen target before loading. An unrelated loaded language model blocks a new load; unload it explicitly in LM Studio. Loading locks chat and configuration controls and cannot be cancelled through Stop. It requests the configured context window, Flash Attention, and GPU KV offload; GPU allocation, cache quantization, parallelism, and residency use LM Studio's settings. This differs from the optional operator loader's exact laptop profile. After a load failure the previous selection remains, but its instance may have been unloaded. Check LM Studio and refresh; an unverified load blocks another load until that target appears with sufficient context or you resolve the failure and restart Qode.

Descriptors pointing to the same weights can share one visible model entry through the user configuration's `model_aliases` mapping. Map each descriptor key to its verified base model key. Qode uses the base model's display name and prefers the mapped descriptor with the most reasoning options when that model is selected. It does not infer aliases from similar names or sizes. The local Qwen3.8 medium descriptor is mapped this way, so Medium appears as an effort choice instead of a second model name. Existing base-model instances expose their own capabilities until the model is selected through the grouped entry.

## Development reload

`./qode` enables live reload by default. Saving HTML, CSS, or JavaScript under `ui/` refreshes the browser automatically. Saving `server.py`, `cli.py`, or Python files under `local_harness/` restarts the Python server, then refreshes the browser. Detection normally takes about one to two seconds, plus runtime startup for a backend change. No additional dependency is required.

Reload waits for an active reply or interruption cleanup to finish. The selected conversation and unsent text are restored afterward. An unsent image pauses automatic page reload; send or remove it, then refresh. If Python cannot start after an edit, the launcher prints the error and waits for another Python change before retrying. Ctrl+C still stops the launcher.

To disable code watching and automatic browser refresh, run `./qode --no-reload`. Changes to saved configuration, shell scripts, or the supervisor itself require a manual restart. Live reload does not start LM Studio, load models, or resend prompts.

## Stop or restart

Press **Stop** in the page to cancel a reply. Press **Ctrl+C** in the Linux terminal that is running the app to stop the browser server. Closing only the browser tab leaves the server and model running.

For configuration changes or a manual restart, stop the app with Ctrl+C, run `qode` (or `./qode` from the checkout) again, and refresh the page. A browser refresh alone does not reload saved backend configuration. When live reload is enabled, supported source changes use the automatic procedure above.

To release Qwen's memory after use, first finish or cancel the reply. With native Linux inference, run this in a **Linux terminal**:

```bash
lms unload qode
lms ps
```

With Windows-hosted inference, run this in **Windows PowerShell**:

```powershell
& "$env:USERPROFILE\.lmstudio\bin\lms.exe" unload qode
& "$env:USERPROFILE\.lmstudio\bin\lms.exe" ps
```

The name should disappear from the loaded-model list. These commands target only that instance and do not delete model files or conversations. The model server and browser app can remain running. Use the reload command when you want to chat again; you do not need to download the model again.

For a loading/unloading practice cycle: load Qwen, get a reply in the browser, unload it, confirm it has disappeared from `lms ps`, reload it, and send another prompt. Check the loaded list before sending prompts to avoid confusing an unloaded model with an application failure.

## Network access and offline use

**Auto** is the default. It checks internet reachability and falls back to offline operation if the check fails. **Offline** skips that check. Apply changes under **Settings > Network access** while no request is active.

Both modes use the configured local model. Neither switches to a cloud model. Telemetry remains disabled. Web-search/network tools are not exposed to the model yet, so Auto currently governs availability rather than giving the assistant browsing capability.

The browser setting lasts until the app restarts. Save `"network_mode": "offline"` or `"auto"` in the app configuration to change the startup default. Offline keeps the local model connection available; it is not a laptop-wide firewall or a guarantee about other programs' traffic.

## Quick manual test

Use a new conversation for these checks:

1. Send `Remember the code MAPLE-482. Reply only READY.` Expect `READY`.
2. Copy the conversation ID. Select New chat, resume the copied ID, and ask `What code did I give you?` Expect `MAPLE-482`.
3. Apply Offline, send `What is 2+2? Reply only the number.`, and expect `4`. Restore Auto afterward.
4. Attach a simple local image and ask what is visible. Compare the answer with the actual image.
5. Request a longer answer, click Stop, and check that you can send another prompt afterward.

These check application behavior. They are not a model benchmark, proof of internet isolation, or a test of 64K/128K reliability.

## Troubleshooting

### The page opens, but prompts fail

With native Linux inference, run `lms server status` and `lms ps` in Linux. With Windows-hosted inference, run these in **Windows PowerShell**:

```powershell
& "$env:USERPROFILE\.lmstudio\bin\lms.exe" server status
& "$env:USERPROFILE\.lmstudio\bin\lms.exe" ps
```

The expected loaded name is `qode`. An empty list means nothing is loaded. Downloaded models are not the same as loaded instances. Use the reload procedure above. If the loader reports a conflict, finish that instance's work and explicitly unload its name before loading the intended configuration.

### The model picker says it cannot reach Qode

The browser cannot reach its Qode helper. Start or restart `qode web` in the WSL/Linux terminal, then refresh the page after preserving any unsent image or interrupted reply. Exit an active Qode terminal frontend first; the browser and terminal use the same state directory and permit only one frontend at a time. Starting plain `qode` opens the terminal frontend and does not serve the browser. This error differs from an LM Studio inventory error, which appears as `Cannot list models` with the server's explanation.

### The model service cannot be reached

Start the model server using the appropriate startup procedure. Confirm the saved `endpoint` in `~/.config/local-llm-harness/config.json` matches its address and port. Native same-host Linux inference uses `127.0.0.1`. The documented WSL NAT setup reaches Windows through a host IP; WSL's `127.0.0.1` is not the configured Windows endpoint.

If the address changed after restarting WSL, inspect it in the **WSL Linux terminal**:

```bash
ip route show default
```

For this NAT setup, the address following `via` is the Windows-host address to check. Update the app's `endpoint` to `http://THAT_ADDRESS:1234/v1`, restart the app, and bind the Windows model server to that address. A running model server may need an explicit stop/start to change its bind address. Finish other work using it first. Do not substitute `0.0.0.0` or enable CORS as a connection workaround; this app connects from its backend.

### The page will not open, or the port is occupied

Read the Linux terminal output. A bad configuration or unsupported Codex version prevents startup. If port 8765 is occupied, check `/health` before deciding whether the existing server is this checkout. Do not terminate an unidentified process just to free the port.

The adapter requires Codex CLI **0.163.0**. Updating the installed CLI can prevent startup until that version is restored or the integration is updated and verified.

### It seems slow or times out

The page displays an answer after the turn finishes or an interrupted partial reply after Stop. Generation has no total response deadline. Qode also keeps the local transport active during silent model processing, so that silence does not trigger Codex's transport idle guard. Use Stop if you want to end the request; an unresponsive model can otherwise keep waiting.

The default output ceiling is 16,384 tokens within a 32,768-token context. Codex uses 95% of the configured window, or 31,129 tokens. Qode reserves the output allowance plus 2,048 tokens of additional headroom within that usable window, setting automatic compaction to 12,697 tokens. This ceiling does not force a long reply or guarantee that a large new prompt fits. Reasoning can consume part of the provider's output budget. See [configuration](docs/CONFIGURATION.md) for changing these settings. Automatic 64K/128K expansion is not implemented.

Start with the tested 4-bit model and 32K context. Larger contexts or another quantization can change memory use and latency. Automatic expansion to 64K or 128K is not implemented. The app does not retry failed turns automatically.

### The model loader command cannot be found

Run the optional environment setup for the operating system hosting LM Studio. Use that environment's Python executable. The maintained helper lives in this repository; startup no longer depends on a dated benchmark folder.

## Automated tests and development

From **Linux**, including WSL2:

```bash
cd /home/tkny/projects/local-llm-harness
python3 -m unittest discover -s tests -v
```

The default suite needs no internet, GPU, model server, or LM Studio SDK. Native Codex tests are skipped unless you provide the executable:

```bash
CODEX_NATIVE_TEST_EXECUTABLE="$(command -v codex)" \
  python3 -m unittest discover -s tests -v
```

Activate the intended Linux Node/Codex environment before that command. Those additional tests use installed Codex with a fake local provider. They do not replace real-model checks. You can edit the same repository from Linux Codex or Windows tools. Editing from Windows does not make the application a native Windows program.

Read [CONFIGURATION.md](docs/CONFIGURATION.md) for architecture/settings, [HANDOFF.md](docs/HANDOFF.md) for verified results and remaining work, [AGENTS.md](AGENTS.md) for development instructions, [HARNESS_COMPARISON.md](docs/HARNESS_COMPARISON.md) for selection evidence, and [FILE_ACCESS_PLAN.md](docs/FILE_ACCESS_PLAN.md) for retained operation policy.

## Keeping this guide current

When a feature changes how a person starts, uses, stops, or recovers the app, update these instructions in the same change. Show commands that work from a fresh terminal, name the shell, state the expected result, and explain recovery. Label planned features and remove superseded commands.

Upstream references: [LM Studio server commands](https://lmstudio.ai/docs/cli/serve/server-start), [model loading](https://lmstudio.ai/docs/python/manage-models/loading), and [idle unloading](https://lmstudio.ai/docs/developer/core/ttl-and-auto-evict).
