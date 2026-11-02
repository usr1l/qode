# Configuration and implementation reference

Start with [README.md](../README.md) for operator commands. [TERMINAL.md](TERMINAL.md)
describes harness controls; [HANDOFF.md](HANDOFF.md) records verification limits.

## Saved settings and migration

Settings remain at `~/.config/local-llm-harness/config.json`. `--config PATH`
selects another file; otherwise `LOCAL_HARNESS_CONFIG` may select it. Session
environment overrides take precedence over saved values and built-in defaults.
Setup and Codex configuration edit saved defaults without persisting session
environment overrides. No repository file grants permissions or authorizes
remote transmission.

`schema_version: 2` separates terminal preferences and portable model settings.
Loading version 1 settings migrates in memory without writing. The retired
`timeout_seconds` field is removed; branded Codex executable paths are retained
as `legacy_codex_executable`. A configured Windows Node probe identifies the
legacy WSL/Windows deployment. Setup saves a private timestamped backup of the
original bytes, then atomically replaces validated JSON. Repeated unchanged
saves are no-ops; failed replacement preserves the previous file. Invalid,
oversized, duplicate-key, symlink, and unknown-field files are rejected.
There is no automatic repair of damaged settings.

Shared settings:

- `endpoint` / `LOCAL_LLM_ENDPOINT`: default `http://127.0.0.1:1234/v1`; only
  localhost, loopback, or private IP HTTP(S) URLs without credentials/query are
  allowed. There is no cloud fallback or redirect following.
- `deployment`: `linux` or `wsl-windows`. This identifies the inference host for
  executable discovery and memory telemetry, independently of the Linux app host.
- `model` / `LOCAL_LLM_MODEL`: legacy/startup client selection, default `qwen`.
  An explicit environment value takes precedence over the active-instance pointer.
- `default_model_key`: downloaded model key used by `qode load` without an argument;
  default empty until setup. It is separate from a loaded instance identifier.
- `state_dir` / `LOCAL_HARNESS_STATE_DIR`: default
  `~/.local/state/local-llm-harness/runtime`; never use an unrelated personal directory.
- `context_tokens` / `LOCAL_LLM_CONTEXT_TOKENS`: 1,024 through 262,144, default
  32,768. Setup offers 4K, 8K, 16K, 32K, 64K, 128K, and 256K presets within the
  selected model's reported maximum and Qode's limit. Valid current values and
  the available maximum are also included. `Custom...` accepts a whole token
  count within those limits, retrying invalid input. The current value starts
  highlighted, capped to the available maximum; 32K is labeled as a suggested
  starting point. The loaded model must have enough context. Configuration
  support is not proof of memory fit or long-input accuracy.
- `max_output_tokens` / `LOCAL_LLM_MAX_OUTPUT_TOKENS`: 1 through 16,384, default
  4,096; context must exceed it. Setup offers 256, 512, 1K, 2K, 4K, 8K, and 16K
  presets within that limit and below the chosen context size, followed by
  `Custom...`. 4K is the suggested starting point. Valid current values,
  including nonstandard counts, remain selected; an incompatible value gets a
  smaller default. Custom entry retries invalid or out-of-range counts.
- `temperature` / `LOCAL_LLM_TEMPERATURE`: finite 0 through 2, default 0.1.
- `model_service_node`: Linux Node 22+ executable, default `node`.
- `lms_executable`: explicit LM Studio CLI on the inference host, default `lms`.
  Used for server startup and setup's explicit download action. Setup discovers
  and saves a Windows `.exe` path under WSL when selected; downloading rejects a
  CLI for the other operating system instead of using another model directory.
- `lms_server_bind`: optional explicit server interface IP. Empty (default)
  uses the configured endpoint IP; `localhost` maps to `127.0.0.1`. The address
  belongs to the inference host, including Windows when invoked through WSL.
  `qode server start --bind ADDRESS` overrides it for one command without saving.
  Wildcard and multicast addresses are rejected. This controls server startup,
  not the client endpoint; an override does not rewrite the endpoint.
