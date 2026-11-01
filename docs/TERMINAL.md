# Terminal harnesses

Fresh setup configures Codex as the terminal agent interface, without a harness
chooser. It reuses Codex or offers its installation/path prompt. Reruns preserve
saved alternative selections; advanced harness commands remain available. Without
setup or a saved preference, the runtime fallback is still built-in Qode chat.
`qode harness select NAME`
saves the default; `qode chat --harness NAME` overrides it for one launch.
Neither action loads a model or transfers conversations. `qode web` always
uses the Codex backend, independently of the terminal preference.

Setup and the harness chooser use Up/Down and Enter for fixed choices.
At a selection, Esc or Ctrl+C exits setup. Saved choices are initially highlighted;
yes/no confirmations initially highlight No. Paths, addresses, argument JSON,
and custom token counts use text input. Plain input streams and
dumb terminals use numbered choices instead of cursor controls.

Setup uses neutral bold headings and the terminal's normal foreground for helper
text and keyboard instructions. Cyan marks the selected choice, together with the
`>` marker. Related controls stay together; defaults appear below text-field labels
and above the entry line. Full paths, URLs, and copyable commands remain available.
The setup and custom-harness configuration screens share this layout.

Menus wrap long options and keep each key/action pair readable. Menus need at least
20 columns and 8 rows; smaller windows show a resize/cancel screen and do not accept
Enter as a choice. Resize and press a key to refresh. Decoration is limited to
supported interactive terminals; redirected output, missing/dumb TERM, and NO_COLOR
use plain text. NO_COLOR retains keyboard controls. No terminal styling is saved
in application configuration.

