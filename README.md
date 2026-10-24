# Local LLM Harness

A Python browser application around a pinned local Codex runtime. Model inference stays in native Windows LM Studio; the application and Codex run in Ubuntu WSL. The existing browser interface supports text, locally selected images, editable instructions, chat export, native conversation IDs, and cancellation.

This repository currently stays local. A remote, push, or merge requires separate authorization.

## Architecture

`flight_chat.py` serves the browser and validates HTTP input. `local_harness/config.py` loads application settings, `runtime.py` connects to Codex over local stdio, `relay.py` adapts Responses requests for the configured local provider, and `network.py` manages internet availability. Codex owns conversation history and the agent turn lifecycle. The application does not implement another inference loop or transcript database.

The initial integration enables text and supplied-image input. Command execution, file mutation, browser automation, and model-initiated network tools remain disabled. This preserves the existing operation policy. A native read-only filesystem preset alone would still permit commands; the adapter also removes action tools and rejects action requests.

## Configure and run

Requirements: Ubuntu WSL, Python 3.10+, Codex CLI **0.163.0**, and a running local LM Studio server with the intended model loaded. No Python package installation is required. Other CLI versions are rejected until explicitly verified.

Copy `config.example.json` to `~/.config/local-llm-harness/config.json` and set the installed executable, actual local endpoint, and loaded model alias. An explicit `--config` path or `LOCAL_HARNESS_CONFIG` selects another file. Environment values override that file; missing values use documented defaults in `RuntimeConfig`.

```bash
cd /home/tkny/projects/local-llm-harness
./start-flight.sh
```

Open `http://127.0.0.1:8765`. The Windows shortcut still invokes this WSL launcher. The launcher starts only the application; it never starts LM Studio, loads another model, or silently switches providers. An occupied port is an error, not permission to reuse an unidentified helper or stop another application.

Under WSL NAT, Windows LM Studio usually needs an explicitly configured Windows-host address rather than WSL loopback. Determine the current host route and bind/access configuration separately. `config.example.json` uses loopback only as an example, not proof that Windows is reachable there. The endpoint accepts loopback/private IPs and rejects public model endpoints. Private addresses can still point to other machines; configure the intended same-machine service.

Supported environment overrides: `CODEX_EXECUTABLE`, `LOCAL_LLM_ENDPOINT`, `LOCAL_LLM_MODEL`, `LOCAL_HARNESS_STATE_DIR`, `LOCAL_LLM_TIMEOUT`, `LOCAL_LLM_CONTEXT_TOKENS`, `LOCAL_LLM_REASONING_EFFORT`, `LOCAL_HARNESS_NETWORK_MODE`, `LOCAL_LLM_INSTRUCTION_POLICY`, `LOCAL_LLM_MAX_OUTPUT_TOKENS`, and `LOCAL_LLM_TEMPERATURE`.

Defaults: 32,768 context tokens, medium reasoning, a 600-second turn deadline, Auto network mode, a 4,096-token output cap, and temperature 0.1. Model loading settings must match the selected context and reasoning capabilities. Larger contexts are configuration options, not verified reliability or automatic expansion.

The default `instruction_policy: "leading"` moves system/developer messages into leading outbound instructions because the tested Qwen template rejects those roles after conversation messages. It preserves the native saved transcript, image input, and other request items. Choose `"preserve"` only for a provider verified to support Codex's original role order. The loopback relay forwards only to the configured endpoint, rejects redirects, and enforces the output cap.

## Internet access and offline operation

Auto performs a short TCP reachability check to `1.1.1.1:443`, at most once per 30 seconds when needed. The probe sends no prompts or application data. If it fails, the application reports offline operation and keeps local inference available. A blocked probe can produce a conservative false-offline result; it does not prove that every destination is unavailable.

Offline disables probes and internet features. The browser's Network access control changes the mode for the current application session; save `network_mode` in the configuration file to set a persistent default. Neither mode switches to a cloud model. Analytics, feedback, and telemetry export remain disabled in both modes.

The initial integration exposes no web-search or model network tools. The setting establishes the policy for supported internet features; it does not invent a web-search capability. Offline is an application mode, not a laptop-wide firewall or a guarantee about unrelated programs and LM Studio traffic. Local model connections remain necessary.

## Conversations, images, and privacy

Codex state defaults to `~/.local/state/local-llm-harness/runtime`, separate from the user's normal Codex profile. Native sessions can contain prompts, replies, and image data. The browser displays a conversation ID after a turn; copy it to resume later through Resume a conversation. Only IDs belonging to this application's state are accepted. Resuming restores model context but does not reload older messages into the browser transcript.

The visible transcript remains in browser memory until exported. Export before refreshing. New chat starts a new native session without deleting older ones. Stop cancels this application's active turn and owned runtime processes; it does not stop LM Studio or unrelated programs. Server-side model cancellation is a separate behavior to verify.

Images are resized locally before submission. The screenshot picker remains limited to the configured prototype screenshot folder; only a selected image is opened. External image URLs are rejected. Model vision support depends on the loaded model and its projector.

## Verification and current state

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile flight_chat.py local_harness/config.py local_harness/runtime.py local_harness/network.py local_harness/relay.py
bash -n start-flight.sh
git diff --check
```

Default tests use fixtures and simulated model/runtime responses. Set `CODEX_NATIVE_TEST_EXECUTABLE` to the pinned CLI executable to include native-protocol tests against a fake local provider, without a GPU model. Live checks and limitations are recorded in [HANDOFF.md](docs/HANDOFF.md). Do not equate simulated protocol success with real-model compatibility.

The old three-agent dispatch packet and custom-loop roadmap have been retired. Current development guidance is in [AGENTS.md](AGENTS.md), retained access requirements in [FILE_ACCESS_PLAN.md](docs/FILE_ACCESS_PLAN.md), and selection evidence in [HARNESS_COMPARISON.md](docs/HARNESS_COMPARISON.md).
