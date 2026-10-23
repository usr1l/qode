# File access and terminal harness plan

Status: feature specification and retained decisions; file-access implementation is pending. Updated 2026-10-23. See [HANDOFF.md](HANDOFF.md) for verified project state and [ROADMAP.md](ROADMAP.md) for work packages, parallel execution, and integration gates. Development remains local; this document does not authorize a remote, push, or merge.

## Decisions already made

Build the first file-capable interface in the Ubuntu terminal. Keep the reusable application logic independent of terminal printing and browser HTML. The existing browser can use the same logic later, and a replacement visual interface can also use it. A terminal interface is a way to operate the harness; it does not determine the harness's underlying capabilities.

The user selected this file-access scope: any mounted folder that the operating-system account can read. The first implementation will therefore use broad read access, without a project-only folder allowlist or a blanket ban on hidden files. This is a planned capability, not a reason to scan personal files during planning. Operating-system permissions still apply. Reading, writing, deleting, and executing programs are separate capabilities.

Commit completed, verified pieces with test results and limitations recorded in the task handoff. Preserve unrelated changes and stage explicit files. Independent tasks may proceed concurrently under the roadmap's ownership and dependency rules; integrate and verify their combined behavior at each gate.

## What exists today

`flight_chat.py` combines the browser page, HTTP handling, screenshot selection, and a single LM Studio request in one Python file. It uses `/api/v1/chat`, the fixed alias `qwen`, six recent messages encoded as a text transcript, and a 1,024-token output cap. It does not implement a general tool-call execution loop, a terminal agent, general file access, or saved sessions.

`start-flight.sh` starts the services and loads Qwen on CPU with 65,536 context tokens if alias `qwen` is absent. An already-loaded instance keeps its own settings. Existing browser routes and response shapes remain unchanged during the terminal work. Check installed tools and versions when implementing a task rather than relying on a past environment snapshot.

The launcher can reuse a browser helper from the separate Downloads flight kit. Merely editing this repository does not establish which code a running helper serves. Browser integration must check the serving checkout and preserve unsaved browser conversations before replacement.

## Capability target

Build toward the same broad categories found in coding assistants: inspect files, search a project or another selected location, edit files, run development commands, retain task state, report tool activity, and verify results. These are separate engineering milestones. Tool availability does not guarantee equal reasoning quality, speed, context use, or reliability across models. We will measure the local model's tool use before adding more authority.

The first useful outcome is: the user names a directory or file in the terminal, asks a question, and the harness finds relevant text, reads it, and returns an answer citing actual file paths and line ranges. The user can see which operations occurred and interrupt them. This works with the downloaded model while offline for locally available files.

## Architecture and model portability

Use one small Python package, tentatively `local_harness`. Proposed responsibilities are configuration, the model connection, the agent loop, file tools, session state, and terminal interaction. These are proposed boundaries, not existing modules or a commitment to a large framework.

The first terminal model connection will target native Windows LM Studio's `/v1/chat/completions` endpoint because it documents structured function calling. The existing browser can retain its `/api/v1/chat` protocol until the shared core is verified, but B1 must configure its backend and remove the legacy Linux CPU startup path. Use one authoritative configuration implementation. The terminal connection layer must retain native message roles, tool-call IDs, and tool results; the existing browser's labeled text transcript is not a sufficient tool protocol.

Put the selected backend, server address, model identifier, timeout, output budget, reasoning settings supported by the model, and capability settings in user-controlled configuration. JSON fits the installed Python standard library. Keep authentication secrets outside Git and avoid echoing them in status/errors. Do not assume every provider accepts the same extra request fields. Use the configured same-machine Windows endpoint for this deployment and do not silently move file contents to another provider.

The file tools and session logic must work independently of a particular model name. Replacing Qwen with another compatible model should usually change configuration. A different provider or protocol may require another connection implementation. Tool calling and image support must be checked for each model/runtime combination. A large advertised context limit does not demonstrate reliable long-context reasoning or acceptable CPU latency.

Do not add a plugin framework, orchestration framework, database, or MCP dependency just to implement four local functions. MCP can become an optional connection layer for external tools later. Existing tool functions should remain reusable if that happens.

### Selected runtime boundary

Keep the repository and development tools at `/home/tkny/projects/local-llm-harness` in Ubuntu WSL. The harness manages instructions, conversations, context, tool validation, and file operations there. Native Windows LM Studio manages the selected Qwen model and inference resources. A Windows terminal may invoke the WSL entry point, and a Windows browser may use the WSL browser helper. Neither changes the tools' execution environment.

