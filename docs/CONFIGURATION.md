# Configuration

Settings remain in `~/.config/local-llm-harness/config.json`. `--config PATH`
overrides `LOCAL_HARNESS_CONFIG`. Session environment settings override saved
values, which override defaults. Setup edits saved values without persisting
session overrides. Settings saves are atomic with a private backup of original
bytes. Invalid, duplicate-key, oversized, symlink, and unknown-field files fail
without modification.

See [the defaults audit](DEFAULTS_AUDIT.md) for fresh defaults versus observed
machine settings, LM Studio's inherited four slots, native DeepSeek defaults,
terminal/web differences and the original compaction-headroom mismatch. The current
conversation policy sizes headroom to each effective chat budget.

Schema 3 migrates schema 1/2 in memory. The old executable is retained in
`legacy_codex_executable`; the active executable and harness become DeepSeek.
Reading does not save a migration. `qode setup` or `qode harness configure` saves
it with a backup. Old `harnesses` profiles remain inert compatibility data.

## Active settings

- `endpoint` / `LOCAL_LLM_ENDPOINT`: localhost/private IP HTTP(S) URL, default
  `http://127.0.0.1:1234/v1`. No credentials, query, or automatic redirect.
- `executable` / `DSH_EXECUTABLE`: installed dsh launcher. Discovery prefers the
  private `~/.local/share/qode/deepseek/node_modules/.bin/dsh`, then PATH.
  Qode's private runtime carries the tested timeout patches.
- `deployment`: `linux` or `wsl-windows`; `lms_executable` names that host's CLI.
- `lms_server_bind`: optional explicit interface IP; otherwise use endpoint IP.
- `default_model_key`: downloaded model selected by bare `qode load`.
- `model` / `LOCAL_LLM_MODEL`: cached startup identifier. Actual inference uses
  the sole loaded language-model instance shared by all local conversations.
- `context_tokens` / `LOCAL_LLM_CONTEXT_TOKENS`: default 32768; 1024 through 262144.
- `max_output_tokens` / `LOCAL_LLM_MAX_OUTPUT_TOKENS`: default 4096; 1 through 16384,
  strictly less than context. This initializes new conversations.
- `temperature` / `LOCAL_LLM_TEMPERATURE`: default 0.1; 0 through 2.
- `model_load_options`: global SDK load options such as GPU ratio, slot count,
  and cache format. Default empty; used as fallback for per-model profiles.
  Context is separate.
- `model_profiles`: default empty. Maps canonical downloaded model keys to saved
  `context_tokens`, `max_output_tokens`, `temperature` and `model_load_options`.
  Partial profiles inherit missing fields from global settings.
- `model_aliases`, `model_load_presets`: optional machine-specific alias groups
  and native LM Studio presets, retained unchanged.
- `model_service_node`: Linux Node executable. `model_host_probe`: optional
  endpoint-bound host Node/nvidia-smi paths for memory measurement.
- `model_load_timeout`: 180 seconds; `model_cancel_grace`: 30 seconds. These
  govern model loading/cleanup, not text generation.
- RAM/VRAM reserves: `model_ram_reserve_mb` 2048, `model_vram_reserve_mb` 512,
  `model_critical_ram_mb` 1024. Estimates are conservative checks, not reservations.
- `state_dir` / `LOCAL_HARNESS_STATE_DIR`: default
  `~/.local/state/local-llm-harness/runtime`.

- `web_port` / `LOCAL_HARNESS_WEB_PORT`: automatic browser port, default 8765,
  integer 1 through 65535. `qode web --port` overrides it for a new server. An
  already-running managed server is reused unless an explicit port conflicts.

The legacy top-level `reasoning_effort`, `instruction_policy`, `permission_mode`,
and `network_mode` remain readable for migration. Reasoning for Qode's local model
comes from the chat or model profile. DeepSeek owns its native permissions and
instruction policy. `CODEX_EXECUTABLE` no longer selects a Qode runtime.

## Conversation settings

Terminal `/settings` and the web composer **Chat settings** edit only the selected
conversation's context, output, temperature, reasoning, tool loading and task tools. New chats
snapshot model defaults. Saved conversation settings survive resume, model switches
and subsequent edits to model defaults. Explicit environment overrides apply during
execution without replacing the saved choices. Changing a setting applies on the
next turn; an active turn retains its snapshot.

Terminal `/effort` opens the same reasoning selector. An omitted or `auto`
`reasoning_effort` uses the model default. LM Studio advertises binary On/Off or
graded options for the loaded descriptor. An explicit choice that the model no
longer supports stays saved until you select Model default or another available
choice. Qode blocks that turn before sending an incompatible request.

