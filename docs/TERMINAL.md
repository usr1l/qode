# Terminal harnesses

Codex is the only active terminal harness. `qode`, `qode chat`, and `qode resume`
use Codex regardless of legacy saved preferences. Setup saves Codex with a backup.
`qode harness configure [codex]` edits its executable; `qode harness verify [codex]`
runs an explicit probe. List/select and `--harness` are no longer CLI options.
Alternative modules and histories remain dormant for possible future work.
`qode web` retains its Codex backend.

Setup use Up/Down and Enter for fixed choices.
At a selection, Esc or Ctrl+C exits setup. Saved choices are initially highlighted;
yes/no confirmations initially highlight No. Paths, addresses, argument JSON,
and custom token counts use text input. Plain input streams and
dumb terminals use numbered choices instead of cursor controls.

Setup uses neutral bold headings and the terminal's normal foreground for helper
text and keyboard instructions. Cyan marks the selected choice, together with the
`>` marker. Related controls stay together; defaults appear below text-field labels
and above the entry line. Full paths, URLs, and copyable commands remain available.
Setup and Codex configuration share this layout.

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

Executable discovery does not establish model compatibility. After loading a model,
`qode harness verify codex` sends a marker prompt through the normal Codex terminal.
Let the reply finish and exit normally to record the result. `--tools` additionally
asks Codex to read a temporary file using its own tools and approvals.

Partial streams, upstream failures, missing exchanges, unresolved outcomes, and
abnormal child exits do not pass. A disconnected upstream retains the normal
recovery reservation. Resume, images, and interruption remain explicitly untested
by this command. Verification creates ordinary native test conversations;
configuration does not. It never installs a harness, starts the server,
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

## Dormant built-in chat

The SDK chat implementation and its SQLite history under
`state_dir/basic/conversations.sqlite3` remain preserved. The CLI no longer
launches this mode. Its internal tests remain as regression coverage.

## Codex

Qode uses upstream Codex CLI with its own name and terminal labels.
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
`qode resume`, `--last`, and explicit IDs use the native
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

## Dormant external launchers

Claude and custom launcher modules and saved profiles remain preserved, but no
public CLI command launches or configures them. Their conversations remain in
those harnesses' own stores. The generic relay remains available internally.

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
