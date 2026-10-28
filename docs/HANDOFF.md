# Qode: current handoff

Updated 2026-10-28, user-local date. Verify source and Git state before relying on recorded observations.

## Current direction

The user retired the three-agent implementation plan and requested immediate integration of the existing Codex runtime. This application now uses pinned Codex CLI 0.163.0 through local stdio app-server. Keep application configuration, browser presentation, explicit controls, and provider compatibility here; reuse native turns, context, and session persistence. Do not build another agent loop.

Linux is the application target; WSL2 with Windows-hosted inference is a deployment option. The verified laptop checkout remains in Ubuntu WSL at `/home/tkny/projects/local-llm-harness`; native Windows LM Studio owns its local model inference. Native Linux inference has not received an end-to-end integration check. The current feature branch is `feat/agent-roadmap`; the baseline before this integration was `3ea50e8`. No remote, push, or merge is part of this task.

Pi remains the alternative described in [HARNESS_COMPARISON.md](HARNESS_COMPARISON.md). Codex's selection does not change the saved finding that Pi completed more of the shortened benchmark workflow.

## Implemented boundaries

- `cli.py`: `qode` argument parsing, startup dispatch, and the `main()` command entry point.
- `server.py`: loopback browser/HTTP interface, validated prompt/image input, native conversation IDs, Stop, resume, export, and network-mode controls. `flight_chat.py` remains a compatibility wrapper for older commands.
- `local_harness/config.py`: strict application JSON settings and environment overrides, isolated runtime state, and pinned executable selection.
- `local_harness/permissions.py`: native permission presets, scoped approval requests, and single-use user decisions. Full access is the user-selected default; tool activation remains separate.
- `local_harness/runtime.py`: owned stdio app-server processes, native thread continuation and interruption, output-aware compaction, and action-tool restrictions. Model turns have no total response deadline.
- `local_harness/relay.py`: loopback Responses relay, explicit instruction normalization, output/temperature settings, generation without read deadlines, transport keepalives, and no provider redirects.
- `local_harness/network.py`: Auto/Offline policy with a bounded connectivity probe; loss of internet availability does not disable the local model connection.
- `qode` and compatible `start-flight.sh`: start this checkout only. They do not start LM Studio or load models. The Windows shortcut still invokes the WSL launcher.
- `scripts/load_model.py`: separate operator command to load the configured local alias using the tested laptop profile. It requires an explicit model key and an optional pinned SDK; application startup remains separate.
- `tests/`: fixture-based HTTP, networking, protocol, and permission-boundary checks. Native-runtime tests use a fake local Responses provider rather than GPU inference.

The initial surface supports text and explicitly supplied images. Command execution, file mutation, browser automation, subagent delegation, and model web/network tools are not enabled. Native `request_user_input` may be advertised but remains unsupported. Command/file approval callbacks now use scoped user decisions, while unknown host actions remain rejected. The retained future access policy is [FILE_ACCESS_PLAN.md](FILE_ACCESS_PLAN.md).

Native read-only mode alone does not prohibit commands. The pinned integration also disables execution/extension features and uses empty environments on new and resumed turns. Those environment fields are experimental in this version, so the pin and actual native-protocol checks are part of the integration contract. Do not upgrade without repeating those checks.

## Network and privacy

Auto is the user-selected default. It checks TCP reachability to `1.1.1.1:443` without prompts/application data and falls back to offline operation if unavailable. Offline performs no internet probes. The browser switch changes the current application session; the configuration file sets the saved default.

The model endpoint remains local in both modes. There is no hosted-model fallback. Telemetry, analytics, feedback, remote plugins, and web search remain disabled independently of internet availability. No model network tools are exposed yet. The setting controls supported application features; it is not a host-wide firewall or a complete audit of LM Studio's outbound traffic.

## Local setup and state

The human startup/reload/recovery procedure is now [README.md](../README.md). Advanced settings and compatibility details are in [CONFIGURATION.md](CONFIGURATION.md). Keep the user guide current as behavior changes; do not send users to dated benchmark scripts for routine startup.

Application settings: `~/.config/local-llm-harness/config.json`. Runtime state: `~/.local/state/local-llm-harness/runtime`, separate from the user's normal Codex profile. These paths are outside Git. Native sessions may contain private prompts, replies, and images. The sidebar now restores saved messages through native history reads. Browser local storage retains selection and unsent text drafts. Preserve unsent images and export interrupted partial text before a manual refresh.

