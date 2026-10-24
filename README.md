# Local LLM Harness

Local LLM Harness connects a local model server to the open-source Codex runtime and provides a browser interface for interacting with it. Codex manages conversation history and saved sessions. The repository contains the application, configuration, startup scripts, model-loading tools, and automated tests.

The supported setup runs Qwen in Windows LM Studio, with the application and Codex running in Ubuntu WSL. Prompts are processed by the configured local model server. Internet access is optional and does not change which model handles requests.

This README covers setup, startup, model loading, daily use, and troubleshooting. Technical settings are documented in [the configuration reference](docs/CONFIGURATION.md), and verified results and remaining work are recorded in [the handoff](docs/HANDOFF.md).

## What needs to be running?

Three separate pieces must be available:

1. **Windows LM Studio server**, which accepts requests on port 1234.
2. **Qwen loaded into memory.** The default model name for this setup is `local-harness-qwen`. To use a different name, edit the `model` setting in `~/.config/local-llm-harness/config.json` in Ubuntu. The loader and application both use this setting. After changing it, unload the model under its old name, run the loader again, and restart the application. Use the new name in any commands that explicitly reference the model.
3. **The Ubuntu browser app**, which serves <http://127.0.0.1:8765> and runs Codex.

An open browser page does not prove the model is loaded. **Runtime ready means Codex started successfully**, not that LM Studio or Qwen is ready. Loading the model and starting the browser app are separate actions.

