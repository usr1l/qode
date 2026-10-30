# Terminal interface

`qode` opens the installed Codex 0.163.0 terminal interface with Qode's
configured local model. Codex supplies the composer, streamed replies,
progress display, clarification questions, interruption, and session history.
Qode supplies the local provider connection, generation settings, and tool policy.

## Start and continue

Run these commands from a Linux terminal, including WSL2. Use `./qode` from
the checkout if the launcher is not installed on PATH.

```bash
qode
qode "Explain this project"
qode --image /path/to/screenshot.png
qode resume
qode resume --last
qode resume SESSION_UUID
qode web
```

`qode resume` opens the native conversation picker, including conversations
created in the browser. `--last` continues the most recent matching session.
Terminal conversations also appear in the browser sidebar. Both use the
configured state directory, private workspace, and local provider identity.

Run `qode` in multiple terminals and `qode web` alongside them. Each terminal
can use a separate conversation; all share native history. One web backend
serves any number of browser windows. A second web backend for the same state
directory is rejected, even on another port. The browser backend still accepts
one active chat response at a time. There is no configured saved-chat count cap.

Independent clients may submit requests concurrently; LM Studio's loaded
prediction-slot setting determines which requests run together or queue. Qode
does not increase that setting when opening clients. Native Codex prevents two
writers from owning the same conversation. Model changes require every active
request, including background title requests, to finish or stop. An unresolved
load must be reconciled through the web controls before new inference. These
guards cover Qode clients sharing this state directory, not external LM Studio
commands or clients using another state directory.

Exit and restart interfaces opened before this coordination update. An older
client still holding `.frontend.lock` blocks requests and model changes until
it exits. Do not delete an active lock file. OS locks release after a crash;
unresolved model-operation records still require recovery.

LM Studio must already be running and the configured model must be loaded.
Opening either interface does not start a model, download weights, or replace
the loaded instance. Before forwarding each terminal provider request, Qode
checks the loaded identifier, context, and required profile. A failed check
appears as a provider error in the terminal. Load the intended model explicitly,
then submit another message.

## Terminal controls

Press Enter to send. Codex streams the answer into the terminal and owns its
status display. Press Ctrl+C during a response to interrupt it; the composer
remains available for the next message in the same conversation. Use `/quit`
to exit. This stops the terminal and its local relay, leaving LM Studio loaded.

Native clarification questions accept choices or typed answers in the terminal.
Use the native `/help` and `/status` commands for available controls and session
information. `qode --no-alt-screen` keeps the interface in terminal scrollback.
Repeat `--image FILE` to supply multiple PNG, JPEG, or WebP images.

The separately built runtime displays Qode branding. Its underlying Codex
version remains visible; build and update procedures are in
[CODEX_RUNTIME.md](CODEX_RUNTIME.md). Model loading remains in the
existing browser controls or the separate model loader. Native menus reflect
Codex's capabilities; Qode still disables shell execution, file changes, web
search, plugins, worktree tools, and model delegation. Selecting a permission
preset does not register those tools. The only model-callable tool in this
terminal integration is `request_user_input`.

## Settings and implementation

The terminal reads the same JSON settings as the browser:
`~/.config/local-llm-harness/config.json`. Use `--config PATH` to select another
file. Configuration precedence and supported fields are in
[CONFIGURATION.md](CONFIGURATION.md). The terminal's model picker contains
only the configured model and reasoning setting. Change the Qode JSON and
restart to use another saved default. Native menu edits do not update that JSON.
Settings are local to each running client. Switching the model in the browser
does not update an already-open terminal's selection; it will reject its next
request if its configured model is no longer loaded. Finish active responses
before switching, then update/restart other clients as needed.

Normal defaults are 32,768 context tokens and a 4,096-token output ceiling.
To allow a longer answer for one terminal launch without saving the change:

```bash
LOCAL_LLM_MAX_OUTPUT_TOKENS=16384 qode
```

That larger ceiling reserves more context for output and compacts history sooner.
It does not force the model to generate that many tokens.

`local_harness/terminal.py` owns the native process and Responses relay.
`Runtime.prepare_terminal()` reuses runtime validation and settings. The relay
URL is a process override, so a dead temporary endpoint is never saved as the
browser's provider. Each terminal receives its own temporary model catalog,
removed when that client exits. Native state remains under `state_dir/codex`; the user's
ordinary Codex profile is separate. Shell credentials are not inherited.
Auto/Offline behavior and disabled telemetry retain the existing policy.

There is no total generation deadline. Startup validation and process cleanup
have separate bounded waits. Ctrl+C reaches native Codex directly; the Python
wrapper keeps the relay alive until Codex exits. Native history may omit an
unfinished assistant response after interruption, as in the browser integration.
Codex may also send a separate request to the same local model to name a chat.
Interrupting a response does not promise cancellation of that independent title
request. No hosted model is used for these requests.

`qode web` retains development watching and browser reload. Terminal sessions
require a restart after application code changes. `start-flight.sh` and
`flight_chat.py` remain browser compatibility entry points.

The integration uses the installed runtime's supported custom-provider,
local-catalog, and resume options. References:
[Codex CLI](https://learn.chatgpt.com/docs/cli/reference),
[local model catalogs](https://learn.chatgpt.com/docs/model-catalogs), and
[the pinned model schema](https://github.com/openai/codex/blob/rust-v0.163.0/codex-rs/protocol/src/openai_models.rs).