The palette follows the terminal theme; Qode does not set its background or use
faint rendering for functional instructions. The design applies the
[CLI color guidance](https://clig.dev/#output) and
[W3C grouping/contrast guidance](https://www.w3.org/WAI/tips/designing/) as readability
guidance, without claiming a contrast guarantee for every user-defined theme.

The harness chooser groups short names under `Available locally` and
`Install or configure`. Headers are not selectable. Version, executable,
verification, and licensing/compatibility details appear after selection rather
than inside every option. Installed means the executable was found; it does not
establish model compatibility. `qode harness list` shows availability and the last
explicit verification result separately. A failed or untested result does not
prevent selecting an installed harness.

`qode harness configure NAME` edits an executable and structured launcher mappings
without changing the selected default. Codex configuration here edits its executable;
its own tools and permissions remain in native Codex configuration. Custom profiles
also support `version_args`, including an empty array for executables without a
version command. See [adapter development](HARNESS_ADAPTERS.md).

After explicitly loading a model, `qode harness verify NAME` sends a marker prompt
through that harness. External harnesses open their normal terminal interface;
let the reply finish and exit normally to record the result. Built-in verification
sends one SDK turn and returns. `--tools` additionally asks the external harness to
read a temporary file using its own tools and approvals. Its secret content is
absent from the prompt; passing requires it in a tool result and the assistant's
completed reply. Built-in Qode reports this agent-tool probe as unsupported.

Partial streams, upstream failures, missing exchanges, unresolved outcomes, and
abnormal child exits do not pass. A disconnected upstream retains the normal
recovery reservation. Resume, images, and interruption remain explicitly untested
by this command. Verification creates ordinary native/built-in test conversations;
selection and configuration do not. It never installs a harness, starts the server,
loads a model, changes approvals, retries, or selects a fallback model.

Context uses the same selector: 4K, 8K, 16K, 32K, 64K, 128K, and 256K where
supported, followed by `Custom...`. 32K is the suggested starting point; a valid
current value remains selected. Nonstandard current values and the available
maximum also appear. Unsupported sizes are omitted. Custom entry validates
against the model and application limits and retries invalid input. Larger
contexts can require more memory; memory fit is assessed during explicit loading.

Output tokens use the same selector with 256, 512, 1K, 2K, 4K, 8K, and 16K
presets plus `Custom...`. 4K is the suggested starting point. A valid current
value remains selected. Choices stay below the selected context and within
Qode's output limit; invalid custom counts are retried. Output tokens cap the
response length; a reply can finish before reaching that cap.

The setup model list identifies the inference host and ends with `Download a
model...`. This explicit action opens that host's configured `lms get` in the
foreground terminal, retaining its native choices and confirmation prompts.
No automatic approval flag is passed. Windows-hosted inference uses the Windows
CLI and its model directory. An empty inventory still offers downloading and
continuing without a model; continuing is the default. When the downloader exits
or Ctrl+C interrupts it, setup refreshes the inventory and returns to model
selection. LM Studio manages any partial download. Setup does not load the model.

## Built-in chat

The built-in interface uses `@lmstudio/sdk` 2.0.0 through an owned Linux Node
worker. It has no external agent dependency or model-callable tools. Server
startup and model loading are separate explicit commands.

```bash
qode server status
qode models
qode load
qode
qode resume
qode resume --last
qode resume CONVERSATION_UUID
qode chat --image /path/to/image.png "Describe this image"
```

Enter sends a message. `/help`, `/new`, `/resume [ID]`, `/attach FILE`, `/model`,
`/status`, and `/quit` provide controls. `/model MODEL` explicitly loads a model;
`/model use INSTANCE` selects an already-loaded instance for this terminal.
Load warnings require review through `qode load MODEL --accept-warnings`.
`/attach` accepts up to four PNG, JPEG, WebP, or GIF files, at most 10 MiB each.
The loaded model must support vision. An empty message can submit pending images.

Ctrl+C cancels a reply through the SDK. Received text is saved as a partial
result under the same conversation ID. `/resume` displays that result and
continues with another turn, without resuming an exact generation checkpoint.
An unverified worker/server outcome remains unresolved. Check LM Studio, stop
any pending request there, then use `qode model recover --confirm-stopped`.
The SDK uses `stopAtLimit`; context exhaustion does not evict history or invoke
summarization. Start `/new` or explicitly change context settings and reload.
There is no total generation deadline or Qode idle-unload timer.

Built-in history lives in `state_dir/basic/conversations.sqlite3`. Private
attachment copies live beside it; the source file need not remain available.
One writer may own a conversation at a time. Reply text is rendered without
terminal control characters. File search, file editing, commands, external web
requests, and an agent tool loop are outside this interface.

## Codex

Select `codex` to use upstream Codex CLI with its own name and terminal labels.
Setup reuses an installed version or offers a private npm
installation. It never replaces the user's general Codex installation.
There is no exact version requirement. Qode launches the CLI directly in the
current directory and supplies a coordinated local model provider. Codex manages
its own tools, project instructions, MCP servers, plugins, approvals, and sandbox.
There is no Qode terminal tool allowlist or control-protocol bridge.
See [CODEX_RUNTIME.md](CODEX_RUNTIME.md) for compatibility checks and their scope.
The old Qode-branded build and its cached binaries remain preserved but are
retired from the supported installation path. See [CODEX_RUNTIME.md](CODEX_RUNTIME.md).

Codex terminal and browser conversations retain native history in `state_dir/codex`.
With Codex selected, `qode resume`, `--last`, and explicit IDs use the native
picker/history, including browser-created conversations. `--no-alt-screen`
keeps terminal scrollback; repeat `--image` for supported native images.
Native configuration lives in `state_dir/codex/config.toml`, separate from the
general `~/.codex` profile. Qode preserves native user settings. On first direct
launch, the old recognizable Qode-generated restrictive configuration is moved to
a unique `config.toml.before-native-terminal-*` backup; native defaults then apply.
The browser retains its existing chat-only policy through process arguments and
does not overwrite this native terminal configuration. Browser permission/network
controls do not govern external terminals, including Codex. Resuming a session
from another directory can prompt for the saved or current working directory.

Ctrl+C sends native interruption. Codex may omit unfinished assistant text from
its saved history; displayed partial text is not proof of retained native history.
A relay disconnect without an upstream final result leaves a recovery reservation.
The same conversation can continue after the unresolved provider state is checked
and explicitly reconciled. Native title requests use the same local relay.

## Claude Code and custom launchers

Claude Code remains proprietary and retains its original executable and UI.
Local-model compatibility is experimental. LM Studio documents a Messages API
connection; Anthropic does not support routing Claude Code to non-Claude models.
Sources: [Claude Code license](https://github.com/anthropics/claude-code/blob/main/LICENSE.md),
[LM Studio connection guide](https://lmstudio.ai/blog/claudecode), and
[Anthropic support boundary](https://code.claude.com/docs/en/llm-gateway).
Setup shows official installation instructions and rechecks the executable.

The chooser also links [Pi installation instructions](https://github.com/earendil-works/pi/tree/main/packages/coding-agent),
then configures a custom launcher. Custom arguments and environment mappings are
JSON arrays/objects, never shell strings. Supported literal placeholders are
`{endpoint}`, `{base_url}`, `{model}`, `{context_tokens}`, `{max_output_tokens}`,
`{session_id}`, `{prompt}`, and `{image}`. `protocol: "anthropic"` supplies an
endpoint without `/v1`; OpenAI convention includes `/v1`.

Each harness owns its tools, permissions, and session format. `resume_args`
enables explicit-ID resume; without that mapping Qode reports it unsupported.
`image_args` enables attachment argument mapping; otherwise attach through the
harness's own UI. Qode does not translate histories or generation checkpoints.
External harnesses retain their own process/network access. The relay coordinates
only requests that actually pass through it; it provides no process-wide isolation.

## Shared model access

Idle terminals hold no model lease. Every provider request holds shared access
before readiness checking and through cleanup. CLI/browser model mutations and
recovery require exclusive access. LM Studio's configured prediction capacity
determines concurrency; Qode does not raise it. The saved default model key,
verified loaded-instance pointer, and each running client's model are separate.
Loading in another client does not redirect already-open clients. A stale client
receives a readiness error and must explicitly select a loaded instance or restart.

CLI Ctrl+C cancels only that CLI's model operation. Browser Cancel is enabled
only for browser-owned operations. Other clients show the owner and phase.
`qode model recover` inspects/reconciles interrupted model operations and uncertain
inference; it does not infer GPU cancellation from a closed socket. Coordination
covers clients sharing the same state directory, not independent LM Studio tools.