The user manually changed the saved `model` identifier to `qode`, unloaded the old instance, and loaded the same Q4 descriptor under `qode` with 32,768 context and GPU ratio 0.22. The user restarted the application, obtained `42` for `17 + 25`, and confirmed same-chat recall of `17 and 25`. The model had unloaded during the walkthrough and was explicitly reloaded. The loader still applies a one-hour idle TTL. These manual observations establish prompt/recall behavior, not a completed manual Stop test.

The integration check explicitly loaded alias `local-harness-qwen` from the existing medium-reasoning Qwen3.8-27B UD-Q4_K_M descriptor, with 32,768 context, GPU offload ratio 0.22, q8 K/V cache, flash attention, and one parallel session. It uses the dated WSL NAT host endpoint `http://172.17.240.1:1234/v1`. Recheck the route and server before reuse. Application startup never loads this alias automatically.

## Verification

### 2026-10-28: wide action-panel formatting

The user compared the narrow Qode popup with the native composer's wide grouped action panel and requested matching the formatting while allowing different styling. Both the action and slash panels now anchor above the entire composer, sharing its width instead of being positioned above the small left toolbar. The action menu has Add/Controls labels, compact icon/title/description rows, muted shortcuts, rounded hover states, and bounded scrolling. On narrow screens descriptions are hidden, leaving icons, labels, and shortcuts. The permissions submenu uses the same wide panel and inline descriptions on larger screens. Existing actions, IDs, permission decisions, and menu keyboard handling remain unchanged; no unavailable plugin, goal, or browser actions were added.

The empty composer is shorter. Its textarea grows from a compact initial height to a bounded maximum as text changes, is restored from a draft, or becomes visible again after Settings. Long drafts then scroll inside the textarea. This change adds no runtime capabilities.

The shipped browser handler suite passed for all existing menu/slash actions, permission synchronization, draft/image preservation, navigation, export, Stop/resume, and reload. Whitespace checks passed. Read-only HTTP checks confirmed that the live server serves the exact updated HTML, CSS, and composer script. No backend behavior changed, so native/runtime tests were not repeated. The user continues to perform visual checks; browser automation remains unused.

### 2026-10-28: reference-style composer and thread actions

The user supplied a Codex composer screenshot after requesting thread settings move out of the header. The composer now uses a rounded charcoal surface, the Work with Qode placeholder, a plus-only menu trigger, an orange shield/access control, the actual configured model label, and one circular Send/Stop action that follows turn state. The visible Message heading, keyboard-hint row, footer divider, and rectangular green Send/Stop buttons were removed. Slash commands, image attachment, permission synchronization, and busy locks still use their existing handlers. The model label is informational; this change does not implement model switching or voice input.

Thread settings and Export chat now live in the plus menu. A Back to chat button appears while the settings view is open, and settings navigation preserves the selected conversation and unsent draft/image. The former tab-strip semantics and keyboard handlers were replaced with ordinary menu navigation and heading/prompt focus; the internal view-switch helper and control IDs remain compatible. The orange access button opens the same permission submenu directly. Popup keyboard navigation now includes the relocated thread actions, with focus returning to the control that opened the menu.

All 15 targeted Python browser/network tests and the shipped JavaScript handler checks passed. Handler coverage includes settings/back navigation with preserved draft/image/session, direct access selection, actual export JSON construction through both menu and slash paths, and Send/Stop visibility during interruption. Whitespace checks passed. Read-only HTTP checks confirmed the live server serves the exact updated HTML, CSS, and composer script. Backend runtime policy did not change; no native-model test or inference prompt was run. Browser automation remains disabled at the user's request; visual matching is for manual review.

### 2026-10-28: unified composer menu and slash commands

The user requested consolidating access controls and the file chooser into a ChatGPT-style popup and adding `/` functionality. A single plus/access button now opens Add image, Permissions, and Commands. The native image picker is hidden until explicitly opened; permissions reuse the existing authoritative backend and Settings controls. Its submenu retains the execution-tools-disabled note. Menu selection, Escape, outside clicks, and keyboard focus leaving the menu close it; mode selection and Escape return focus to the trigger. Responsive popup widths and scrolling keep actions available on narrow screens.