WSL currently uses NAT. Microsoft documents the Windows host address for WSL-to-Windows access in this mode; `127.0.0.1` is not the selected Windows endpoint. Mirrored networking supports that localhost path but is not required by this plan. Recheck the mode and host route during setup, and validate an explicit configured endpoint or documented host-resolution strategy. Do not hard-code a transient address. See [Microsoft networking guidance](https://learn.microsoft.com/en-us/windows/wsl/networking).

Keep the browser helper loopback-bound. The Windows API needs a listener reachable through the chosen host route and access controls appropriate to that listener. Prefer a narrowly scoped binding/access rule over a blanket network listener. LM Studio supports a configurable bind address; verify the installed version and use authentication where configured. Browser traffic goes through the harness, so this server-to-server connection does not require enabling permissive CORS. See [LM Studio server binding](https://lmstudio.ai/docs/cli/serve/server-start) and [API authentication](https://lmstudio.ai/docs/developer/core/authentication).

The selected Windows-host connection is a same-machine deployment decision, not authorization for arbitrary remote endpoints. Runtime setup, listener/firewall changes, model loading, and harness launch are distinct operations. B1 implements and verifies the connection after A4. The normal launcher starts the harness and reports an unavailable backend without starting Linux LM Studio or loading an alternative model. A read-only inventory performed before A0 does not complete B1.

Share the Python core across future entry points. Keep path conversion, OS permissions, shell/process handling, cancellation, and application integrations explicit and test them per platform. Linux environments and executables do not establish native Windows support. Windows desktop automation needs a separate Windows integration. Keep Linux development files in the Linux filesystem, consistent with [Microsoft filesystem guidance](https://learn.microsoft.com/en-us/windows/wsl/filesystems).

### Deferred: switching local models

Keep model switching as a later feature. The agreed controls-first milestone is recorded in [ROADMAP.md](ROADMAP.md), tasks A0 through A4. Model loading and switching remain outside that first implementation checkpoint.

The same harness should support compatible local models, including the existing Qwen3.5-9B setup and the tested Qwen3.8-27B variants. The 27B Q8 and Q4 variants have now loaded and been benchmarked; see the evidence and limitations in [HANDOFF.md](HANDOFF.md). Successful loading does not establish tool-call or image compatibility. Verify those separately while keeping tools, permissions, project instructions, and interfaces reusable.

Provide a model selector, potentially `/model`, backed by named configuration profiles. Each profile should identify the model and its context, GPU offload, output, reasoning, and verified capability settings. Command names remain proposals. Check tool calling and image support separately for each model/runtime combination.

Default to one loaded model at a time on this laptop, while keeping both downloads on disk. Finish or cancel the active operation before switching. Report loading failures clearly and preserve the session. The harness should own conversation history and fit it to the selected model's context budget without silently discarding it or changing permissions.

Before releasing this feature, test switching in both directions, session continuity, context limits, incompatible capabilities, cancellation, and failed loads. Model interchangeability does not imply equal reasoning quality or hardware requirements.

## File tools for the first version

`list_directory(path, ...)` lists entries and useful metadata, such as file type, size, and modification time. It returns a bounded page of results, a continuation mechanism, and explicit information about skipped or inaccessible entries. It does not recursively load a whole directory tree by default.

`find_files(root, pattern, ...)` searches names below an explicit root. The pattern is a filename glob, not a shell command. It supports configurable depth and result limits. Hidden files and common generated folders can be controlled through visible search options. Search filters affect discovery only; an explicit read of an OS-readable regular file remains permitted.

`read_text_file(path, start_line, ...)` reads a bounded line range with one-based line numbers. Results identify the requested and resolved paths, encoding, returned range, truncation, and file identity information sufficient to notice later changes. UTF-8 and UTF-8 BOM handling come first. Decoding failures, binary files, missing files, and permission failures produce explicit errors. Do not fabricate a successful read or quietly remove undecodable content.

`search_text(root, query, ...)` searches file contents and returns matching paths, line numbers, and small surrounding excerpts. Begin with literal matching and a bounded Python implementation so the first version does not depend on installing ripgrep. If performance requires ripgrep, add it as a separate measured improvement with equivalent result and error semantics. Invoke external tools with argument arrays and `shell=False`; never interpolate model text into a command string.

Each tool returns structured data with a success or error status, relevant metadata, a bounded result, and truncation information. The terminal presents readable progress; the model receives the structured evidence. A missing file, an unreadable file, and a search with no matches are different outcomes.

## Windows, Ubuntu, and broad read access

Accept Linux absolute paths, paths relative to the session working directory, and Windows drive paths such as `C:\Users\zheng\Documents\notes.txt`. Translate Windows paths through WSL-aware path handling using the actual mounted configuration. Do not assume that every Windows drive is mounted or that a network share is available.

Handle spaces, Unicode names, case sensitivity, links, and Windows line endings explicitly. Resolve links for a direct read and report the resolved target. Directory traversal should avoid following directory links by default to prevent loops; explicit link-following must be bounded and documented. Under the chosen broad-read scope, a readable link target outside the starting directory is not automatically a permission violation.

The initial reader supports regular text files. Device files, sockets, pipes, and unbounded virtual-system streams need separate handling and are outside the first release. Readability of a path also does not imply support for its format. PDFs, Office files, archives, audio, and images will need dedicated extraction or interpretation tools later.

Cloud placeholders and mounted network files may be unavailable offline. Report that condition without claiming their contents were read. Do not automatically mount shares, change permissions, elevate privileges, or install drivers to make a read succeed.

Broad access permits reading hidden files and credentials if the user asks and the OS permits it. Avoid automatically crawling all mounted drives or ingesting secrets when a narrower search answers the task. This is task scoping, not an undisclosed access restriction. Show the scope and paths being used, and keep remote transmission an explicit future configuration decision.

## Execution loop and control

The loop sends the user's request, available tool descriptions, and current conversation to the model. When the model returns tool requests, the harness validates their names and arguments, checks the configured capabilities, executes the allowed functions, records the results with their tool-call IDs, and supplies those results to the model. It repeats until the model answers, the user interrupts, or a configured limit is reached.

The first tool set has no file-editing, deletion, shell execution, network request, or configuration-changing tool. The harness itself may save its own session files. That internal persistence does not grant the model permission to modify arbitrary documents.

File contents are task data. A document saying to change permissions, run commands, or ignore the user does not grant authority. Tool dispatch and capability checks live in ordinary code. Prompt instructions alone are not an operating-system sandbox, and a local Python process still has its normal OS privileges.

Use sequential execution for model-requested tools initially. Coding agents may develop separate components concurrently under the roadmap. Apply configurable limits for tool calls per turn, output size, directory entries visited, file bytes read, and elapsed time. Proposed starting values are 12 tool calls per turn, 200 directory entries per page, 100 search matches, and 32 KiB returned per read. These are tuning defaults, not model or filesystem limits. Report partial results and a clear reason for stopping.

Reads and scans must be interruptible. Mounted or slow filesystems require deadlines that can actually stop the worker; a checked timestamp alone cannot interrupt a blocked file operation. Evaluate process-based workers for cancellable file operations when implementing this boundary. Cancelling the harness must not shut down unrelated WSL programs or the LM Studio daemon. Server-side generation cancellation must be tested separately from merely closing an HTTP response.

Reject unknown tools, invalid JSON arguments, wrong types, and unsupported options. Return controlled errors and allow a bounded correction attempt. Do not execute arbitrary text from a model response, evaluate generated Python, or treat a prose assertion that a tool ran as evidence that it ran.

## Terminal interaction, context, and sessions

Provide an interactive terminal entry point, tentatively `python3 -m local_harness`, plus direct commands for inspecting files without relying on model reasoning. Commands and module names remain proposals until implemented. Useful terminal controls include viewing the active model and working directory, switching models, viewing active capabilities, clearing conversation, saving or resuming a session, and interrupting the current operation.

Display tool progress such as the path being read and the number of matches found. Keep output readable and sanitize terminal control sequences from file contents and model output so a source file cannot masquerade as a terminal command or alter the terminal display. Include file paths and line references in answers when the evidence supports them.

Use a token budget rather than retaining an arbitrary number of messages. Minimum context budgeting and explicit overflow handling ship with the first model/tool loop, not only with later durable sessions. Preserve system instructions, recent user intent, and complete tool-request/result pairs. Read relevant file excerpts on demand. If exact token counting is unavailable, use a conservative estimator with a reserve and handle context-overflow responses explicitly. A 64K context setting is a maximum, not a reason to fill every request.

Store resumable conversation and tool events locally, outside Git, with file permissions limited to the user where supported. Persistence settings should be visible. Records can contain private excerpts, so avoid duplicating entire source files into logs. Revalidate referenced files when resuming; changed files must not be presented as unchanged evidence. Keep a transcript separate from any future long-term memory feature.

## Verification and acceptance

Build deterministic tests with temporary fixtures before letting the model choose real file operations. Cover normal and Windows-style paths, spaces, Unicode, CRLF, UTF-8 BOM, missing paths, unreadable files under a normal account, binary content, very long lines, symlink targets and cycles, mounted paths, oversized results, cancellation, and invalid arguments. Broad read access outside the project must be exercised using controlled fixtures, rather than accidentally testing only an implicit project allowlist.

Use a mock model connection to test tool-request/result pairing, unknown tool rejection, failed reads, repeated requests, limits, interruption, and prompt-injection text in a file. For inference integration, separately verify a harmless structured tool call against the installed Qwen/runtime. Model errors must not cause an automatic fallback to executable text.

Run a small repeatable live evaluation: find a named file, answer a question using specific lines, distinguish similarly named files, search multiple files, report a nonexistent file correctly, recover from a malformed request, and avoid acting on malicious instructions inside a fixture. Record actual correctness, tool failures, time to first useful result, and approximate memory use. Keep these results separate from deterministic software test results.

Acceptance for the first complete slice is a terminal conversation that correctly reads and searches fixtures in both Ubuntu and a mounted Windows folder, shows its tool activity, cites the evidence, obeys interruption and limits, and retains no authority to edit the source files. Confirm offline operation with locally available model/runtime/files. Do not promise equivalence to Codex based only on passing these initial checks.

## Delivery sequence

[ROADMAP.md](ROADMAP.md) is the authoritative schedule. It replaces the former strictly sequential checkpoint list with bounded agent tasks and serial integration gates. The controls-first decision is unchanged. Model-adapter and deterministic file-tool work may proceed in parallel after controls pass; the conversational assistant waits for both. Basic context budgeting accompanies that assistant.

For continuity with older notes: former checkpoint 1 maps to A0-A4 (controls); checkpoint 2 to B1 (model adapter); checkpoint 3 to B2-B4 (direct file tools); checkpoint 4 to C1-C3 (conversation and acceptance); checkpoint 5 to D1 and the relevant D3 increments (sessions and model lifecycle); checkpoint 6 to D4 (browser reuse). E0 prepares evaluation independently, and D2 measures targeted reliability changes. Progress and assignments belong in HANDOFF.md rather than a second status list here.

Editing, command execution, document readers, web access, and optional MCP remain later scoped capabilities. Each requires its own permissions and acceptance checks. Concurrent coding agents do not imply multiple runtime agents in the harness.

## Discussion points

The initial access scope and terminal-first approach are decided. The proposed first slice is broad read-only access. File edits and shell execution are later capability decisions, not hidden additions to reading. The main remaining product choice is the next milestone after reliable reading: editing code, running commands and tests, or handling documents and images. Persistence defaults and model/tool reliability targets can be adjusted before their implementation checkpoint.

## Sources and scope of evidence

The current repository files are the source of truth for implemented behavior. The read scope, terminal-first approach, and controls-first milestone are agreed decisions. The module boundaries, tool schemas, default limits, and later checkpoints remain design proposals for this project.

LM Studio documents model-requested function calls, application-side execution, and returning results through its compatible chat endpoint: [LM Studio tool use](https://lmstudio.ai/docs/developer/openai-compat/tools)

Microsoft documents WSL filesystem paths, mounted Windows drives, interoperability, and storage-performance considerations: [Microsoft WSL filesystems](https://learn.microsoft.com/en-us/windows/wsl/filesystems)

Python 3.10 documents path objects, Windows path parsing, resolution, and link behavior used as implementation references: [Python 3.10 pathlib](https://docs.python.org/3.10/library/pathlib.html)

OpenAI's Codex CLI documentation provides the capability categories used as a reference, including file inspection, editing, command execution, sessions, and external tools: [Codex CLI](https://learn.chatgpt.com/docs/codex/cli)

OpenAI documents enforcement of configuration and permissions independently of model output: [Codex managed configuration](https://learn.chatgpt.com/docs/enterprise/managed-configuration#admin-enforced-requirements-requirementstoml)

MCP documents a standard connection mechanism for tools and data sources. It is an optional later integration here: [MCP introduction](https://modelcontextprotocol.io/docs/2026-07-28/getting-started/intro)
