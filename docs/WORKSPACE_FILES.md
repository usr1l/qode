# Workspace reading, search and OCR

Qode uses pinned Codex 0.163.0 for the agent loop, tool orchestration, conversation
history, compaction, resume and interruption. This feature adds one owned MCP
server, application controls, parser workers and prediction-only OCR. It does not
fork Codex or introduce another conversation store.

## User controls and state

Workspace appears in the composer menu, `/workspace`, Thread settings and the
folder chip above the composer. The in-app picker lists Ubuntu and mounted
Windows locations, accepts pasted paths, and provides breadcrumbs and directory
navigation. Selecting a directory validates access without reading its files.
Controls lock during active chat, model operations, preview or OCR work.

One binding per native conversation and the last selected folder are saved
atomically in `state_dir/task-workspaces.json` with mode 0600. Existing chats
without bindings show Choose workspace. New chats inherit the last selection.
The binding is attached when Codex returns the new native thread ID, before
submitting its first turn. A failed save preserves the previous binding and
does not submit that turn. Native conversation cwd remains `state_dir/workspace`.
Browser drafts and attachments retain their existing ownership and behavior.
Picker, save and preview responses carry request identities; stale navigation
responses cannot replace newer state.

Absolute paths may name any mounted regular file readable by the OS account.
Relative paths and omitted search roots require a selected workspace.
`C:\Users\...` maps to `/mnt/c/Users/...`; this distribution's
`\\wsl.localhost\Ubuntu\...` and `\\wsl$\Ubuntu\...` map to Ubuntu.
Other UNC locations must first be mounted. Symlinks resolve to actual paths;
directory traversal deduplicates inode identities and stops cycles.

## Read-only tools and coverage

`local_harness/file_mcp.py` exposes exactly:

- `find_files`: recursive filename discovery without content reads or OCR.
- `read_file`: bounded extraction, with automatic OCR for image-only pages.
- `search_files`: literal text search, optional case sensitivity and filename glob.
- `collect_file_result`: collect a pending handle owned by the current turn.

No shell, mutations, document code, macros, formula evaluation, arbitrary MCP
configuration, external document links or model network tools are enabled.
All permission presets retain the approved broad read scope. Codex's sandbox
preset applies to native capabilities; this owned read service separately
implements that read policy. It does not claim OS sandbox isolation.

Text/code uses UTF-8, UTF-8 BOM or BOM-marked UTF-16, with line locators. PDF
native text uses page locators. DOCX body, headers, footers, footnotes, endnotes
and tables use part/paragraph or table/row/cell locators; nested table text is
included in its owning outer cell. Block content controls retain their contained
paragraphs and tables. XLSX uses sheet/cell locators. Formula text
is labeled as unevaluated. Embedded Office images remain unsearched.

PNG, JPEG, WebP and image-only PDF pages use the frozen selected model for OCR.
Mixed PDF pages retain native text and offer OCR this page. Cached OCR on mixed
pages is also searchable. Recursive searches never start inference; uncached
scans and unsearched visual content appear separately from failures and matches.
Explicit reads and explicit-document searches may start OCR. Folder browsing,
native history display and source previews never start inference or follow links.

Legacy Office, macro-enabled Office and encrypted documents are unsupported.
Malformed files, invalid XML entities, binaries and excessive ZIP expansion
produce explicit failures. ZIP guards allow at most 10,000 entries, 128 MiB
expanded total, 32 MiB per member and a 1000:1 expansion ratio.

Expand read/search activity to inspect full paths, locators, extraction methods,
coverage, truncation, cache failures and continuations. Source buttons open
native text or a rendered page without OCR. Word and Excel previews start at the
requested part/paragraph/table or sheet/cell location; missing locations report
an explicit failure. The explicit OCR page button starts
an asynchronous prediction-only job, preserves the composer draft and supports
Stop. That direct transcription lives in the OCR cache and current activity;
it does not synthesize a parallel chat transcript. Native tool activity restores
from Codex history when reopening a conversation.

## Limits and continuation

Document bytes, including fingerprinting, are read in owned worker processes.
The parent opens a regular file without following a final symlink and passes its
descriptor to the worker. It checks identity before accepting results and before
cache reuse. Changed sources discard stale results.

- Input: 50 MiB per file.
- Parser: 30 seconds wall time, 30 seconds CPU, 1 GiB address space.
- Native batch: at most 20 PDF pages or 20,000 Excel cells.
- Results: at most 200 search matches and 24,000 output characters, with a
  smaller extraction budget reserving metadata space. Empty records consume
  that budget and return a continuation when the next record cannot fit.
- Traversal: 2,000 yielded files per job, 10,000 entries per directory;
  skipped entries carry an explicit location and failure.
- OCR: one page at a time, three new pages per job, ten per native turn.
- OCR output: 4,096 tokens per page. Token limits, interrupted streams and
  incomplete predictions remain labeled partial.