`ui/composer.js` owns the shared local action registry and slash UI. The six commands are `/attach`, `/permissions`, `/new`, `/settings`, `/export`, and `/help`. Typing a single leading slash word filters actions; arrow keys select, Enter or a pointer activates, and Escape preserves the text. Exact commands also dispatch through Send/Ctrl+Enter. Unknown names report an error and stay in the draft. Normal paths, multiline content, and slashes within prose remain ordinary prompts. Opening permissions does not change access; the user must still choose a preset. Menu actions preserve drafts and images through the existing handlers, with New chat retaining the prior chat's draft. Composition events and busy states cannot execute commands. Model/file content is never interpreted as a slash command. No shell, web, or editing capability was enabled.

Browser handler checks passed for the combined menu, image-picker dispatch, synchronized permissions, all six local slash actions, filtering, keyboard navigation, composition handling, unknown commands, ordinary paths/prose, busy locks, and preserved drafts/images. The DOM fixture now checks IDs and hidden states against the shipped HTML. The Python suite passed 51 tests with four optional native tests skipped; runtime integration did not change. Python compilation and git diff --check passed. Read-only HTTP checks confirmed that the intended checkout serves the exact updated HTML and composer script, with Full access still selected and execution tools disabled. No browser automation or live-model prompt was used; visual checking remains manual.

### 2026-10-28: permission presets and approval controls

The user approved a Codex-style composer dropdown and matching Settings controls for Full access, Default permissions, and Read-only, with Full access as the default. The validated `permission_mode` field supports saved user configuration and an environment override. UI changes are temporary application-session choices, remain authoritative on the server after page refresh, and are blocked during preflight/turn activity. Failed changes preserve the effective selection. Shell, editing, network tools, and MCP remain disabled; the UI explicitly distinguishes the selected permission from available tools.

Native policies reach new/resumed threads and every turn. Known command/file approval requests have opaque single-use browser IDs and must match the active thread/turn. Restricted modes expose safe-text cards with command/path, working directory, reason, requested additional permissions, and Allow once/Deny/Cancel turn actions. Full access answers supported requests without prompting. Stop cancels pending requests and native turn interruption remains available. Stale, duplicate, malformed, oversized, unsupported, and cross-origin requests are rejected. Current workspace selection, native network-only approval UI, and actual tool activation belong to later steps. Full access cannot enforce network isolation by itself; resolve that boundary before enabling shell under Offline.

All 55 Python tests passed with pinned-native checks enabled, including real Codex policy propagation for all three modes and unchanged rejection of injected command/patch calls with no canary mutation. Native generation used a fake local provider, not GPU inference. Browser handler checks passed for selector synchronization, failed changes, busy locks, safe approval rendering, and decisions alongside existing history/draft/Stop/reload checks. Compilation, shell syntax, and whitespace checks passed. A read-only HTTP check confirmed that the live server serves this checkout and the new permission assets, with Full access selected, runtime ready/idle, and tools disabled. No browser automation was used; visual verification remains manual. Native tool execution and real-model tool-call behavior remain untested because tools are still disabled.

### 2026-10-27: conventional server and CLI names

The user approved separating the web server and command-line responsibilities. `server.py` now owns the HTTP handlers and `run_server()` startup/cleanup. `cli.py` owns `main()`, parses the existing `--config`, `--port`, and `--no-reload` options, and delegates to the reload supervisor or supervised worker. The installed `qode` launcher and Windows/WSL shortcut reach `cli.py` through the compatible shell entry point. `flight_chat.py` is an eight-line compatibility wrapper for older direct commands. There is no additional `main.py`; `cli.main()` is the command entry point. Model-management subcommands are still proposed, not implemented by this naming change.

Reload now watches `server.py` and `cli.py`. The supervisor starts workers through `cli.py`; the server requests a restart with return code 75. Invalid command arguments exit before supervision begins. Tests exercise the actual `qode` launcher from a temporary checkout, custom config/port forwarding, backend and CLI reload, syntax-error recovery, and absence of model turn submission during startup. Help was verified from outside the checkout for the installed launcher, direct CLI, shell compatibility entry point, and legacy Python wrapper without requiring a working config or Codex executable.

