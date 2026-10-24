# Local LLM Harness: current handoff

Updated 2026-10-24, user-local date. Verify source and Git state before relying on recorded observations.

## Current direction

The user retired the three-agent implementation plan and requested immediate integration of the existing Codex runtime. This application now uses pinned Codex CLI 0.163.0 through local stdio app-server. Keep application configuration, browser presentation, explicit controls, and provider compatibility here; reuse native turns, context, and session persistence. Do not build another agent loop.

Linux is the application target; WSL2 with Windows-hosted inference is a deployment option. The verified laptop checkout remains in Ubuntu WSL at `/home/tkny/projects/local-llm-harness`; native Windows LM Studio owns its local model inference. Native Linux inference has not received an end-to-end integration check. The current feature branch is `feat/agent-roadmap`; the baseline before this integration was `3ea50e8`. No remote, push, or merge is part of this task.

Pi remains the alternative described in [HARNESS_COMPARISON.md](HARNESS_COMPARISON.md). Codex's selection does not change the saved finding that Pi completed more of the shortened benchmark workflow.

## Implemented boundaries

- `flight_chat.py`: loopback browser/HTTP interface, validated prompt/image input, native conversation IDs, Stop, resume, export, and network-mode controls.
- `local_harness/config.py`: strict application JSON settings and environment overrides, isolated runtime state, and pinned executable selection.
- `local_harness/runtime.py`: owned stdio app-server processes, native thread continuation, bounded turn deadlines, cancellation, and action-tool restrictions.
- `local_harness/relay.py`: loopback Responses relay, explicit instruction normalization, output/temperature settings, bounded forwarding, and no provider redirects.
- `local_harness/network.py`: Auto/Offline policy with a bounded connectivity probe; loss of internet availability does not disable the local model connection.
- `start-flight.sh`: starts this checkout only. It no longer launches Linux LM Studio or loads Qwen on CPU. The Windows shortcut invokes that WSL launcher.
- `scripts/load_model.py`: separate operator command to load the configured local alias using the tested laptop profile. It requires an explicit model key and an optional pinned SDK; application startup remains separate.
- `tests/`: fixture-based HTTP, networking, protocol, and permission-boundary checks. Native-runtime tests use a fake local Responses provider rather than GPU inference.

The initial surface supports text and explicitly supplied images. Command execution, file mutation, browser automation, subagent delegation, and model web/network tools are not enabled. Native `request_user_input` may be advertised but host action callbacks are rejected rather than granted. The retained future access policy is [FILE_ACCESS_PLAN.md](FILE_ACCESS_PLAN.md).

Native read-only mode alone does not prohibit commands. The pinned integration also disables execution/extension features and uses empty environments on new and resumed turns. Those environment fields are experimental in this version, so the pin and actual native-protocol checks are part of the integration contract. Do not upgrade without repeating those checks.

## Network and privacy

Auto is the user-selected default. It checks TCP reachability to `1.1.1.1:443` without prompts/application data and falls back to offline operation if unavailable. Offline performs no internet probes. The browser switch changes the current application session; the configuration file sets the saved default.

The model endpoint remains local in both modes. There is no hosted-model fallback. Telemetry, analytics, feedback, remote plugins, and web search remain disabled independently of internet availability. No model network tools are exposed yet. The setting controls supported application features; it is not a host-wide firewall or a complete audit of LM Studio's outbound traffic.

## Local setup and state

The human startup/reload/recovery procedure is now [README.md](../README.md). Advanced settings and compatibility details are in [CONFIGURATION.md](CONFIGURATION.md). Keep the user guide current as behavior changes; do not send users to dated benchmark scripts for routine startup.

Application settings: `~/.config/local-llm-harness/config.json`. Runtime state: `~/.local/state/local-llm-harness/runtime`, separate from the user's normal Codex profile. These paths are outside Git. Native sessions may contain private prompts, replies, and images. Export the browser transcript before reloading; native resume restores model context but does not reload old messages into the browser view.

The integration check explicitly loaded alias `local-harness-qwen` from the existing medium-reasoning Qwen3.8-27B UD-Q4_K_M descriptor, with 32,768 context, GPU offload ratio 0.22, q8 K/V cache, flash attention, and one parallel session. It uses the dated WSL NAT host endpoint `http://172.17.240.1:1234/v1`. Recheck the route and server before reuse. Application startup never loads this alias automatically.

## Verification

The 2026-10-24 manual-setup documentation separates native Linux and WSL2/Windows installation, startup, and model lifecycle steps. README.md contains the operator commands; AGENTS.md defines platform boundaries and verification requirements. The hardware section records the tested 32 GB RAM / 8 GB VRAM baseline, a 64 GB RAM recommendation for additional headroom, and a 30 GB SSD installation allowance for the approximately 17.4 GB model. These are scoped to the documented Q4 profile, not universal minima. No one-command installer has been implemented.