- Rendering: longest side 2,048 pixels, at most 20 megapixels for source images,
  at most 8 MiB of rendered PNG data.
- Jobs: at most 32 per native turn. Collection waits at most 200 ms per call.

Native extraction returns an opaque `continuation` with the next record and
offset. Search adds the file index and, when needed, record/match position
and literal-matching state so matches split across extraction batches are kept.
OCR has a separate `ocr_continuation` for pending pages or remaining cached text.
Pass the returned cursor unchanged with the same tool/path/query. Results can
be partial with no continuation when a format, access failure or incomplete OCR
prevents complete coverage. A no-match result with failures is not a complete
negative finding. Traversal is a live filesystem view; edits between separate
jobs can change ordering, so restart searches after source-tree changes.

## Inference ownership and protocol

Each native turn freezes its workspace, permission mode and selected loaded
LM Studio instance reference. Chat's provider requests verify the same loaded
reference and use its identifier. OCR uses SDK 2.0.0
`createDomainSpecificModelFromInstanceReference`, never `llm.model()` or load.
This reference API is deprecated but available in the pin; repeat the instance
replacement tests before changing SDK versions.

Chat relay requests and OCR share one inference reservation. OCR receives only
a transcription prompt and one prepared image; it receives no tools. Stop
cancels queued jobs, parser process groups and the owned SDK prediction.
No path unloads a model or stops LM Studio. Unconfirmed OCR cancellation or
prediction transport failure, including after receiving partial text,
quarantines subsequent inference until the operator verifies LM Studio is idle
and restarts Qode. Partial transcription remains available when received.

Generation has no total deadline. The MCP timeout is fixed at five seconds;
long work returns pending handles instead of extending that timeout with
progress. The loopback relay sends SSE keepalives while waiting for the inference
reservation, upstream headers and complete streamed events.

Native namespaced tools are attempted first. Only an explicit HTTP 400 rejection
of namespace support enables a per-relay fallback mapping for the four owned
`mcp__qode_files` functions. The mapping covers tool definitions, call history,
tool choice, JSON responses and complete SSE events. Native history retains
namespaced calls. The retry rechecks Stop and connection shutdown before
reconnecting and before submitting inference. Other namespaces and functions
never enter that map.

## Cache and APIs

`state_dir/ocr-cache` is private (directory 0700, files 0600), expires entries
after 30 days and evicts oldest entries above 128 MiB. Keys include resolved
source path, SHA-256 and OS identity, page, exact model reference and extraction
settings. Every reuse reopens the source and validates access/identity. Partial
cached output retains its partial flag. Cache write failures retain transcription
and report the failed save. Remove this owned directory to clear OCR retention;
it does not delete native conversation history.

All workspace APIs use the existing Host, Origin, JSON and request-size checks:

- POST `/workspace/current`: optional native `session_id`, `request_id`.
- POST `/workspace/browse`: optional `path`, `offset`, `request_id`.
- POST `/workspace/select`: `path`, optional `session_id`, `request_id`.
- POST `/workspace/preview`: absolute `path`, optional `locator` and
  expected `fingerprint`, `request_id`.
- POST `/workspace/ocr`: `path`, positive `page`, optional `session_id`,
  `request_id`; returns 202. Observe activity through `/status`, cancel with
  the existing `/cancel`.

Thread/list, thread/read and successful turn responses include workspace
metadata. The MCP bridge uses a private Unix socket, valid only for its owning
native turn; arbitrary server endpoints cannot be supplied by tool arguments.

## Verification and remaining live checks

Use the Python environment with `requirements-files.txt` installed. Deterministic
tests include mounted Windows and Ubuntu fixtures, outside-workspace reads,
Unicode, symlinks, unavailable paths, parser termination, malformed/encrypted
documents, ZIP expansion, Office locators, mixed/scanned PDFs, OCR limits, stale
cache/model identities, cache/save failures and UI request races.

Pinned-native tests use a fake local Responses provider. They exercise existing
history gaining MCP tools, real MCP calls and pending collection, forbidden
mutation attempts, namespace rejection/mapping, cancellation and transport waits.
They do not measure live Qwen OCR accuracy or establish LM Studio server-side
cancellation. Live namespace acceptance and end-to-end OCR remain unverified.
No model load/unload or shared service restart was performed for this feature.
Visual checks remain with the user. The broader README revision stays deferred.

Primary protocol references:
[Codex MCP configuration](https://learn.chatgpt.com/docs/extend/mcp),
[LM Studio image input](https://lmstudio.ai/docs/typescript/llm-prediction/image-input),
[prediction cancellation](https://lmstudio.ai/docs/typescript/llm-prediction/cancelling-predictions).
The checked-in pins and installed SDK declarations govern version-specific use.