All 49 Python tests passed with pinned-native checks enabled. Browser handler checks, Python compilation, launcher shell syntax, and diff whitespace checks passed. Read-only health/status requests still identified the intended checkout and a ready, idle runtime. No GPU inference or browser automation was performed. Restart the foreground `qode` launcher once after this change to update any already-running supervisor; the existing server can continue through the compatibility wrapper in the meantime.

### 2026-10-27: settings styling

Settings now use a narrower reading column, a heading with a short description, and separate rounded disclosure cards with consistent spacing, descriptive labels, and right-aligned chevrons. Conversation and network fields sit beside their action buttons on wider screens and stack on phones. Settings use explicit system typography, consistent field heights, inset keyboard focus outlines, and bounded helper-text widths. Existing control IDs, native disclosure behavior, and application handlers remain intact.

The shipped JavaScript browser handler checks and all 14 targeted Python browser/network tests passed; git diff --check passed. An optional local CSS parser was unavailable, so no parser-based CSS validation was performed. No browser automation or live inference was used. The user retains manual visual verification, including expanded cards and narrow-screen layout.

### 2026-10-27: settings icon and separate tab

The header gear icon now opens a separate Settings tab containing the former Chat options sections: screenshots, instructions, resume by ID, and network access. Chat returns to the conversation without replacing its DOM, draft, instructions, or attached image. Opening a conversation, starting a new chat, or successfully attaching a listed screenshot returns to Chat. Tabs expose selection and panel relationships to assistive technology and support arrow keys, Home, and End. Status messages remain visible in both tabs; settings retain the existing busy locks.

The shipped browser handler checks pass for tab selection, keyboard navigation, preserved drafts/images/session IDs, edited instructions on the next turn, busy locks, and return to Chat on conversation selection or New chat, alongside the existing history, cancellation, and reload checks. The Python suite passed 42 tests with four optional pinned-native checks skipped. Python compilation, launcher shell syntax, and git diff --check passed. No model integration changed or inference prompt was submitted.

The live page showed the gear icon after reload. Automated mouse targeting failed, and Settings interactions did not receive live visual verification. The user explicitly requested stopping browser automation and will perform manual checks. Do not resume browser automation for this task. Manual verification remains: open the gear, use its sections, and return to Chat with an unsent draft preserved.

### 2026-10-27: keep the model loaded between prompts

The user requested removal of the one-hour idle unload. The loader now defaults to `--ttl 0`, translated to explicit SDK `ttl=None`, so new loads have no idle expiry. Positive TTLs remain optional. Reuse still preserves the existing instance's policy and never silently unloads or reloads it. The model remains allocated in RAM/VRAM while idle, until explicitly unloaded or the LM Studio backend stops. This is independent of the already removed generation deadlines.

At the change, `lms ps` reported no loaded models. No live model was loaded or reconfigured during this manual walkthrough. The new default applies on the next operator load. Targeted loader tests cover no-expiry default, explicit zero, positive timers, reuse, invalid timer values, and explicit `None` at the SDK boundary. The installed SDK and official LM Studio documentation were checked; no hour-long live idle observation was performed.

### 2026-10-26: conversation sidebar and live reload

The user requested saved chat threads on the left and the active chat on the right, followed by automatic development reload. Browser files now live under `ui/`; `flight_chat.py` serves only explicitly mapped assets. The sidebar uses pinned native `thread/list` and `thread/read`, with 40-chat pagination and a 12 MiB display bound. Reads use the same isolated profile, private workspace, and local provider; they do not start a model turn. Native reads restored the existing arithmetic conversation during implementation. History rendering retains plain text and embedded image data only, without opening saved paths or remote URLs. Chat selection is locked during a turn and drafts are retained per conversation.

`./qode` now launches the foreground supervisor. Asset changes refresh the page; Python changes restart an idle backend and then refresh it. A startup error leaves the supervisor waiting for a corrected Python edit. Browser selection, unsent text, and instructions survive reload in origin-scoped local storage. Unsent images pause automatic refresh. Backend requests and interruption cleanup complete before reload, and failed turns are never resent. `--no-reload` disables watching. Configuration and launcher/supervisor edits still require manual restart.