- `model_load_options`: optional machine-specific SDK load configuration, default
  `{}`. Fresh loads send only `contextLength`; GPU offload, quantization, and
  other hardware settings remain opt-in. Set context via `context_tokens`.
- `model_aliases`: descriptor-to-base mappings, default `{}`, without chains or
  cycles. `model_load_presets` optionally chooses a native descriptor per group.
  Legacy native presets retain their existing profile checks; setup does not
  rewrite existing weights or descriptor files. An explicit setup download adds
  files through the inference host's own LM Studio CLI.
- `model_load_timeout` and `model_cancel_grace`: 1 through 3600 seconds, defaults
  180 and 30. These bound load/cleanup operations, not generation.
- `model_ram_reserve_mb`, `model_vram_reserve_mb`, `model_critical_ram_mb`: integer
  MiB from 0 through 65536, defaults 2048, 512, 1024. Estimates remain advisory;
  critical RAM requests cancellation rather than claiming instantaneous cleanup.
- `model_host_probe`: explicit `endpoint`, `node`, optional `nvidia_smi`. The probe
  must match the endpoint and measure `linux` for Linux inference or `win32` for
  Windows inference. WSL RAM is not Windows host RAM. Missing/failed telemetry
  is unknown and requires review before a load.

Harness settings:

- `terminal_harness`: defaults to `codex`. The CLI always launches Codex, even
  when a legacy configuration names another harness. Setup saves `codex` with
  the normal backup. Legacy profiles remain stored but inactive.
- `harnesses`: inert legacy profile data, validated and preserved on saves for
  compatibility. It cannot select or launch an alternative harness. Existing
  argument/environment mappings remain stored without being evaluated.
- `executable` / `CODEX_EXECUTABLE`: optional upstream Codex executable, required
  only by the Codex terminal and web app. No exact release is required. Explicit
  settings retain their precedence. Without an explicit selection, discovery
  prefers `codex` on PATH, then the unversioned private installation, then the
  older private 0.163.0 installation as a compatibility fallback. Setup and
  runtime share discovery. `legacy_codex_executable` preserves the old branded
  path as migration information. Browser startup validates configuration, feature
  controls, and app-server initialization. Terminal launch uses native Codex
  configuration and tools without applying the browser's policy checks.

Codex integration settings:

- `reasoning_effort` / `LOCAL_LLM_REASONING_EFFORT`: default `medium`; provider
  support varies. The browser validates effort against live model capabilities.
- `instruction_policy` / `LOCAL_LLM_INSTRUCTION_POLICY`: `leading` or `preserve`,
  default `leading`. Leading normalization moves outbound system/developer
  instructions before history without rewriting native persisted messages.
- `permission_mode` / `LOCAL_HARNESS_PERMISSION_MODE`: `full-access`, `default`,
  `read-only`, default `full-access`. This controls the browser integration;
  terminal Codex uses its native approvals/sandbox configuration.
- `network_mode` / `LOCAL_HARNESS_NETWORK_MODE`: `auto` or `offline`, default `auto`.
  In the browser, Auto uses a bounded TCP availability probe and falls back to offline. Offline
  does not probe. Neither selects a hosted model; telemetry stays disabled.
  Native Codex network/tool policies are its own and are not constrained
  process-wide by Qode's relay.

Codex alone reserves 5% of context and sets compaction to
`floor(context_tokens * .95) - max_output_tokens - 2048`, requiring at least
4096 history tokens. At 32K/4K the effective window is 31,129 and compaction
starts at 24,985. Context/output settings must leave room for that reserve.

Codex terminals run the installed CLI directly in the launch directory, with
their own native tools, project instructions, approvals, and sandbox. Qode sets
`CODEX_HOME` to `state_dir/codex` to preserve history, while retaining the normal
HOME and environment. Configure the native terminal through that home's
`config.toml`; it is separate from `~/.codex/config.toml`. Model/provider, context,
reasoning, and telemetry settings use per-process overrides. The relay verifies
the selected loaded model and coordinates inference; it does not filter tools.
Recognizable legacy Qode-generated restrictive config receives a unique atomic
`config.toml.before-native-terminal-*` backup on first direct terminal launch.
Browser settings use process arguments and never overwrite native terminal config.