`reasoning_budget_tokens` is optional and applies with **On** or **Medium** on a
loaded Qwen GGUF runtime that exposes the budget capability. It caps reasoning
within each native agent request. Set it below the total output limit and allow space
for the visible answer and tool calls. Clear the budget to let the model decide
when to finish thinking. Save either preference in Local model defaults to seed
new chats.

Native auxiliary requests, including compaction summaries, use their own normal
provider settings. A chat set to Off or a thinking budget does not set summary
reasoning. Actual summary payloads and reported usage establish its tested mode.

`LOCAL_LLM_REASONING_EFFORT` can override a chat's effort for the lifetime of
the client process. It accepts `auto`, a supported mode or level, or the legacy
`none` alias for Off. An override outside On or Medium bypasses a saved cap.
Existing native chats without a Qode settings file keep model-default reasoning.

`tool_loading` is an optional chat preference: `lazy` (On demand, the implicit
default) or `eager` (All tools). Reading an older record without this field does
not rewrite it. Both editors offer the same choices. The lazy catalog is active
for local headless tasks and Standard web agents. Other presets, PTC transports
and subagents retain native full catalogs. An existing custom `load_tools` or `search_tools` tool
also retains the full catalog rather than being shadowed by Qode.

`tool_catalog` is an optional per-chat preference: `general` or `coding`.
**Task tools: Coding** includes file editing, search, commands and job controls
from the first on-demand request. **General** keeps the smaller initial catalog
and already includes text web research. General is represented by an absent
field; explicitly saving General removes the optional key. Reading an older
record does not rewrite it. Both editors expose this choice. It applies to local
headless tasks and Standard web agents with on-demand loading; eager loading and
other modes retain their native catalogs. Switching back to General preserves
previously discovered groups and native conversation history. Selecting a catalog
does not load a model or grant permission.

General on-demand chats start with `read`, `skill`, `web_search`, `web_fetch`, `search_tools`
and `load_tools`, plus any unknown custom tools. Coding and job controls form one
bundle so shell users retain job cleanup capabilities. Planning, local image
reading, structured questions, file presentation, browsing, goals, delegation and
scheduling are separate bundles, offered only where their tools are registered.
Native image attachments remain handled by the native interface.

`search_tools` accepts a task description or exact tool name (1-256 characters).
It performs bounded local keyword matching and activates up to two matching
bundles in one call. An unmatched query loads nothing. `load_tools` remains an
explicit group selector. Neither executes the selected tools or grants permission.
Groups and matching tool instructions appear in the next request, persist in
native plugin records independently for each chat, and survive resume/compaction.
Unknown custom tools stay visible. Schema filtering runs before native header
logging and context measurement; the relay remains a transparent fixed-upstream
transport. Already loaded groups remain selected when returning from eager mode.
Existing conversations are not reset to the smaller starting catalog.

Private `state_dir/thread-settings/<native-session-id>.json` files hold only these
preferences and a revision, never messages or a second history store. Atomic saves
reject stale edits. Native DeepSeek remains the owner of conversation history.
Missing records initialize once. Native forks receive new settings defaults; these
sidecars do not automatically inherit a parent chat's preferences.

The effective context is the smaller of the saved preference and the actual loaded
capacity. Output must fit below that effective context. The native token meter
estimates the assembled input, including instructions and tools. Qode uses native
compaction to summarize eligible older history and rebuild the request, with bounded
rebuilds and per-chat headroom. The newest oversized message fails visibly when it
cannot fit. This is a heuristic budget, not an exact tokenizer or memory guarantee.
Physical allocation, GPU offload, cache format and prediction slots remain shared.
Saving a smaller chat budget does not shrink allocated KV memory.

## Editable model defaults

Terminal `/model-settings` edits the current model. Native web **Settings > Local model
defaults** edits any cataloged model. Both save into this same configuration file;
native DeepSeek's separate Models/provider editor does not own these Qode settings.
The editors offer context, output, temperature, GPU ratio, prediction slots, batch
sizes, context checkpoints, unified cache, flash attention, GPU KV offload and K/V
cache precision. Changes require **Save**; cancelling preserves previous values.
They do not change the saved default model or another model's profile.

Precedence is explicit session environment settings, then the selected model's
saved profile, then saved globals, then built-in defaults. Load option objects merge
one level deep, including GPU fields. Quantization variants have separate canonical
keys; configured native aliases share their canonical model's profile. Unknown
models inherit globals. Fresh installations have no machine-specific profiles.
Recommended starting values are never reapplied over saved user edits.

For example, this optional profile would override only the listed settings:

```json
{
  "model_profiles": {
    "example-model@q6_k": {
      "context_tokens": 131072,
      "max_output_tokens": 2048,
      "temperature": 0.1,
      "model_load_options": {"gpu": {"ratio": 0.08}, "maxParallelPredictions": 8}
    }
  }
}
```