All 44 Python tests passed with pinned-native checks enabled, including native list/read without inference, display scoping, idle reload reservation, backend restart, and recovery after invalid Python. Browser handler tests passed for saved-message rendering, thread switching, draft preservation, pagination, failed opens, new chats, Stop/continue, text injection handling, and deferred reload. Firefox visual automation was blocked by the computer-use tool's URL-policy enforcement limitation. The user's running page was not refreshed or replaced, so the new layout still requires its first manual restart and visual check. The manual Stop walkthrough remains paused for this UI work.

### 2026-10-26: Qode, native interruption, and response budgets

The user approved Qode naming, native interruption with same-session continuation, 16K output testing, and removal of overall response deadlines. The UI and model instructions now use Qode; the backend alias remains `local-harness-qwen`. The executable `qode` launcher supports an installed symlink and preserves `start-flight.sh`. The user-local command is installed at `~/.local/bin/qode`; a login shell resolved it and ran `qode --help`. No shell startup files were changed.

The obsolete `timeout_seconds` configuration field, 180-second saved deadline, and 600-second built-in deadline were removed. Personal config now has `max_output_tokens: 16384`; its prior contents were preserved in `~/.config/local-llm-harness/config.json.before-qode-20261026-022108`. Other personal settings and state paths were preserved. Remove the obsolete field from other old configs before starting; unknown settings still fail validation.

Stop sends native `turn/interrupt` and waits for `turn/completed: interrupted`, with a five-second force-stop fallback for an unresponsive native process. Application shutdown waits for interruption cleanup. The UI retains the conversation ID and displays received partial text as interrupted. Native tests established that unfinished streamed text is not included in the resumed provider history, although the submitted user message and an interruption marker persist. Do not describe continuation as a generation checkpoint.

The relay uses a bounded initial connection wait and unlimited upstream generation reads. It sends SSE ping events between complete provider events to keep Codex's transport idle guard alive during silent model processing. An experiment with pinned Codex showed that an idle timeout of zero fails immediately, so zero is not used. Initial connection/startup and cancellation cleanup waits remain separate from generation. A stalled provider can wait indefinitely until Stop or a transport failure.

Live usage reporting showed that pinned Codex exposes 31,129 usable tokens for the loaded 32,768-token window (95%). The final compaction threshold is therefore 12,697: usable context minus 16,384 output tokens minus 2,048 extra headroom. The initial 14,336 calculation was corrected before completion. A native fake-provider check supplied usage above 12,697 but below 14,336, observed the actual Codex compaction request, and verified continuation. This is a history threshold, not proof that an arbitrarily large new prompt fits.

All 38 Python tests passed with the pinned-native tests enabled. They cover protocol failures, native interruption, Stop during turn creation, forced termination, shutdown cleanup, same-ID continuation, elapsed time advanced beyond the retired deadlines, output/reserve validation, provider disconnect, delayed headers, silent SSE waits, fragmented events, and native compaction. The JavaScript handler test also passed; it executes the shipped Send/Stop handlers and verifies partial-text rendering, preserved IDs, continuation, and safe text rendering without external browser packages. Python compilation, launcher shell syntax, launcher help, and whitespace checks also passed. Browser automation reported no available browsers, so visual layout/control inspection remains unverified.

The separate live check loaded the configured Q4 profile with RAM monitoring. Loading took 52.32 seconds; the lowest two-second RAM sample was 1,619 MiB, not a guaranteed minimum. Native Stop completed in 0.11 seconds after a 20-second submitted turn. The next turn used the same conversation ID and returned the requested token `QODE-5827` correctly in 51.15 seconds. It used 56 output tokens, including 49 reasoning tokens. The 16,384-token ceiling was accepted; a full 16K generated answer, output-limit saturation, long-context quality, and automatic 64K/128K expansion were not tested. The final reserve calculation received pinned-native fixture verification after the live observation.

Evidence is outside Git in `C:/Users/zheng/Documents/Codex/2026-10-26/qode-runtime/`. Qode was restarted with the final code on port 8765; `/health` matched this checkout and `/status` confirmed ready/idle, 16,384 output, 31,129 effective context, and 12,697 compaction. The model was left loaded with its existing one-hour idle-unload setting. Recheck `/health`, `/status`, and `lms ps` before relying on that running-state observation. The earlier observations below are dated history, not the current model/process state.

### Earlier integration and setup checks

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
