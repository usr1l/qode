# Configuration and implementation reference

Start with the [user guide](../README.md) for startup, reloading, and troubleshooting. This reference describes configuration and internal boundaries. Dated observations belong in [HANDOFF.md](HANDOFF.md).

## Settings file and precedence

The app reads `~/.config/local-llm-harness/config.json` on Linux, including WSL2. Explicit `--config PATH` selects another file; otherwise `LOCAL_HARNESS_CONFIG` can select it. Environment settings override file values, which override built-in defaults. The loader does not save settings or read repository files to grant permissions.

Use [config.example.json](../config.example.json) as a starting point and replace the executable, endpoint, and model placeholders. Invalid/unknown fields cause an error. Personal settings stay outside Git. Qode has no total response deadline. Remove the obsolete `timeout_seconds` field from older files; `LOCAL_LLM_TIMEOUT` no longer controls the runtime. The prior 180-second laptop setting and 600-second built-in default have been removed.

Fields and environment overrides:

- `executable` / `CODEX_EXECUTABLE`: Codex CLI 0.163.0 executable; the default searches for `codex` on PATH.
- `endpoint` / `LOCAL_LLM_ENDPOINT`: local model endpoint, default `http://127.0.0.1:1234/v1`. Use the actual Windows-host endpoint under WSL NAT.
- `model` / `LOCAL_LLM_MODEL`: loaded name/alias, default `qwen`; the laptop uses `qode`.
- `state_dir` / `LOCAL_HARNESS_STATE_DIR`: private state, default `~/.local/state/local-llm-harness/runtime`.
- `context_tokens` / `LOCAL_LLM_CONTEXT_TOKENS`: 8,192 through 131,072; default 32,768. The separately loaded model must use the intended context too.
- `reasoning_effort` / `LOCAL_LLM_REASONING_EFFORT`: default `medium`; actual support depends on the provider/model. The app does not rewrite its template.
- `model_aliases`: user-configured object mapping descriptor keys to verified base model keys, default `{}`. Each descriptor maps directly to a base, without chains or cycles. This merges equivalent weights in the model picker while retaining descriptor-specific reasoning controls. For example, `{"local-publisher/model-preset": "downloaded-base-key"}`. Both identifiers must come from the configured server and refer to the same weights; Qode does not discover or infer this equivalence. No environment override is provided.
- `network_mode` / `LOCAL_HARNESS_NETWORK_MODE`: `auto` or `offline`, default `auto`.
- `instruction_policy` / `LOCAL_LLM_INSTRUCTION_POLICY`: `leading` or `preserve`, default `leading`.
- `max_output_tokens` / `LOCAL_LLM_MAX_OUTPUT_TOKENS`: 1 through 16,384, default 16,384. The effective context (95% of the configured window in the pinned runtime) must leave at least 4,096 tokens for history after reserving this output allowance and 2,048 tokens of extra headroom. A smaller context may therefore require a smaller output setting.
- `temperature` / `LOCAL_LLM_TEMPERATURE`: 0 through 2, default 0.1.
- `permission_mode` / `LOCAL_HARNESS_PERMISSION_MODE`: `full-access`, `default`, or `read-only`; default `full-access`. The composer and Settings change this value for the current application session only. Saved user configuration sets the startup default; environment overrides still take precedence. Permission fields in prompts or `/chat` requests cannot change the mode.

Restart the app after editing saved settings. In-page network changes remain temporary. Changing context does not reload the model or implement automatic context expansion.

The model picker changes the application-session model identifier after a verified load or verified reuse. It preserves native conversation IDs and does not save model/effort selections. The backend remains quantization-independent; Q4 filtering belongs only to the browser. `/status` distinguishes native Codex readiness from the configured identifier, loaded instance, verified context/profile, connection state, and current model operation. A known-unavailable or incompatible model cannot receive a chat submission.

Mapped descriptors and base files share one visible row. `model_load_presets` maps the canonical base key to an explicitly preferred member of that alias group; other models retain capability-based selection. The active instance's capabilities determine effort choices. The private laptop configuration prefers native LM Studio descriptors for the two Q4 models, with existing reasoning fields preserved.

