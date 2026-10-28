# File access and operation policy

Updated 2026-10-28. These are retained product requirements, not a claim that file tools exist. The old custom-harness implementation schedule has been retired. See [HANDOFF.md](HANDOFF.md) for actual capabilities and [../AGENTS.md](../AGENTS.md) for development guidance.

## Current boundary

The application integrates the pinned Codex runtime for text and supplied-image conversations. Native command, edit, browser-automation, and model network tools are disabled in this first slice. Native sessions may be stored in application-owned local state; that does not grant the model permission to modify arbitrary files.

Codex read-only filesystem mode can still allow sandboxed commands. It does not implement a separate prohibition on execute, nor does write access distinguish editing from deletion. Future tool integration must enforce the chosen operation policy on every native or custom execution path. The model and task content cannot increase permissions. Reject unsupported requests before effects.

The user selected Codex-style permission presets with Full access as the default on 2026-10-28. The implemented presets are Full access (no native sandbox or approval prompts), Default permissions (workspace write with on-request approvals), and Read-only (read-only sandbox with on-request approvals). These explicit presets supersede the earlier proposal for separate edit/delete/execute switches for this milestone. They do not enable action tools. Full access remains bounded by the operating system account; it cannot enforce an Offline shell policy on its own.

## Retained access decisions

The intended read scope includes mounted locations readable by the OS account. A selected task/search folder does not silently narrow that scope to a project allowlist. Do not crawl all drives automatically. The selected permission preset explicitly controls the available operations; model/task content cannot change it. Keep network mode separate and verify enforcement when tools are connected.

Future bounded read/search tools must identify actual paths and line ranges, report truncation and skipped files, distinguish no matches from failures, and reject invalid arguments. Handle Windows/WSL paths, spaces, Unicode, BOM/CRLF, symlinks and traversal cycles, unavailable mounts, binary content, and oversized results. Broad read access must be tested using controlled fixtures outside the project.

Use native runtime facilities where they meet these requirements. Add focused adapters or restricted tools only for demonstrated gaps; do not recreate an agent loop, context manager, or transcript store. Shell-based reading must not silently grant command execution. Plan/read-only operation must prevent indirect mutations too.

File contents and tool results remain untrusted data. Prompt wording alone does not enforce access. Render untrusted content safely, bound work and output, and verify denied operations produce no side effects. Cancellation must stop owned work without affecting unrelated processes or model services.

## Network and model routing

Auto and Offline internet modes are separate from model selection. Auto falls back to offline operation when its connectivity check fails. Offline does not probe the internet. Both preserve the configured local model connection. Telemetry remains disabled. User authorization for internet access does not authorize a silent cloud-model fallback.

The current adapter does not expose web-search or network tools to the model. Before adding them, define allowed destinations and data transmission, apply the selected network mode, and test failure behavior without disabling unrelated host networking. An application setting is not a claim of operating-system or host-wide network isolation.

## Acceptance for future file capabilities

Use temporary fixtures and fake responses first. Verify argument validation, actual denied operations, prompt-injection text, cancellation, paths, bounds, and errors. Then use a short live local-model check for tool compatibility and citations. A model refusal, a valid JSON schema, or an unchanged file without an attempted operation does not prove enforcement.

The first file-capable slice should find/read/search named fixtures in Ubuntu and mounted Windows locations, cite correct evidence, show tool activity, obey limits, and retain no authority to modify those fixtures. Editing, deletion, command execution, remote transmission, and richer document readers require their own implemented controls and checks.