`qode harness configure [codex]` saves the Codex executable and preference while
retaining unrelated settings. `qode harness verify [codex] [--tools]`
explicitly sends a probe through Codex and an already-loaded
model. Private records live in `state_dir/harness-verifications/NAME.json`, with
the last result, time, detected version, model/endpoint, context/output settings,
and passed/failed/not-tested capabilities. Profile settings and executable/adapter
identity are hashed; prompts, replies, file values, tool output, environment
credentials, and raw error text are not copied into these records. Test sessions
remain in the harness's normal conversation history.

Verification reports its evidence. Changed version, executable stamp,
model/settings, Qode launch profile, or registered adapter source invalidates its
match. A malformed record is reported as unreadable and preserved until an explicit
new verification replaces it. Saves are atomic and a failed save preserves the
previous record. Evidence records are separate from model-operation/inference
journals and never resolve uncertain model work. Results describe past observed
probes, not every tool, native configuration change, project instruction, model
behavior, or future release. No test runs automatically when selecting a harness.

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
endpoint, and effort after an explicit load/reuse. New clients read it once;
already-open clients keep their own selection. Unload clears only a matching
verified pointer. Neither operation changes `default_model_key` or redirects
another client's active conversation.

`model-operation.json` is a private atomic journal. The owner holds exclusive
`.model-access.lock` while mutating. Every start/recovery refreshes the journal
under lock; observers cannot replace cached active or unresolved state. CLI and
browser cancellation target only their own operation. Unknown outcomes survive
crashes. Standalone unload verifies the target instance is absent and preserves
unresolved state after lost results. Only explicit recovery bypasses the journal.

Predictions hold shared access before readiness checking through worker cleanup.
Idle terminals hold no lease. Per-request records in `inference-requests/` reserve
an uncertain outcome after disconnect, child exit, or lost final result. A closed
socket is not proof that the server stopped. `qode model recover` inspects state;
`--confirm-stopped` requires checking/stopping the request in LM Studio first.
Live active owners cannot be cleared by another client. Old `.frontend.lock`
owners require exit/restart; never remove a live lock file. The browser alone
holds `.browser.lock`; management commands do not take that lifetime lease.

The production Codex adapter forwards Responses to the configured local upstream.
The shared HTTP transport retains protocol-neutral forwarding and tests for
Chat Completions, Messages, and model listing. Generic forwarding
preserves bodies, required protocol headers, event bytes, HTTP errors, and streaming
without a generation deadline. Incoming Authorization/X-Api-Key values are dropped.
An explicitly supplied `QODE_MODEL_API_KEY` is used only as local-server bearer
authentication. Codex-specific payload changes and complete-event keepalives are
confined to its adapter. No automatic retry or fallback model is implemented.

## History, privacy, and development reload

Retired built-in conversations and image copies remain in `state_dir/basic/`;
the removed chat implementation no longer reads or writes them.
Codex browser/terminal history remains in `state_dir/codex/`. Terminal sessions use
the launch directory; the browser uses its private workspace. Previously used external harness histories remain untouched. Export anything needed before removing application
state. Do not remove `~/.codex`, cached binaries, or model weights as cleanup.

Browser local storage caches selection, instructions, and unsent text drafts;
images stay in page memory. It does not become another authoritative session
store. Native history display reads bounded data without opening local paths or
fetching remote images. The browser's Stop preserves the conversation ID while
reporting partial text separately from history Codex actually retained.

`qode web` uses the reload supervisor. Python changes restart an idle backend;
assets refresh after active work settles. Preserve drafts/images before manual
refresh. `--no-reload` disables development watching. Terminal sessions require
restart after code changes. No generation deadline or Qode idle-unload timer is
imposed; connection/startup and cancellation cleanup use separate bounded waits.