These commands target the existing laptop checkout at `/home/tkny/projects/local-llm-harness`. For a new installation, complete [one-time setup](#one-time-setup) first. Labels specify whether a command belongs in Windows PowerShell or Ubuntu.

## Start everything

### 1. Start the model service and load Qwen

Run this complete block in **Windows PowerShell**. If a command reports an error, resolve it before continuing.

```powershell
$repo = "\\wsl.localhost\Ubuntu\home\tkny\projects\local-llm-harness"
$config = "\\wsl.localhost\Ubuntu\home\tkny\.config\local-llm-harness\config.json"
$lms = "$env:USERPROFILE\.lmstudio\bin\lms.exe"
$modelPython = "$env:LOCALAPPDATA\local-llm-harness\model-loader\Scripts\python.exe"
$endpoint = [uri](Get-Content -LiteralPath $config -Raw | ConvertFrom-Json).endpoint

& $lms daemon up
& $lms server start --port $endpoint.Port --bind $endpoint.Host
& $modelPython "$repo\scripts\load_model.py" --config $config --model-key "harnessbench20261023/qwen38-27b-ud-q4-medium"
& $lms ps
```

The last command should show `local-harness-qwen`. The loader uses the saved app endpoint, model name, and context setting. Its tested laptop profile is Qwen3.8-27B Q4, 32,768 context, 0.22 GPU offload, q8 K/V cache, flash attention, batch 2048, and one prediction at a time. Do not substitute the Q8 model for this procedure.

Loading can take several minutes. Wait for `Loaded and verified` or `Reusing` before sending a prompt. Run one loader at a time; its discovery check cannot prevent a separate external program from loading another model concurrently.

The loader reuses a matching loaded instance. It stops with an explanation if settings conflict or another LLM is already loaded; it does not unload another model or add an extra copy. An existing server may report that it is already running. That does not prove it uses a newly changed address; see [connection problems](#the-model-service-cannot-be-reached).

### 2. Start the browser app

In **Ubuntu**:

```bash
cd /home/tkny/projects/local-llm-harness
./start-flight.sh
```

Keep this terminal open. It should print `Open http://127.0.0.1:8765 in your Windows browser.`

Alternatively, run `Start Local Harness.cmd` from the repository in Windows. Both launchers start the app only; neither starts LM Studio nor loads Qwen.

If the app is already running from this checkout, use that instance. A second launch cannot bind the same port. Check <http://127.0.0.1:8765/health>; its `checkout` should be `/home/tkny/projects/local-llm-harness`.

### 3. Open and test it

Open <http://127.0.0.1:8765> and send:

```text
Reply with exactly READY.
```

A reply verifies the full path from the browser through Codex to Qwen. Replies appear when finished, rather than one token at a time. Earlier short checks on this laptop took about 70 to 80 seconds; this is an observation, not a response-time guarantee.

## Qwen was unloaded. What do I run?

Run this in **Windows PowerShell**, even if the browser app is still open:

```powershell
$repo = "\\wsl.localhost\Ubuntu\home\tkny\projects\local-llm-harness"
$config = "\\wsl.localhost\Ubuntu\home\tkny\.config\local-llm-harness\config.json"
$modelPython = "$env:LOCALAPPDATA\local-llm-harness\model-loader\Scripts\python.exe"
& $modelPython "$repo\scripts\load_model.py" --config $config --model-key "harnessbench20261023/qwen38-27b-ud-q4-medium"
```

If the model service is also stopped, use the full [startup procedure](#start-everything) instead. Reloading the same model name at the same endpoint does not require restarting the app.

For a new load, the helper sets an idle timeout of **3,600 seconds, or one hour**. LM Studio can unload the model after that period without inference requests. The model remains downloaded on disk; reloading puts it back into memory. Leaving the browser open does not keep it loaded. Reusing an existing instance preserves its existing timeout. See [LM Studio's idle-timeout documentation](https://lmstudio.ai/docs/developer/core/ttl-and-auto-evict).

If Qwen is absent and LM Studio does not automatically load or accept that model name, the next prompt fails and the page shows `Turn did not finish` with the provider error. The app does not load a model or resend the prompt automatically. After reloading, send a new prompt yourself. A failed attempt may remain in the saved conversation, so do not assume it was erased.

## Everyday controls

- **Send:** submit text, or attach one image with a question. Ctrl+Enter also sends.
- **Attach an image:** use the file picker or paste an image into the prompt. Images are resized locally. The screenshot-list shortcut points to a fixed prototype folder; use the file picker if that folder is unavailable.
- **Instructions and context:** edit instructions for subsequent turns. This does not change the model's loaded context size.
- **Stop:** cancel the active app request, including startup/connectivity checks. It does not shut down LM Studio or unload Qwen.
- **New chat:** start another conversation. Existing saved conversations remain on disk.
- **Resume a conversation:** paste a saved conversation ID, click **Use conversation**, then send a prompt. The model receives prior context; older messages are not restored to the visible page.
- **Export:** download the visible messages as JSON. This does not include unseen messages from a resumed session. There is no export-import control yet.

Before refreshing or closing the page, export anything you need to see later and copy its conversation ID. Native conversations survive app restarts, but the page's visible transcript and current selection do not survive a refresh.

## Stop or restart

Press **Stop** in the page to cancel a reply. Press **Ctrl+C** in the app's Ubuntu terminal to stop the browser server. Closing only the browser tab leaves the server and model running.

After changing Python code or app configuration, stop the app with Ctrl+C, run `./start-flight.sh` again, and refresh the page. A browser refresh alone does not reload backend code or saved configuration. Export and copy the conversation ID first.

To release Qwen's memory after use, first finish or cancel the reply, then run this in **Windows PowerShell**:

```powershell
& "$env:USERPROFILE\.lmstudio\bin\lms.exe" unload local-harness-qwen
```

This targets only that loaded name. It does not delete model files or conversations. Use the reload command when you want to chat again.

## Network access and offline use

**Auto** is the default. It checks internet reachability and falls back to offline operation if the check fails. **Offline** skips that check. Apply changes under **Network access** while no request is active.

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

Check loaded models in **Windows PowerShell**:

```powershell
& "$env:USERPROFILE\.lmstudio\bin\lms.exe" server status
& "$env:USERPROFILE\.lmstudio\bin\lms.exe" ps
```

The expected loaded name is `local-harness-qwen`. An empty list means nothing is loaded. Downloaded models are not the same as loaded instances. Use the reload procedure above. If the loader reports a conflict, finish that instance's work and explicitly unload its name before loading the intended configuration.

### The model service cannot be reached

Start the Windows model server using the startup procedure. Confirm the saved `endpoint` in `~/.config/local-llm-harness/config.json` matches its address and port. The current WSL NAT setup reaches Windows through a host IP; WSL's `127.0.0.1` is not the configured Windows endpoint.

If the address changed after restarting WSL, inspect it in **Ubuntu**:

```bash
ip route show default
```

For this NAT setup, the address following `via` is the Windows-host address to check. Update the app's `endpoint` to `http://THAT_ADDRESS:1234/v1`, restart the app, and bind the Windows model server to that address. A running model server may need an explicit stop/start to change its bind address. Finish other work using it first. Do not substitute `0.0.0.0` or enable CORS as a connection workaround; this app connects from its backend.

### The page will not open, or the port is occupied

Read the Ubuntu terminal output. A bad configuration or unsupported Codex version prevents startup. If port 8765 is occupied, check `/health` before deciding whether the existing server is this checkout. Do not terminate an unidentified process just to free the port.

The adapter requires Codex CLI **0.163.0**. Updating the installed CLI can prevent startup until that version is restored or the integration is updated and verified.

### It seems slow or times out

The page displays an answer only after the turn finishes. Check its working status and use Stop if needed. The current laptop configuration has a 180-second turn deadline; the built-in default is 600 seconds. See `timeout_seconds` in the configuration reference.

Start with the tested 4-bit model and 32K context. Larger contexts or another quantization can change memory use and latency. Automatic expansion to 64K or 128K is not implemented. The app does not retry failed turns automatically.

### The model loader command cannot be found

Run the optional environment setup below. Use its Windows Python executable, not Ubuntu Python or an unrelated system Python. The maintained helper lives in this repository; startup no longer depends on a dated benchmark folder.

## One-time setup

The existing laptop already has Ubuntu WSL, Windows LM Studio, the Q4 model files/custom descriptor, Python, and Codex CLI 0.163.0. These commands assume those paths and names. This repository does not download weights or recreate the custom descriptor automatically. On another machine, install those prerequisites and use its actual model key, executable, endpoint, and checkout paths.

The browser app uses Python 3.10+ and its standard library. The separate loading helper uses the pinned LM Studio Python SDK. Install that optional environment once in **Windows PowerShell**:

```powershell
$repo = "\\wsl.localhost\Ubuntu\home\tkny\projects\local-llm-harness"
$modelEnv = "$env:LOCALAPPDATA\local-llm-harness\model-loader"
python -m venv $modelEnv
& "$modelEnv\Scripts\python.exe" -m pip install -r "$repo\requirements-model-loader.txt"
```

This installs packages into a dedicated environment. Installation needs internet access or a local package cache; normal loading uses downloaded model files. Do not recreate a working environment on every launch.

For a new app configuration, copy `config.example.json` to `~/.config/local-llm-harness/config.json` in Ubuntu and edit it. Do not overwrite existing settings. Set the actual Codex executable, local endpoint, and loaded model name. The example contains placeholders. See [configuration and data locations](docs/CONFIGURATION.md) for all fields and precedence.

## Automated tests and development

From **Ubuntu**:

```bash
cd /home/tkny/projects/local-llm-harness
python3 -m unittest discover -s tests -v
```

The default suite needs no internet, GPU, model server, or LM Studio SDK. Native Codex tests are skipped unless you provide the executable:

```bash
CODEX_NATIVE_TEST_EXECUTABLE=/home/tkny/.nvm/versions/node/v22.20.0/bin/codex \
  python3 -m unittest discover -s tests -v
```

Those additional tests use installed Codex with a fake local provider. They do not replace real-model checks. You can edit this same repository from Ubuntu Codex or Windows tools; the supported application runtime remains Ubuntu WSL with Windows LM Studio.

Read [CONFIGURATION.md](docs/CONFIGURATION.md) for architecture/settings, [HANDOFF.md](docs/HANDOFF.md) for verified results and remaining work, [AGENTS.md](AGENTS.md) for development instructions, [HARNESS_COMPARISON.md](docs/HARNESS_COMPARISON.md) for selection evidence, and [FILE_ACCESS_PLAN.md](docs/FILE_ACCESS_PLAN.md) for retained operation policy.

## Keeping this guide current

When a feature changes how a person starts, uses, stops, or recovers the app, update these instructions in the same change. Show commands that work from a fresh terminal, name the shell, state the expected result, and explain recovery. Label planned features and remove superseded commands.

Upstream references: [LM Studio server commands](https://lmstudio.ai/docs/cli/serve/server-start), [model loading](https://lmstudio.ai/docs/python/manage-models/loading), and [idle unloading](https://lmstudio.ai/docs/developer/core/ttl-and-auto-evict).
