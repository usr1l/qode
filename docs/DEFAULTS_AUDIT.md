# Settings and defaults audit

Audited 2026-11-05 against the installed DeepSeek Harness **0.2.1-rc.5**, Qode
source, saved configuration and live Windows LM Studio. This is an observation,
not a settings change. The live model was Qwen3.5 9B Q6_K, loaded by ordinary
`qode load` after the temporary benchmarks had been unloaded.

This snapshot predates editable per-model profiles and later GPU/default changes.
Its machine values are historical. See [editable defaults](CONFIGURATION.md#editable-model-defaults)
for current precedence and [the latest handoff](HANDOFF.md) for saved model profiles.
The headroom finding below is historical. The current per-conversation policy
uses scoped native compaction with headroom sized to the effective chat budget;
see [runtime integration](DEEPSEEK_RUNTIME.md).

## Where four prediction slots came from

Qode's portable `model_load_options` default is `{}`. This installation saves
only `gpu.ratio: 0.3` there. `ModelManager.load_config()` adds the configured
context length but does not add a slot count. LM Studio supplies the remaining
effective settings, including `maxParallelPredictions: 4`.

[LM Studio documents four as its default Max Concurrent Predictions](https://lmstudio.ai/docs/app/advanced/parallel-requests).
It is inherited backend behavior, not a DeepSeek choice or a Qode hardware-tuning
decision. Slots describe concurrent model requests, not CPU threads, open chats,
parallel tools or subagent count. The current instance separately reports 12 CPU
threads. Its 64K KV pool is shared; four slots do not mean four independent 64K
windows. More requests may wait for a slot.

Eight short simultaneous Q6 requests passed at GPU ratio 0.33, but that temporary
test did not change saved defaults or establish sustained/long-context capacity.
See [the handoff](HANDOFF.md). Whether to adopt an explicit slot count remains a
user-facing configuration decision; no new default is selected by this audit.

## Qode configuration

Source: [`RuntimeConfig`](../local_harness/config.py). Saved settings override
built-ins; session environment overrides saved settings. Setup supplies discovered
paths and user selections. These values are global, not automatically per-model.
Explicit native model aliases/presets are a separate, retained mechanism.

| Setting | Fresh built-in | This installation / effect |
| --- | --- | --- |
| `schema_version` | 3 | 3 |
| `executable` | `dsh`, discovered at configuration load | Private DeepSeek 0.2.1-rc.5 |
| `terminal_harness` | `deepseek` | DeepSeek |
| `endpoint` | `http://127.0.0.1:1234/v1` | Configured Windows LM Studio endpoint |
| `deployment` | `linux` | `wsl-windows` |
| `lms_executable` | `lms` | Discovered Windows `lms.exe` |
| `lms_server_bind` | Empty | Empty; server startup resolves the configured endpoint's interface |
| `default_model_key` | Empty | `qwen3.5-9b@q6_k` |
| `model` | `qwen` | Legacy `qode`; new clients resolve the verified active instance separately |
| `context_tokens` | 32,768 | 65,536 |
| `max_output_tokens` | 4,096 | 2,048; ceiling per model response, not a whole agent task budget |
| `temperature` | 0.1 | 0.1; relay overrides every forwarded chat request |
| `model_load_options` | Empty object | GPU ratio 0.3; slot/cache/buffer options omitted |
| `model_aliases` | Empty object | Two retained machine-specific alias groups |
| `model_load_presets` | Empty object | Two retained explicit native presets; neither applies to current Q6 |
| `model_service_node` | `node` | Discovered Linux Node 22.20.0 |
| `model_host_probe` | Empty object | Configured Windows Node and GPU-memory probe |
| `model_load_timeout` | 180 seconds | 180 seconds; loading only |
| `model_cancel_grace` | 30 seconds | 30 seconds; cleanup only |
| `model_ram_reserve_mb` | 2,048 MiB | Conservative preflight comparison, not reserved RAM |
| `model_vram_reserve_mb` | 512 MiB | Conservative preflight comparison, not reserved VRAM |
| `model_critical_ram_mb` | 1,024 MiB | Reactive critical-RAM stop during loading |
| `state_dir` | `~/.local/state/local-llm-harness/runtime` | Same; DeepSeek gets its own `deepseek/` child |
| `harnesses` | Empty object | Retained inactive Claude launcher data |
| `legacy_codex_executable` | Empty | Retained former Codex location; inactive |
| `reasoning_effort` | `medium` | Inactive legacy field; does not set DeepSeek/Qwen thinking |
| `network_mode` | `auto` | Inactive legacy field; not a DeepSeek offline policy |
| `instruction_policy` | `leading` | Inactive legacy field |
| `permission_mode` | `full-access` | Inactive legacy field; does not grant DeepSeek full access |

The benchmark's 3 GiB RAM / 384 MiB VRAM stop thresholds and half-second polling
were private test-controller settings. Ordinary `qode load` does not inherit them.
Its reserves and critical threshold are the separate settings above.

## LM Studio effective settings

These values were read from the loaded instance, not assumed to be universal
defaults for other machines or model files. Apart from context and GPU ratio,
Qode did not explicitly request these values for this Q6 load.

| Load setting | Observed value |
| --- | --- |
| GPU offload | Ratio 0.3, even GPU split, no disabled GPUs, CPU expert ratio off |
| Context / parallelism | 65,536 tokens, 4 slots, unified KV cache enabled |
| Eval / physical batch | 2,048 / 512 |
| Context checkpoints | 32 |
| Flash attention / KV GPU offload | Both enabled |
| K/V quantization override | Both false; `useFp16ForKVCache: true` |
| Auto-fit / strict VRAM cap | Both false |
| Keep model in memory / memory mapping | Both true |
| Direct I/O | False |
| RoPE frequency base / scale override | Both false |
| Seed override / expert count override | False / 0 |
| Custom llama.cpp argument override | Disabled; empty override/disable lists |
| Reasoning budget message | Empty |
| Speculative MTP / simple draft / draft model | Disabled / disabled / empty |
| Inactive speculative load parameters | Maximum 3 draft tokens, minimum 0, continuation probability 0 |
| Loaded-instance TTL | None |

The SDK's read-only `getBasePredictionConfig()` reported the following. These are
server-side base settings, not a captured final HTTP inference request. A request
or server API path can override them; effective long-context HTTP behavior has
not been tested in this audit.

| Prediction setting | Observed base value / Qode override |
| --- | --- |
| Maximum output | Base unlimited (`false`); Qode caps to 2,048 |
| Temperature | Base 0.1; Qode forces 0.1 |
| Thinking / reasoning budget | Enabled / no explicit budget |
| Reasoning parsing | Enabled; `<think>` / `</think>` delimiters |
| Context overflow | `truncateMiddle`; no explicit Qode HTTP override |
| Top-K / top-P / min-P | 40 / 0.95 / 0.05 |
| Repetition / presence penalty | 1.1 / disabled |
| CPU threads | 12 |
| Stop strings / tool-call stop strings | Empty lists |
| Structured output / raw tools | None at base level; harness requests provide their tool catalog |
| Tool choice / naming | Auto / `removeSpecial` |
| XTC probability / threshold / log probabilities | Disabled |
| Draft model | Empty; inactive draft defaults: exact tokens 2, continue probability 0.75, minimum length 0 |
| Image maximum dimension | 2,048 pixels; model-preferred maximum not ignored |

Consequently, the short benchmark settings (thinking disabled and `stopAtLimit`)
are **not** the ordinary DeepSeek launch settings. Successful benchmark replies
do not validate thinking budgets or context handling in the agent interface.

## Overrides Qode applies to both interfaces

Source: [`deepseek_launch.py`](../local_harness/deepseek_launch.py),
[`deepseek_runtime.py`](../local_harness/deepseek_runtime.py) and
[`network.mjs`](../scripts/deepseek_runtime/network.mjs).

| Control | Effective Qode choice |
| --- | --- |
| Agent default route | `qode-local` and verified loaded instance; upstream base names `deepseek-official/deepseek-flash` |
| Provider protocol | OpenAI-compatible Chat Completions through a fixed-upstream loopback relay |
| Catalog context/output | Qode configured values, currently 65,536 / 2,048; overrides the custom-provider fallback 262,144 / 32,768 |
| Declared input | Text and images; actual model/image compatibility still requires verification |
| Developer role | Declared unsupported by this provider profile |
| Output / temperature | `max_tokens` capped, temperature forced by shared relay |
| Explicit thinking control | None; no Qwen thinking mapping or reasoning-effort declaration |
| Provider retries | Zero; Qode adds no automatic retry or fallback model |
| Generation / provider idle deadline | Disabled through private version-specific patches and zero settings |
| Connection establishment | Ten-second HTTP connection timeout; no HTTP header/body generation deadline |
| Background model-generated titles | Disabled; fallback titles remain |
| Fallback title sizing | Upstream 5 words / 40 bytes, maximum title 80 bytes |
| Telemetry | Disabled through `DSH_TELEMETRY_DISABLED=1` |
| Data home | Qode private `state_dir/deepseek` for profiles, settings, attachments and sessions |
| Startup lifecycle | No automatic server start, model load, model download or dependency installation |
| Cancellation | Forward interruption; wait for child cleanup; preserve uncertain inference outcomes |
| Tools and permissions | Native harness behavior; no Qode tool allowlist or blanket approval |

Provider retry count zero does not disable every native recovery workflow.
DeepSeek's compactor and image-offload plugin can reconstruct a request and retry;
those mechanisms need separate policy review. Qode's relay itself never retries.
Local model routing also does not isolate native tools or user-added providers
from the network.

## Native DeepSeek defaults relevant to daily use

These come from installed `dsh-base`, `dsh-web-app` and plugin sources at
0.2.1-rc.5. Session choices, native environment variables and user patches can
override them. Both profile patches were inspected: headless was empty; web only
acknowledged the welcome notice. No home-level patch existed. Existing sessions
and browser-local UI state were not audited for overrides.

| Area | Native default / consequence |
| --- | --- |
| Permission preset | `workspace-write` with approval policy `ask`; environment/session choices can override |
| Missing approval answerer | Fails closed; headless has no browser approval UI |
| Tool presentation | Native tool calls; PTC is an explicit alternative |
| Parallel tool dispatch | Up to 10; nested subcalls also default to 10 |
| Subagents | Up to 8 active children per activation tree; parent does not consume a child slot; default depth 1 |
| Subagent model | Inherit parent unless supported explicit selection changes it; separate from LM Studio slots |
| Agent instructions | Global/project `AGENTS.md` and `CLAUDE.md` plus local overlays; rendered budget 65,536 bytes; individual source cap 1 MiB |
| Skills | Default roots enabled, no extra custom directories; watching enabled, polling disabled |
| Files | Read, image-read, write and edit registered, subject to native permissions |
| Read limits | 2,000 lines, 2,000 characters per line, 51,200 bytes |
| Search | Glob 100 results, grep 250 matches, 30-second timeout; over-limit glob sampling disabled |
| Bash | Default executor timeout 60 seconds; background execution and promotion on timeout enabled; distinct from model generation |
| Tool timeouts | No universal tool timeout; tools that declare budgets get cooperative timeout handling |
| Tool result pruning | Threshold 8,192 characters; retain 4,096 head + 1,024 tail |
| Large tool output | Inline token budget 12,500, spill policy enabled |
| Repeated tool reminders | At 3, 5 and 8 repeated calls |
| Web search | DeepSeek-backed service requiring its credentials; local LM Studio alone does not supply search |
| Web fetch | HTTP provider; 30 seconds, 5 MB response cap, 100,000 body characters, 5 redirects |
| Search timeout | 60 seconds in shipped composition |
| Session persistence | Native versioned JSONL storage; checkpoints before model requests and top-level tool dispatch |
| Projection cache | Write after 200 events or 5 seconds |
| Content-search index | Opt-in; web default `openAt: never` |
| Attachments | 20 images/message; 20 MiB/image, 200 MiB/message input limits; normalization applies |
| Image request limits | Provider total 20 MiB; normalization target 2,048 x 2,048 pixels and 1 MiB/image |
| Plugin-management tools | Disabled in shipped base/standard preset; user plugin-management UI is separate |

These describe configured functionality, not proof of sandbox isolation or live
tool reliability on this machine. No model tool execution, approval flow, image
request or network-isolation test was performed during this audit.

## Compaction mismatch

Native defaults: automatic compaction enabled; pressure ratio **0.8**; retained
tail ratio **0.16**; headroom **65,536 tokens**; summarization maximum defaults to
the headroom value; summarization retries **1**; context-overflow retries **1**;
summarization provider/model unset, using the selected route.

The source computes pressure budget as:

```text
context window - reserved output - compaction headroom
65,536 - 2,048 - 65,536 = -2,048
```

That is invalid. `resolveCompactSpec()` throws; the automatic pre-step handler
logs a warning and continues without compaction. Qode currently supplies no
override. The fresh Qode 32K/4K defaults also conflict with that headroom.
This is a source/configuration finding, not a live full-context test. It should
be fixed and tested in both the headless base and the web preset's isolated
compaction service before relying on long conversations. A shared policy needs
explicit output reservation, smaller valid headroom and a summarization budget
compatible with the relay cap. No replacement values are applied by this audit.

## Terminal and web differences

This table records the pre-terminal-UI audit snapshot. The later initial terminal
adds bare `qode` as a prompt loop over headless tasks; `qode web` remains the browser
entry point. See [current interface behavior](DEEPSEEK_RUNTIME.md#interfaces-and-limitations).

| Concern | Terminal (`headless`) | Web |
| --- | --- | --- |
| Entry point | `qode chat "task"`; one task, final output or JSON events | `qode` / `qode web`; browser interface |
| Interactive TUI | Not shipped | Not applicable |
| Composition | `dsh-base` + `dsh-headless` | `dsh-base` + `dsh-web-app` |
| Tools | Shared base registrations | Selected agent preset, default `standard` |
| Workspace | Invoking directory | Workspace chosen in browser |
| Permissions | Shared native defaults; requests requiring an unavailable answerer fail | Native controls and approval UI |
| Resume | Headless native sessions; source rejects sessions carrying a web agent preset | Native web history/presets |
| Attachments | No Qode CLI mapping | Native browser composer |
| Schedules and interactive question tool | Not mounted in the ordinary headless bundle | Mounted in standard preset |
| Credentials/account interaction | Native managed credential/account plugins disabled by headless bundle | Native account/credential UI available |
| Profile reload | Disabled | HMR enabled for native profile configuration |
| Interface address | No HTTP listener | Qode binds 127.0.0.1:8765; upstream web default port is 3080 |
| Browser authentication | Not applicable | Native tokenized launch URL/cookie |
| Appearance/language | Terminal output/JSON | System theme; text/code/terminal fonts 14/11/13 px; browser-derived locale (English/Chinese available) |

Shared model settings already use the same Qode launch overlay and relay.
Changing a web preset alone does not change the headless tool tree. A common
home-level native patch is applied to both profiles, but Qode's final launch
overlay wins for the route it owns. Same-core behavior does not imply that every
session can move between profiles. Future shared behavior edits must cover both
compositions and their verification; surface-specific changes must be identified.

## Detailed exports and verification limits

Private read-only diagnostic exports are under
`~/outputs/qode-defaults-audit-2026-11-05/`:

- `qode-builtins.json`, `qode-saved.json`: complete field inventory; retained
  external-harness bodies omitted from the saved-settings export.
- `lmstudio-loaded.json`, `lmstudio-prediction-defaults.json`: observed settings,
  without the prompt template.
- `headless-upstream.yaml`, `web-upstream.yaml`: full native composed configuration.
- `headless-effective.yaml`, `web-effective.yaml`: composition with Qode overlay;
  diagnostic endpoint is a placeholder and was never contacted.
- `headless-schema.json`: complete reported schema export, 98 entries.
- `web-schema.json`: **partial** export, 191 entries. Upstream schema exporter
  exits 1 for four agent-preset carriers; details in `web-schema.stderr`.
- `headless-declared-defaults.json`, `web-declared-defaults.json`: extracted schema
  defaults, 272 and 395 field paths respectively. They are declarations, not
  evaluated runtime values. Source-level defaults such as compaction are listed
  separately above. Disabled/plugin-optional rows remain in the exports.

Both configuration dumps succeeded without booting the apps. The partial web
schema result is not a successful complete-schema check or a runtime failure.
The installed sources supplied the standard-preset details omitted by schema
projection. No inference was sent, no model was reloaded, and no runtime/profile
settings were edited. Browser-local choices and existing-session overrides are
outside this audit. Do not describe this as an exhaustive evaluation of every
optional plugin or backend implementation constant.

## Sources

- Qode: `local_harness/config.py`, `models.py`, `model_operations.py`,
  `deepseek_launch.py`, `deepseek_runtime.py`; `scripts/deepseek_runtime/network.mjs`.
- Installed 0.2.1-rc.5 bundles: `@deepseek-ai/dsh-base/cordis.patch.yml`,
  `dsh-headless/cordis.patch.yml`, `dsh-web-app/cordis.patch.yml` and
  `dsh-web-app/presets/standard.patch.yml`.
- Installed plugin sources: `dsh-compaction-basic`, `dsh-agent-loop`,
  `dsh-subagent`, `dsh-agent-default-model`, `dsh-user-approval`,
  `dsh-llm-pi-ai`, `dsh-tool-fs`, `dsh-tool-fs-search`, `dsh-client-ui-theme`.
- [Upstream profile reference](https://github.com/deepseek-ai/deepseek-harness/blob/master/apps/cli/reference/README.md)
  and [provider guide](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/user/guide/providers.md).
  Online master can differ from this installed version; installed code governs
  the version-specific findings above.