This is a format example, not a portable memory-fit recommendation. Setup reruns
use the selected profile's saved context/output and update only that profile;
unprofiled models retain the global setup behavior. Editors always read saved
values rather than persisting temporary environment overrides.

Profile saves hold the configuration lock across read, validation, merge, backup
and atomic write. Edits to another model survive. A revision check rejects a stale
same-model form rather than overwriting a newer save. Invalid edits and failed writes
preserve the previous file. `--config PATH` applies to both editors.

GPU offload is displayed as a percentage in both interfaces. Presets include
0%, 8%, 25%, 50%, 75% and 100%; custom percentages can include decimals. Storage
and the pinned SDK still use `model_load_options.gpu.ratio` from 0 through 1,
so entering 12.5% saves `0.125`. Existing saved ratios require no migration.
SDK aliases `off` and `max` display as 0% and 100%; opening the editor does
not rewrite them. Explicitly saving stores the equivalent numeric ratio.
This controls offloadable model layers, not a VRAM quota. Zero does not disable
the separate GPU KV-cache setting. Clearing the optional web field inherits the
global or backend default; it does not necessarily disable offloading. Saving
preserves other load options and requires explicit reload to change allocation.

Numeric controls offer shared presets and a custom-value editor. Presets are
common values, not verified memory-fit recommendations. Saving does not load a model or interrupt inference.
Use terminal `/models` to confirm reloading changed load settings, or run
`qode load MODEL`. Terminal and browser metadata refresh from actual loaded state
and current saved profiles. Generation defaults initialize new conversations.
Restart alone does not reload the model. Web model
loading still uses the explicit CLI workflow. Load/reuse checks verify the effective
profile; inference validates the actual loaded instance and capacity independently
of prospective load defaults.
An existing larger context can satisfy a smaller requested window and be reused.
To reduce its allocated memory, explicitly unload it before loading again.

## Windows server preparation