POST `/effort` accepts only `{"effort": "VALUE"}` and checks the selected model's live reasoning capabilities before changing `Runtime.config.reasoning_effort`. It performs no model load/unload. LM Studio `off` maps to Responses `none`; binary `on` maps to `medium`. Graded choices retain their advertised values; the redundant `on` choice is omitted when graded options exist. The relay explicitly writes this configured effort into outbound `reasoning.effort`, preserving other reasoning fields even if native Codex omitted effort. Changing models retains a supported choice or uses the advertised default. Selection, effort, and native turns share the busy reservation; invalid/unavailable/unsupported requests preserve the previous setting. These session changes do not save user defaults. Capability and transport integration follow [LM Studio's model inventory](https://lmstudio.ai/docs/developer/rest/list) and [Responses API](https://lmstudio.ai/docs/developer/openai-compat/responses).

## Model lifecycle and native presets

The picker uses the optional Node adapter in `scripts/model_service`, pinned to official `@lmstudio/sdk@2.0.0` by its lockfile. It never invokes `scripts/load_model.py`. The adapter connects to the explicit configured endpoint using WebSockets and `deviceIdentifier: null`, without discovery, preferred-device fallback, or daemon startup. It sends no per-load profile or TTL overrides. Install only this project dependency with Linux Node 22 or newer:

```bash
cd scripts/model_service
npm ci --ignore-scripts --no-audit --no-fund
```

`model_service_node` selects the Linux Node executable (default `node`). `model_load_presets` is a user-config object mapping base keys to preferred native descriptor keys; a descriptor must belong to the corresponding `model_aliases` group. No fields authorize model-driven configuration changes.

The native descriptors contain the full agreed load defaults: 32K context, GPU ratio 0.22, Flash Attention, batch 2048, GPU KV offload, Q8 K/V, one parallel prediction, and MTP/simple drafting off. Auto-fit and the newer sidecar drafting switches are disabled to prevent inheritance from changing those explicit settings. `local_harness/model_profile.py` owns the expected native field values and post-load verification. `configure_presets.mjs` is an explicit, non-inference setup command: it reads trusted setup JSON on stdin, backs up existing descriptors outside the models directory, preserves unrelated YAML fields, and writes native LM Studio configuration. It is never called automatically at application startup. It also supplies `metadataOverrides: {}` when absent, which was needed for the new local descriptor to appear in the installed catalog. Base weights are never copied or changed by this setup.

Preflight estimates and loads use the exact same preferred descriptor key and empty API override layers. Estimates are advisory; they do not freeze server defaults or establish peak RAM fit. Actual SDK load settings are verified before adoption. A mismatch remains loaded but unavailable for chatting, with explicit recovery choices. The optional old Python operator helper remains a separate legacy command with its own SDK pin.

POST `/model/preflight` accepts `{"key":"MODEL"}` and returns an assessment ID, exact target, estimate, host observations, warnings, and previous-model key. POST `/model` accepts the key, optional `assessment_id`, and boolean `accept_warnings`; it reserves an operation and returns HTTP 202 without waiting for provider inventory or load checks. Malformed arguments are rejected immediately; missing models and other provider-validation failures appear in the operation status. Status and scoped cancellation remain available while those checks run. A warning override requires a reviewed assessment for the current selection, at most 120 seconds old. The worker rechecks before unloading and after unloading; new warning categories require renewed confirmation. It never counts model file size as already reclaimed memory.

POST `/model/cancel` accepts the current operation `id`. SDK AbortSignal cancels only that load channel; a rejected promise or socket close does not prove server cancellation. The adapter waits for channel cleanup, then Qode reconciles its owned instance. Cancellation remains effective during final settings verification until the verified selection is committed; cancelling reuse preserves the pre-existing instance. The configured load deadline defaults to 180 seconds (`model_load_timeout`); cancellation/reconciliation grace defaults to 30 seconds (`model_cancel_grace`). Both are 1 through 3600 seconds and apply only to loading, not generation. An unverified result stays `unknown` and blocks duplicate loads and competing mutations. POST `/model/reconcile` accepts the current `id` and optional boolean `confirm_stopped`. It adopts a late verified completion or cleans up an instance whose cancellation was requested. With no visible instance, an unknown outcome remains unresolved until the user stops the load in LM Studio and explicitly confirms it. Neither timeout nor adapter termination claims that the inference service freed memory.

The current operation's identity, previous selection, stage, and owned instance ID are saved atomically as `model-operation.json` under `state_dir`, with mode 0600. A new operation must save its initial record before any model mutation. Later state-write failures cannot prevent cancellation or release an unresolved load reservation. Restarting during an active operation restores an unknown outcome for reconciliation, without starting another load. Reconciliation reserves its original operation until provider checks, cleanup and final state updates finish; overlapping reconciliation and new loads are rejected while status and cancellation remain responsive. Failed checks preserve the unresolved outcome. Retry and Restore previous are explicit user actions that repeat normal preflight. No automatic restoration, fallback, or inference-service termination occurs. Other loaded instances are preserved; users must resolve unrelated-instance conflicts in LM Studio. Model operations reserve the same busy boundary as chat/configuration changes and defer development reload. History display remains read-only.

The composer shows stages, progress when supplied by the SDK, elapsed time, a separate load Cancel button, memory details, and explicit recovery actions. Polling or refreshing never starts a load. Results from cancelled preflights cannot replace a newer operation or clear its controls. Drafts, images, instructions, and native thread IDs remain intact; text drafts and selected conversations can be restored during a model operation. Main Stop still controls chat generation.

### Inference-host memory

`model_host_probe` is an explicit user configuration object containing `endpoint`, `node`, and optional `nvidia_smi`. Bind it to the exact model endpoint; use a Windows Node executable accessible from WSL and a Windows GPU executable path. The probe runs fixed source/arguments without a shell. It requires `process.platform == "win32"`; WSL free memory is never reported as Windows-host availability. An absent, mismatched, or failing probe becomes unknown telemetry rather than a fabricated fit result.

The interface displays SDK estimated total memory and VRAM separately from measured Windows available RAM/GPU memory. It does not derive RAM demand by subtracting VRAM. The advisory conservative RAM comparison uses the published total estimate against free RAM minus `model_ram_reserve_mb` (default 2048); it is labelled a risk heuristic. VRAM reserve is `model_vram_reserve_mb` (default 512). Low confidence, unknown telemetry, and failed LM Studio guardrails also require explicit review. These reserves are application policy, not measured hardware requirements. LM Studio can still refuse a load under its own rules.

Host RAM is checked before allocation and at one-second sampling intervals during loading. Below `model_critical_ram_mb` (default 1024), Qode requests cancellation of its load. Detection and engine cleanup are not instantaneous guarantees. The monitor cannot operate without host telemetry; accepting that warning acknowledges the limitation. Memory fields allow integer MiB values from 0 through 65536; zero disables the corresponding reserve/critical floor. No model quantization is prohibited by this policy.

The compaction threshold is `floor(context_tokens * 0.95) - max_output_tokens - 2048`. Defaults give 12,697 tokens within Codex's 31,129-token effective window. This 95% adjustment was verified against pinned Codex usage reporting and must be rechecked on upgrades. It configures native Codex history compaction; it is not a separate context manager or a guarantee that arbitrary new input fits. The provider receives the configured output ceiling (or a smaller explicit native request cap). A short reply can finish well below it, and model/provider reasoning may share the allowance. Raising this setting does not enlarge the model's loaded context.

Qode is the display/instruction name and `qode` is the launcher. `model` selects the loaded backend alias. Neither naming change moves existing state or changes conversation IDs.

## Waiting and interruption

There is no elapsed-time limit on a model turn or an upstream generation read, including waiting for response headers. Initial provider connection establishment remains bounded to 10 seconds. Codex initialization and thread setup use 15-second waits; local request uploads and blocked client writes use 30-second socket waits. These are connection/setup safeguards, not response deadlines.

Codex 0.163.0 treats `stream_idle_timeout_ms = 0` as an immediate timeout. The local relay therefore sends SSE `ping` events every 10 seconds during silent response streaming. Native Codex ignores them as model content and resets its 60-second transport idle guard. Keepalives occur only between complete events, including when the provider splits an event across writes. A dead relay can still fail; a connected but stalled provider waits until Stop or a transport error. No retry is submitted automatically.

Stop signals the turn reader, which sends native `turn/interrupt` with the active thread and turn IDs and waits for `turn/completed` with status `interrupted`. It allows five seconds for confirmation before terminating the owned process group. Native-confirmed interruption closes the app-server gracefully to flush session state. The interrupted response includes received partial text and the conversation ID. If the turn finishes before interruption takes effect, its completed answer is returned normally.

Send another message with the same ID to continue through native `thread/resume`. The browser retains the ID after Stop and labels partial text as interrupted. In the pinned-native test, Codex retained the submitted user message and an interruption marker but omitted the unfinished assistant text from the next provider request. The visible partial reply is therefore not a promise of exact continuation. See the [official app-server protocol](https://learn.chatgpt.com/docs/app-server).

Endpoints accept localhost, loopback, or private IP addresses and reject public endpoints, credentials, and query strings. A private address can point to another machine; validation does not prove same-machine inference. Configure the intended service explicitly.

## Optional model loader

`scripts/load_model.py` is an operator command separate from app startup. It reads the same `RuntimeConfig` using `--config` and requires `--model-key` for the downloaded model/descriptor. The configuration supplies the endpoint, loaded alias, and context. Run `--help` for arguments, including `--gpu-ratio` and `--ttl`.

Its optional SDK dependency is pinned in `requirements-model-loader.txt`. Use a Linux virtual environment for native Linux inference, or a separate Windows environment for Windows-hosted LM Studio. Do not share a virtual environment across operating systems. The helper replaces the dated test-folder script. It never starts a server, downloads weights, sends inference prompts, or unloads another instance. It currently supports local HTTP endpoints ending in `/v1`; HTTPS and alternate paths are rejected.

The laptop profile uses 0.22 GPU offload, q8 K/V cache, flash attention, GPU KV offload, batch 2048, one parallel prediction, and disabled speculative decoding. A new load disables idle unloading by default (`--ttl 0`). The helper explicitly passes `ttl=None` to SDK 1.5.0, overriding its one-hour default and omitting the expiry field on the load request. A positive `--ttl` opts into an idle timer. A compatible loaded instance is reused with its existing TTL unchanged; changing a live instance's policy requires explicit unload/reload. Conflicts or other loaded LLMs require explicit operator action.

SDK 1.5.0 does not expose three required fields in its public typed configuration. The helper contains a version-checked compatibility override for parallel sessions and both speculative-decoding switches, restores that override afterward, and verifies actual load settings. Verify this private API boundary before upgrading the SDK. The installed CLI and documented REST load endpoint do not expose all settings needed for this profile.

## Runtime boundaries

`cli.py` defines the `qode` options, loads the selected configuration in the supervised worker, and dispatches startup. `server.py` serves the loopback browser interface and validates input through `HarnessServer`; `run_server()` owns server startup and cleanup. `flight_chat.py` is a compatibility wrapper forwarding older invocations to `cli.main()`. `local_harness/config.py` owns settings, `runtime.py` speaks to pinned Codex over stdio app-server, `relay.py` adapts local Responses requests, and `network.py` manages availability policy. Codex owns saved history and the turn lifecycle. This repository has no parallel agent loop or transcript database.

The runtime accepts text, supplied images, owned read-only workspace tools and native text/code patches. Model commands, arbitrary MCP servers, browser automation, subagent delegation, and web tools remain disabled. `local_harness/permissions.py` maps Full access to `danger-full-access` plus `never`, Default permissions to `workspace-write` plus `on-request`, and Read-only to `read-only` plus `on-request`. The mapping reaches both thread creation/resume and each turn. Default write roots use the selected task folder with implicit temporary-directory exceptions disabled. Codex keeps the application's private runtime cwd and saved thread ownership; an explicit local environment supplies task workspace roots. Task-folder bindings remain separate persistent metadata; see [WORKSPACE_FILES.md](WORKSPACE_FILES.md).

Permission selection does not register command execution tools. The adapter disables shell and extension features, rejects command/action events and command approval requests, and denies unknown callbacks. Native file approval callbacks require matching thread, turn and file-change identities with complete bounded diffs. Restricted modes wait for explicit decisions through the origin-protected `/approval` endpoint; Full access answers supported file requests directly. Decision IDs are opaque, single-use, invalidated at turn completion/cancellation, and never confer persistent command rules. Native network-only approval requests and permission-grant requests remain unsupported. The runtime protocol reader owns all replies so Stop can interrupt a pending approval. Upgrade checks must exercise the actual pinned binary.

`state_dir/native-model.json` is an application-owned, mode-0600 capability catalog for the selected local alias. It enables the pinned native freeform patch tool without changing the provider, actual model identifier or loaded instance. It is rewritten from validated runtime settings at startup and each turn. Unbound conversations retain empty environments and cannot patch files. The relay maps only native apply_patch to a JSON function for the local provider and restores native call/history representations. Complete patch inputs pass the text/path/bounds policy before reaching Codex. Folder selection and all mutation permissions remain explicit application controls.

The native Full access sandbox has no separate network restriction. Auto/Offline continues to govern application availability and probing; it cannot constrain a future unrestricted shell by itself. Command execution remains disabled. Network enforcement must be resolved before adding shell tools under Offline mode; do not describe the current toggle as a process firewall.

The `leading` instruction policy moves system/developer messages into leading outbound instructions because the tested Qwen template rejects those roles later in a conversation. It preserves native saved history, images, and other request items. Choose `preserve` only after verifying a compatible provider. The loopback relay forwards to the configured endpoint, rejects redirects and browser cross-origin requests, and enforces the output cap and temperature.

## Network and retained data

Auto uses a short TCP check to `1.1.1.1:443`, cached for 30 seconds when needed, without prompts or application data. Failure can be a conservative false-offline result; it does not prove every destination is unavailable. Offline skips probing. Both retain local inference and neither enables hosted-model fallback.

Telemetry, analytics, feedback export, remote plugins, and web search are disabled independently. The app mode is not a host firewall or a complete audit of LM Studio traffic.

Native state defaults to `~/.local/state/local-llm-harness/runtime`, separate from the user's normal Codex profile. It can contain prompts, answers, images and file-change diffs. The conversation sidebar uses native `thread/list` and `thread/read`, filtered to the private workspace and local provider. It loads 40 conversations per page and bounds a native history response to 12 MiB; exceeding the display bound reports an error without truncating or changing native history. Text, embedded PNG/JPEG/WebP images, owned file-tool activity and native edit diffs are rendered. History viewing never opens local file paths or retrieves remote image URLs. Reads do not start model turns. Model patches cannot modify application-owned runtime state or the serving application directory; the latter exclusion prevents automatic reload from executing model-written application code.

The browser stores selection, unsent text drafts, and per-chat instructions in local storage under `qode.workspace.v1`, scoped to the browser profile and origin. It does not duplicate native conversation history there. Image drafts are kept only in page memory. Exported chats may contain private content; keep them outside Git. Clear site data to remove browser drafts; that does not remove native conversations.

`./qode` forwards to `cli.py`, which validates arguments and supervises the Python server through `scripts/dev_server.py`. The supervisor starts `cli.py` in worker mode, where it calls `server.run_server()`. Development reload watches `server.py`, `cli.py`, `local_harness/*.py`, the model service/probe scripts, and `ui/` HTML/CSS/JS. `/version` combines the loaded backend revision and current asset contents. The page polls every 1.5 seconds and reloads after an active request settles, preserving text drafts and selection. Unsent images or unavailable browser draft storage pause page reload. Backend changes reserve an idle server, close its owned runtime cleanly, and return exit code 75 so the supervisor restarts it; startup errors wait for another Python edit before retrying. The read-only history timeout is separate from unlimited model generation. `--no-reload` disables watching and automatic page refresh. Configuration, launch scripts, and supervisor edits require manual restart.

To remove all app conversations, first export anything needed, stop the app, confirm the configured `state_dir`, and remove only that application-owned directory. Its saved IDs will become unusable. Do not delete `~/.codex` or model weights as part of this cleanup. Clearing the browser view or unloading Qwen does not delete saved conversations.

## Maintainer checks

Run the default suite in Ubuntu and enable native tests when runtime integration changes. Both commands are in the user guide. Additional checks:

```bash
python3 -m py_compile cli.py server.py flight_chat.py local_harness/config.py local_harness/runtime.py local_harness/network.py local_harness/relay.py scripts/load_model.py scripts/dev_server.py
node tests/test_browser_ui.js
node tests/test_model_service.js
bash -n start-flight.sh qode
git diff --check
```

Keep model loading/live GPU checks separate from default tests. Use temporary fixtures for denied operations, cancellation, provider failures, and configuration validation. Verify the serving checkout before browser testing and preserve messages before refreshing or replacing the helper. Keep the repository local until remote setup or pushing is authorized.


## Workspace dependencies and private state

Install file-parser dependencies into the Linux Python environment that starts
Qode. Workers use that same interpreter. For a checkout-local environment in
Ubuntu/WSL, run:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-files.txt
source .venv/bin/activate
./qode
```

Keep the existing pinned Linux Node SDK installation in scripts/model_service.
No dependency install loads a model or changes saved model settings. Missing
parser dependencies produce file-operation failures rather than a fallback
model or external conversion service.

Task folders live in state_dir/task-workspaces.json; OCR text lives in
state_dir/ocr-cache. These are separate from native Codex history and the
private runtime cwd. The workspace picker saves validated bindings immediately;
failed writes preserve the previous value. New chats inherit the last selected
folder. Existing unbound chats require a selection or absolute file paths.

Read/search/OCR limits are fixed application policy for this initial slice;
they introduce no new RuntimeConfig fields. The cache expires after 30 days
and caps retained data at 128 MiB. See [WORKSPACE_FILES.md](WORKSPACE_FILES.md)
for source locators, parser/OCR budgets, continuation semantics, API schemas,
inference ownership and remaining live verification.
