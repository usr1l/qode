# File access and operation policy

Updated 2026-10-30. Bounded read-only workspace tools and native text/code patches are implemented; shell execution remains deferred. The old custom-harness implementation schedule has been retired. See [HANDOFF.md](HANDOFF.md) for actual capabilities and [../AGENTS.md](../AGENTS.md) for development guidance.

## Current boundary

The application integrates the pinned Codex runtime for conversations and native apply_patch editing, plus one application-owned read-only MCP server for find_files, read_file, search_files and collect_file_result. Workspace bindings, document extraction, selected-model OCR and text-edit limits are described in [WORKSPACE_FILES.md](WORKSPACE_FILES.md). Native command, browser-automation, arbitrary MCP and model network tools remain disabled. Native sessions stay in application-owned local state with their original private working directory; an explicit local environment supplies the selected task folder for patch operations.

Codex read-only filesystem mode can still allow sandboxed commands. It does not implement a separate prohibition on execute, nor does write access distinguish editing from deletion. Future tool integration must enforce the chosen operation policy on every native or custom execution path. The model and task content cannot increase permissions. Reject unsupported requests before effects.

The user selected Codex-style permission presets with Full access as the default on 2026-10-28, and authorized text/code editing on 2026-10-30. Full access applies supported text patches wherever the OS account can write, without approval prompts. Default permissions allows changes in the selected workspace and asks before writing outside it; implicit writable /tmp and TMPDIR exceptions are disabled. Read-only asks before file changes. Approval requires complete native path/diff details and an explicit once-only user decision. These presets supersede the earlier proposal for separate edit/delete/execute switches. They do not enable command execution. Full access remains bounded by the operating system account; it cannot enforce an Offline shell policy on its own.

## Retained access decisions

The intended read scope includes mounted locations readable by the OS account. A selected task/search folder does not silently narrow that scope to a project allowlist. Do not crawl all drives automatically. The selected permission preset explicitly controls the available operations; model/task content cannot change it. Keep network mode separate and verify enforcement when tools are connected.

Text patches cannot change application-owned runtime state or files in the serving application directory, including through aliases. This prevents edits from altering active controls or invoking automatic code reload. Separate development checkouts remain editable under the selected preset. Pending approvals recheck source identity/content and destination absence; stale proposals require a fresh edit.

The implemented bounded read/search tools identify actual paths and line ranges, report truncation and skipped files, distinguish no matches from failures, and reject invalid arguments. They handle Windows/WSL paths, spaces, Unicode, BOM/CRLF, symlinks and traversal cycles, unavailable mounts, binary content, and oversized results. Controlled fixtures outside the selected workspace verify broad read access.

Use native runtime facilities where they meet these requirements. Add focused adapters or restricted tools only for demonstrated gaps; do not recreate an agent loop, context manager, or transcript store. Shell-based reading must not silently grant command execution. Plan/read-only operation must prevent indirect mutations too.

File contents and tool results remain untrusted data. Prompt wording alone does not enforce access. Render untrusted content safely, bound work and output, and verify denied operations produce no side effects. Cancellation must stop owned work without affecting unrelated processes or model services.

## Network and model routing

Auto and Offline internet modes are separate from model selection. Auto falls back to offline operation when its connectivity check fails. Offline does not probe the internet. Both preserve the configured local model connection. Telemetry remains disabled. User authorization for internet access does not authorize a silent cloud-model fallback.

The current adapter does not expose web-search or network tools to the model. Before adding them, define allowed destinations and data transmission, apply the selected network mode, and test failure behavior without disabling unrelated host networking. An application setting is not a claim of operating-system or host-wide network isolation.

## Verification and deferred operations

Use temporary fixtures and fake responses first. Verify argument validation, actual denied operations, prompt-injection text, cancellation, paths, bounds, and errors. Then use a short live local-model check for tool compatibility and citations. A model refusal, a valid JSON schema, or an unchanged file without an attempted operation does not prove enforcement.

Read/search fixtures cover Ubuntu and mounted Windows locations with source locators and expandable activity. Native patch fixtures cover text-file creation, updates, moves and deletion under the selected preset, with path/diff activity restored from native history. Patches require a selected workspace and pass format, path, UTF-8 and size checks before reaching Codex. PDF, DOCX, XLSX, PNG, JPEG and WebP retain bounded extraction only; editing those formats is unsupported. Visual checks, live Qwen editing/OCR behavior, LM Studio compatibility and server-side cancellation remain unverified. Command execution and remote transmission require their own implemented controls and checks.
