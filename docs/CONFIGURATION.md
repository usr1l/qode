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

The composer model picker changes `Runtime.config.model` for subsequent turns in this application session, without writing the saved configuration or replacing conversation IDs. The backend lists downloaded language models using LM Studio `GET /api/v1/models`; the browser currently displays only Q4 variants. The selection endpoint accepts other downloaded language-model quantizations too. POST `/model` accepts only a `key` from that server inventory and applies normal same-origin validation. The model endpoint and context window remain those in validated startup settings.

Mapped descriptors and their base share one inventory row named after the base model. Selection prefers the mapped member exposing the most reasoning options. Loaded/selected state includes every member of the group, and replacement can unload members of the chosen group. The active member's actual advertised capabilities determine the separate effort menu; selecting the grouped entry may replace a base instance with its descriptor to expose graded effort. No model files or LM Studio descriptors are rewritten.

POST `/effort` accepts only `{"effort": "VALUE"}` and checks the selected model's live reasoning capabilities before changing `Runtime.config.reasoning_effort`. It performs no model load/unload. LM Studio `off` maps to Responses `none`; binary `on` maps to `medium`. Graded choices retain their advertised values; the redundant `on` choice is omitted when graded options exist. The relay explicitly writes this configured effort into outbound `reasoning.effort`, preserving other reasoning fields even if native Codex omitted effort. Changing models retains a supported choice or uses the advertised default. Selection, effort, and native turns share the busy reservation; invalid/unavailable/unsupported requests preserve the previous setting. These session changes do not save user defaults. Capability and transport integration follow [LM Studio's model inventory](https://lmstudio.ai/docs/developer/rest/list) and [Responses API](https://lmstudio.ai/docs/developer/openai-compat/responses).

A switch reuses a suitable loaded instance or explicitly unloads the selected/target instances and calls `POST /api/v1/models/load`. Qode requests the configured context, Flash Attention, and GPU KV offload, then checks the actual loaded inventory before updating selection. Other load settings remain owned by LM Studio. This native REST path does not require the optional Python SDK and does not reproduce the operator helper's exact GPU/cache/parallelism profile. A model whose supported window is too small is rejected before unloading anything. An unrelated loaded language model blocks a new load. A failed or timed-out load does not change the selected identifier or automatically retry; the old instance may already be unloaded. Another load remains blocked until the original target can be verified or the operator resolves the failure and restarts Qode. Chat, permission/network changes, and development reload wait for the load operation. Stop does not cancel LM Studio loading.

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

The runtime accepts text and supplied images. Model commands, file mutation, browser automation, subagent delegation, and web tools remain disabled. `local_harness/permissions.py` maps Full access to `danger-full-access` plus `never`, Default permissions to `workspace-write` plus `on-request`, and Read-only to `read-only` plus `on-request`. The mapping reaches both thread creation/resume and each turn. The current workspace is the application's private runtime workspace, displayed in Settings; choosing a task workspace belongs to the shell integration step.

Permission selection does not register execution tools. The adapter still removes action tools through feature flags and experimental empty environments, rejects action events, and denies unknown callbacks. Supported native command/file approval callbacks are scoped to the current thread and turn. Restricted modes wait for explicit decisions through the origin-protected `/approval` endpoint; Full access answers supported requests directly. Decision IDs are opaque, single-use, invalidated at turn completion/cancellation, and never confer persistent command rules. Native network-only approval requests and permission-grant requests remain unsupported. The runtime protocol reader owns all replies so Stop can interrupt a pending approval. Upgrade checks must exercise the actual pinned binary.

The native Full access sandbox has no separate network restriction. Auto/Offline continues to govern application availability and probing; it cannot constrain a future unrestricted shell by itself. Action tools remain disabled in this step. Network enforcement must be resolved before adding shell tools under Offline mode; do not describe the current toggle as a process firewall.

The `leading` instruction policy moves system/developer messages into leading outbound instructions because the tested Qwen template rejects those roles later in a conversation. It preserves native saved history, images, and other request items. Choose `preserve` only after verifying a compatible provider. The loopback relay forwards to the configured endpoint, rejects redirects and browser cross-origin requests, and enforces the output cap and temperature.

## Network and retained data

Auto uses a short TCP check to `1.1.1.1:443`, cached for 30 seconds when needed, without prompts or application data. Failure can be a conservative false-offline result; it does not prove every destination is unavailable. Offline skips probing. Both retain local inference and neither enables hosted-model fallback.

Telemetry, analytics, feedback export, remote plugins, and web search are disabled independently. The app mode is not a host firewall or a complete audit of LM Studio traffic.

Native state defaults to `~/.local/state/local-llm-harness/runtime`, separate from the user's normal Codex profile. It can contain prompts, answers, and images. The conversation sidebar uses native `thread/list` and `thread/read`, filtered to the private workspace and local provider. It loads 40 conversations per page and bounds a native history response to 12 MiB; exceeding the display bound reports an error without truncating or changing native history. Only text and embedded PNG/JPEG/WebP images are rendered. History viewing never opens local file paths or retrieves remote image URLs. Reads do not start model turns.

The browser stores selection, unsent text drafts, and per-chat instructions in local storage under `qode.workspace.v1`, scoped to the browser profile and origin. It does not duplicate native conversation history there. Image drafts are kept only in page memory. Exported chats may contain private content; keep them outside Git. Clear site data to remove browser drafts; that does not remove native conversations.

`./qode` forwards to `cli.py`, which validates arguments and supervises the Python server through `scripts/dev_server.py`. The supervisor starts `cli.py` in worker mode, where it calls `server.run_server()`. Development reload watches `server.py`, `cli.py`, `local_harness/*.py`, and `ui/` HTML/CSS/JS. `/version` combines the loaded backend revision and current asset contents. The page polls every 1.5 seconds and reloads after an active request settles, preserving text drafts and selection. Unsent images or unavailable browser draft storage pause page reload. Backend changes reserve an idle server, close its owned runtime cleanly, and return exit code 75 so the supervisor restarts it; startup errors wait for another Python edit before retrying. The read-only history timeout is separate from unlimited model generation. `--no-reload` disables watching and automatic page refresh. Configuration, launch scripts, and supervisor edits require manual restart.

To remove all app conversations, first export anything needed, stop the app, confirm the configured `state_dir`, and remove only that application-owned directory. Its saved IDs will become unusable. Do not delete `~/.codex` or model weights as part of this cleanup. Clearing the browser view or unloading Qwen does not delete saved conversations.

## Maintainer checks

Run the default suite in Ubuntu and enable native tests when runtime integration changes. Both commands are in the user guide. Additional checks:

```bash
python3 -m py_compile cli.py server.py flight_chat.py local_harness/config.py local_harness/runtime.py local_harness/network.py local_harness/relay.py scripts/load_model.py scripts/dev_server.py
node tests/test_browser_ui.js
bash -n start-flight.sh qode
git diff --check
```

Keep model loading/live GPU checks separate from default tests. Use temporary fixtures for denied operations, cancellation, provider failures, and configuration validation. Verify the serving checkout before browser testing and preserve messages before refreshing or replacing the helper. Keep the repository local until remote setup or pushing is authorized.