Read-only preparation for the user's first manual walkthrough confirmed the configured Linux Codex version (0.163.0 with Node 22.20.0), the installed Windows loader SDK (1.5.0), the correct serving checkout through /health, and WSL access to the Windows model endpoint at 172.17.240.1:1234. Windows lms ps returned no loaded models. The browser helper was idle on port 8765. A model listing from /v1/models only confirmed server access and downloaded inventory. No model was loaded/unloaded, no prompt was sent, and no service was restarted during this documentation change; the user requested to perform those steps for practice.

The noninteractive WSL shell inherited Windows npm/Codex PATH entries and lacked Linux node on PATH. The saved absolute Linux Codex path remains valid, and the runtime prepends that launcher's directory before spawning it. The walkthrough explicitly selects the existing Linux Node environment for manual terminal commands. Do not interpret the shell PATH issue as a need to reinstall a working runtime.

For this documentation-only checkpoint, all 12 Bash and six PowerShell examples passed syntax parsing, 14 local documentation file links resolved, and git diff --check passed. Syntax parsing did not execute installation or model commands. Application tests and model inference were not rerun for prose changes.

On 2026-10-24, the human README and configuration reference were added alongside the maintained model-loading helper. Its optional Windows environment was created at `%LOCALAPPDATA%/local-llm-harness/model-loader` with `lmstudio==1.5.0`. The documented PowerShell path loaded the existing Q4 descriptor and verified the alias, 32K context, 0.22 GPU ratio, q8 K/V, flash attention, batch 2048, parallel=1, and both speculative modes disabled. A second run reused the same instance without changing its TTL or creating another copy. The loader never sends inference prompts. Other concurrently operating model clients remain outside its duplicate-prevention guarantee.

The expanded suite passed all 32 tests with native Codex tests enabled, including eight loader tests independent of the SDK/server. The README's PowerShell examples parse, and the actual startup block passed against the already-running Windows daemon/server. A cold machine boot and a fresh model inference turn were not repeated for that documentation/helper change. That check ended with Qwen loaded, subject to its one-hour idle timeout; the later manual-setup inspection above supersedes this loaded-state observation. During the live load, sampled free system RAM briefly reached 0.94 GiB and later recovered to 13.17 GiB; these samples are not a measured minimum or a memory-capacity guarantee.

The real local Qwen service completed three HTTP checks through this application's native Codex runtime: a fresh session returned READY (70.21 seconds), the same session recalled MAPLE-482 after switching from Auto to Offline (76.87 seconds), and a supplied red JPEG was identified as Red (78.04 seconds). Auto returned online afterward. These are functional smoke checks, not comparative performance scores or long-context benchmarks.

The first resumed attempt exposed Qwen's requirement that system/developer messages precede conversation messages. The default `instruction_policy: "leading"` now normalizes only the outbound provider request. Native persisted history, image inputs, other request items, and streamed responses remain intact. `"preserve"` is available for compatible providers. The local relay rejects redirects and browser cross-origin requests; it applies the configured output cap and temperature. The failed attempt remains in the evidence directory alongside the successful retry.

Native Codex tests against a fake provider verified fresh/resumed history, updated instructions, byte-preserved images, cancellation and upstream disconnect, and rejection of injected command/patch calls with no canary mutation. Browser/HTTP fixture tests cover validation and network behavior without a GPU model. Visual browser verification was unavailable through this session's browser automation service. A process-scoped external-network block was not applied to the real model; the Offline smoke check verifies the application setting, not host isolation.

The final combined suite passed all 24 tests with `CODEX_NATIVE_TEST_EXECUTABLE` set to the installed 0.163.0 binary. This includes cancellation during the connectivity probe and the gap before native startup, concurrent-request rejection, and atomic network-mode changes. Python compilation, embedded JavaScript syntax, shell syntax, documentation links, and `git diff --check` passed.

After restarting the owned helper with the final code, a live cancellation check returned HTTP 409 with the conversation ID and cleared busy state in 0.43 seconds. This verifies application/native-turn cancellation; it does not measure LM Studio's internal GPU scheduling. The helper remains available at `http://127.0.0.1:8765`, with Auto mode and the local Qwen alias configured. Verify `/health` and `/status` before relying on this dated running-state observation.

Live evidence is stored outside Git in `C:/Users/zheng/Documents/Codex/2026-10-23/codex-harness-integration/`.

## Retired planning

The `agent-plans/phase-a` packet, old A0 task note, prior planning/runtime-dispatch notes, and A0-F3 custom-harness roadmap have been removed from this checkout. Their history remains in Git. The previously prepared worker worktrees/branches were not reset or deleted; they are inactive historical snapshots and must not be used as current implementation instructions.

## Next work

Subsequent work should address concrete user needs: browser-visible restored history, controlled read/search tools, actual internet tools under Auto/Offline policy, and measured context expansion. Do not treat 64K/128K workflows, dynamic expansion, native Windows execution, or a general-purpose coding agent as already verified.
