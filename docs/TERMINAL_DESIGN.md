# Qode terminal design

## Reference study

The [Codex CLI reference](https://learn.chatgpt.com/docs/codex/cli) shows a compact
model/directory header, a prominent composer and contextual shortcut hints. Qode
adopts that hierarchy: orientation first, conversation next, input always available.

[Claude Code's interactive controls](https://code.claude.com/docs/en/interactive-mode)
pair multiline input with interruption, transcript navigation and command discovery.
Its [status-line design](https://code.claude.com/docs/en/statusline) keeps session
context near the composer. Qode adopts persistent status, keyboard-first editing
and an expandable detail layer. These are design references, not copied source,
logos or claims of equivalent features.

## Implemented skeleton

The full-screen layout has four regions:

1. A compact Qode/DeepSeek header with startup model selection, configured context
   and the caller's workspace. Cached weight identity can label a generated load
   alias; no inventory request, model load or prompt runs to draw the header.
2. A scrollable conversation with distinct user/assistant labels. Tool names and
   outcomes remain visible; F2 toggles arguments, session IDs and routine diagnostics.
   Errors and refusal results remain visible. The empty state exposes real commands.
3. A status row showing readiness or activity, elapsed task time and session identity.
   It does not invent token percentages, throughput, connected state or approval mode.
4. A bordered multiline composer and keyboard help. Enter submits, Ctrl+J or
   Alt+Enter adds a line, Tab completes known commands, and bracketed paste preserves
   newlines. Input drafted during work remains editable and is sent only by pressing
   Enter after the current task settles. There is no automatic message queue.

Use the terminal's default background/foreground, neutral bold role labels and one
cyan accent. NO_COLOR removes color. Do not assume a dark background or encode
status only through color. Keep decoration subordinate to text and workspace context.

Page Up/Down scroll the conversation; Ctrl+End follows its latest entry. Below
48 columns or 14 rows, show resize guidance, retain the draft and block submission
of hidden input. Ctrl+C can still stop work; Ctrl+D exits with an empty idle input.
The render buffer is bounded; native persisted history remains authoritative.

## Implementation boundary

`terminal_screen.py` owns layout, editing and rendering through pinned
[prompt_toolkit](https://python-prompt-toolkit.readthedocs.io/en/master/pages/full_screen_apps.html).
The screen runs on a rendering thread; `terminal_chat.py` keeps the same synchronous
chat loop on the main thread. DeepSeek launching, signal forwarding, reservations,
provider cleanup and session persistence retain their existing owners. UI callbacks
submit input or request the existing SIGINT path; they never execute tools.

Pinned, hash-checked Python wheels install into ignored
`scripts/terminal_runtime/vendor/` during explicit setup. Startup never installs
packages. `qode --plain`, unsupported terminals and missing terminal dependencies
use the simple scrollback interface. No global Python packages are changed.

This checkpoint changes terminal presentation. The browser continues to use native
DeepSeek UI components and the same shared runtime/model services. Future browser
styling should use the same hierarchy, labels and restrained accent through a
supported UI extension. This does not claim browser/terminal visual parity today.

## Expansion points

The transcript, header, composer and status row can evolve independently of the
agent loop. Model picking, native approval/question controls, transcript browsing,
Markdown/code rendering and token-level streaming need their own runtime/UI work.
Do not add decorative controls for capabilities that are not implemented. Keep
native web/headless session compatibility limits explicit.