The setup wizard verifies an already-reachable endpoint. Windows-hosted LM Studio
installation remains host-side. Server startup is explicit, either through the
host CLI directly or through qode server start after configuring that CLI. Under WSL NAT, verify that the server listens on the current Windows
WSL adapter address used by the endpoint. A Windows loopback-only listener does
not accept requests to that adapter address. Mirrored networking differs.
Shell-labeled preparation, listener inspection, targeted binding, and WSL
verification commands are in [README.md](../README.md#wsl2-with-windows-hosted-lm-studio).

Saving `lms_executable` records the inference host's CLI path. `qode server start`
checks its operating-system selection and supplies the endpoint's port plus an
explicit bind IP. Setup displays the resolved bind address. No firewall or CORS
changes, model loads, automatic retries, or server stops/restarts occur. The
configured endpoint must respond after startup. If a server already listens on
another interface, inspect it on the host and stop/restart it explicitly. A stale
Windows interface address requires reviewing the route, endpoint and bind setting.
Managed startup supports HTTP; HTTPS/proxy deployments need host-side startup.

## Model state, coordination, and recovery

`active-model.json` records a verified loaded identifier, its download key,
endpoint, effort and effective settings after an explicit load/reuse. It is a
startup hint; current LM Studio inventory determines the single shared instance.
Unload clears only a matching verified pointer. Neither operation changes
`default_model_key`. A confirmed switch applies to all chats' next turns without
changing their conversation identities. Multiple loaded language-model instances
block inference; Qode does not choose one arbitrarily or unload external instances
merely because a client started.

Switch assessments bind the requested native preset to the current local
language-model inventory. REST and the SDK must agree on the exact model key and
instance name. Qode also tracks the SDK `instanceReference` across confirmation,
warning review and reuse. An alias pointing to the same weights does not authorize
unloading a different instance. The adapter checks the reference again before
unloading and requires an empty inventory before loading. Qode verifies the
sole instance before saving the new selection. A changed inventory requires
a fresh switch request.

The coordination lock covers Qode clients sharing this state directory. It cannot
prevent changes from other clients. The pinned SDK's local unload call takes an
identifier and provides no atomic comparison with the reviewed reference.

`model-operation.json` is a private atomic journal. The owner holds exclusive
`.model-access.lock` while mutating. Every start/recovery refreshes the journal
under lock; observers cannot replace cached active or unresolved state. CLI and
browser cancellation target only their own operation. Unknown outcomes survive
crashes. Standalone unload verifies the target instance is absent and preserves
unresolved state after lost results. Only explicit recovery can resolve an
unknown outcome.

The journal retains the effective settings, native model key, generated name
and SDK reference of a completed Qode load. A failed verification blocks
inference even after the worker exits. An explicit switch or unload can replace
or remove that instance. Reviewing warnings or cancelling a replacement keeps
the block in place while the unverified instance remains. Later profile edits
do not invalidate a successful selection or impose this block on external loads.

`qode model recover` checks the original endpoint and the settings saved at
load time. A cancelled load requires confirmed absence. Cleanup can unload only
the exact recorded instance. Qode saves the cleanup attempt before sending an
unload. If the reply is lost, recovery checks the inventory without resubmitting
the request. Confirming that cleanup stopped allows an explicit unload while
inference remains blocked. Missing references, including those in older failed
load records, require manual resolution in LM Studio and explicit confirmation.
Qode never adopts or unloads a replacement based on a reused name alone.
`--confirm-stopped` cannot approve a present instance with the wrong settings.
Recovery exits with status 2 while verification or cleanup remains unresolved.

Predictions hold shared access before readiness checking through worker cleanup.
Idle terminals hold no lease. Per-request records in `inference-requests/` reserve
an uncertain outcome after disconnect, child exit, or lost final result. A closed
socket is not proof that the server stopped. Completed streams clear their records,
including terminal Chat Completions finish reasons even if the caller closes before
the trailing DONE event. Upstream terminal evidence survives downstream write failure;
request readers must still finish cleanup.

Before model commands, terminal model selection/status updates and relay admission,
Qode inspects stale reservations under
exclusive model access. The pinned SDK queries processing state on the configured
server. An exact instance reporting `idle` with `queued: 0`, or a confirmed absent
instance, clears its stale inference records without user confirmation. This is
bookkeeping only; it generates no prompt and changes no loaded model. Busy/queued,
unavailable, malformed or other-endpoint state stays unresolved. The SDK processing
API is experimental; unsupported versions retain explicit recovery rather than
assuming idle. `qode model recover` inspects remaining state; `--confirm-stopped`
requires checking/stopping the request in LM Studio first.
Live active owners cannot be cleared by another client. Old `.frontend.lock`
owners require exit/restart; never remove a live lock file. The browser alone
holds `.browser.lock`; management commands do not take that lifetime lease.

## Managed browser service

This section describes the native web application's HTTP service. The dedicated
Chrome browsing worker has a separate explicit lifecycle and private profile;
see [browser configuration and limits](BROWSER.md). Its profile and socket live
under `state_dir/browser/`, and its pinned Node dependency installs under
`$XDG_DATA_HOME/qode/browser-runtime` (default `~/.local/share/qode/browser-runtime`).
`QODE_BROWSER_EXECUTABLE`, `QODE_BROWSER_HEADLESS` and `QODE_BROWSER_SEARCH_URL`
configure a new browsing worker. Explicit CLI/tool mode selections override its
initial headless default. Stop the browsing worker before changing mode or adopting
new environment settings. These values do not change LM Studio model settings.

Interactive `qode` starts the native web server asynchronously unless `--no-web`
is supplied. `qode web` reuses it, opens its authenticated URL and exits; closing
the terminal leaves the server running. `--status`, `--stop` and `--foreground`
provide explicit lifecycle controls. One-shot tasks and setup do not start it.
No source watcher or automatic reload is enabled by this startup feature.

`web-service.json` is a private (0600) record of the owner PID/start time, checkout,
port, phase and native authenticated URL. Keep its token private. It is removed
from the record when the worker exits normally. `.web-control.lock` serializes
startup/stop, and native launch retains `.browser.lock`. A transient private
`web-start-*.json` passes the validated effective config to the worker and is
removed after reading/failure. `web-service.log` holds bounded native startup/error
diagnostics, with URL announcements omitted. Stop the service before removing its
record/log files; removing a lock file is not a shutdown operation.

Readiness requires the owned process and the native token-to-cookie HTTP exchange;
a responding unrelated listener is never adopted. Busy or unmanaged listeners are
left alone. Startup has a 25-second readiness wait; timeout requests owned cleanup
and reports failure without disabling terminal input. There is no automatic retry.
Stop uses process identity and a Linux pidfd, and refuses active/uncertain inference
through the shared coordinator. This does not reload user browser drafts or load a
model. Changed backend code requires an explicit stop/start. Loaded-model state
refreshes automatically; the web settings editor's downloadable model list still
requires a restart after new downloads.

## Native state and verification

DeepSeek uses `state_dir/deepseek` for its profiles, settings, attachments, and
sessions. Session logs are upstream versioned/compressed JSONL, not Codex history.
Retired `state_dir/codex` and `state_dir/basic` data are preserved and not imported.
User Codex installations and global configuration are untouched.

`qode harness verify [deepseek] [--tools]` explicitly sends a marker probe through
the installed runtime and local relay. The optional tool probe reads a temporary
fixture. `deepseek-verification.json` records observed capabilities and runtime/model
identity, not prompts or replies. Probe conversations remain in native history.
No probe runs during setup. See [DEEPSEEK_RUNTIME.md](DEEPSEEK_RUNTIME.md) for
profile precedence, lifecycle, private runtime patches, and interface boundaries.
