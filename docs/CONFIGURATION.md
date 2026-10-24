# Configuration and implementation reference

Start with the [user guide](../README.md) for startup, reloading, and troubleshooting. This reference describes configuration and internal boundaries. Dated observations belong in [HANDOFF.md](HANDOFF.md).

## Settings file and precedence

The app reads `~/.config/local-llm-harness/config.json` on Linux, including WSL2. Explicit `--config PATH` selects another file; otherwise `LOCAL_HARNESS_CONFIG` can select it. Environment settings override file values, which override built-in defaults. The loader does not save settings or read repository files to grant permissions.

Use [config.example.json](../config.example.json) as a starting point and replace the executable, endpoint, and model placeholders. Invalid/unknown fields cause an error. The laptop's settings are outside Git, including its 180-second deadline; the built-in deadline remains 600 seconds.

Fields and environment overrides:

- `executable` / `CODEX_EXECUTABLE`: Codex CLI 0.163.0 executable; the default searches for `codex` on PATH.
- `endpoint` / `LOCAL_LLM_ENDPOINT`: local model endpoint, default `http://127.0.0.1:1234/v1`. Use the actual Windows-host endpoint under WSL NAT.
- `model` / `LOCAL_LLM_MODEL`: loaded name/alias, default `qwen`; the laptop uses `local-harness-qwen`.
- `state_dir` / `LOCAL_HARNESS_STATE_DIR`: private state, default `~/.local/state/local-llm-harness/runtime`.
- `timeout_seconds` / `LOCAL_LLM_TIMEOUT`: positive turn deadline up to 3,600 seconds; default 600.
- `context_tokens` / `LOCAL_LLM_CONTEXT_TOKENS`: 8,192 through 131,072; default 32,768. The separately loaded model must use the intended context too.
- `reasoning_effort` / `LOCAL_LLM_REASONING_EFFORT`: default `medium`; actual support depends on the provider/model. The app does not rewrite its template.
- `network_mode` / `LOCAL_HARNESS_NETWORK_MODE`: `auto` or `offline`, default `auto`.
- `instruction_policy` / `LOCAL_LLM_INSTRUCTION_POLICY`: `leading` or `preserve`, default `leading`.
- `max_output_tokens` / `LOCAL_LLM_MAX_OUTPUT_TOKENS`: 1 through 8,192, default 4,096.
- `temperature` / `LOCAL_LLM_TEMPERATURE`: 0 through 2, default 0.1.

Restart the app after editing saved settings. In-page network changes remain temporary. Changing context does not reload the model or implement automatic context expansion.

Endpoints accept localhost, loopback, or private IP addresses and reject public endpoints, credentials, and query strings. A private address can point to another machine; validation does not prove same-machine inference. Configure the intended service explicitly.

## Optional model loader

`scripts/load_model.py` is an operator command separate from app startup. It reads the same `RuntimeConfig` using `--config` and requires `--model-key` for the downloaded model/descriptor. The configuration supplies the endpoint, loaded alias, and context. Run `--help` for arguments, including `--gpu-ratio` and `--ttl`.

Its optional SDK dependency is pinned in `requirements-model-loader.txt`. Use a Linux virtual environment for native Linux inference, or a separate Windows environment for Windows-hosted LM Studio. Do not share a virtual environment across operating systems. The helper replaces the dated test-folder script. It never starts a server, downloads weights, sends inference prompts, or unloads another instance. It currently supports local HTTP endpoints ending in `/v1`; HTTPS and alternate paths are rejected.

The laptop profile uses 0.22 GPU offload, q8 K/V cache, flash attention, GPU KV offload, batch 2048, one parallel prediction, and disabled speculative decoding. A new load receives TTL 3,600 seconds. A compatible loaded instance is reused with its existing TTL unchanged. Conflicts or other loaded LLMs require explicit operator action.

SDK 1.5.0 does not expose three required fields in its public typed configuration. The helper contains a version-checked compatibility override for parallel sessions and both speculative-decoding switches, restores that override afterward, and verifies actual load settings. Verify this private API boundary before upgrading the SDK. The installed CLI and documented REST load endpoint do not expose all settings needed for this profile.

## Runtime boundaries

`flight_chat.py` serves the loopback browser interface and validates input. `local_harness/config.py` owns settings, `runtime.py` speaks to pinned Codex over stdio app-server, `relay.py` adapts local Responses requests, and `network.py` manages availability policy. Codex owns saved history and the turn lifecycle. This repository has no parallel agent loop or transcript database.

The runtime accepts text and supplied images. Model commands, file mutation, browser automation, subagent delegation, and web tools remain disabled. Native read-only mode alone permits commands, so the adapter also removes action tools and rejects action requests. It uses experimental empty environments and per-turn settings in the pinned protocol; upgrade checks must exercise the actual binary.

The `leading` instruction policy moves system/developer messages into leading outbound instructions because the tested Qwen template rejects those roles later in a conversation. It preserves native saved history, images, and other request items. Choose `preserve` only after verifying a compatible provider. The loopback relay forwards to the configured endpoint, rejects redirects and browser cross-origin requests, and enforces the output cap and temperature.

## Network and retained data

Auto uses a short TCP check to `1.1.1.1:443`, cached for 30 seconds when needed, without prompts or application data. Failure can be a conservative false-offline result; it does not prove every destination is unavailable. Offline skips probing. Both retain local inference and neither enables hosted-model fallback.

Telemetry, analytics, feedback export, remote plugins, and web search are disabled independently. The app mode is not a host firewall or a complete audit of LM Studio traffic.

Native state defaults to `~/.local/state/local-llm-harness/runtime`, separate from the user's normal Codex profile. It can contain prompts, answers, and images. The visible transcript stays in browser memory until exported; exports may also contain private content. Store exports outside Git.

To remove all app conversations, first export anything needed, stop the app, confirm the configured `state_dir`, and remove only that application-owned directory. Its saved IDs will become unusable. Do not delete `~/.codex` or model weights as part of this cleanup. Clearing the browser view or unloading Qwen does not delete saved conversations.

## Maintainer checks

Run the default suite in Ubuntu and enable native tests when runtime integration changes. Both commands are in the user guide. Additional checks:

```bash
python3 -m py_compile flight_chat.py local_harness/config.py local_harness/runtime.py local_harness/network.py local_harness/relay.py scripts/load_model.py
bash -n start-flight.sh
git diff --check
```

Keep model loading/live GPU checks separate from default tests. Use temporary fixtures for denied operations, cancellation, provider failures, and configuration validation. Verify the serving checkout before browser testing and preserve messages before refreshing or replacing the helper. Keep the repository local until remote setup or pushing is authorized.
