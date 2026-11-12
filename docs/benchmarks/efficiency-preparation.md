# Preparation experiments

E13 first candidate removes unnecessary imports from the native chat-settings
helper. `thread_settings._identifier` previously imported `deepseek_launch` only
for session identity validation. That loaded launch, HTTP relay, model catalog
and terminal setup dependencies on every initialize/read/save subprocess. The
unchanged validator now lives in `session_identity`; launch retains its existing
imported identifier, and conversation-history inspection shares the same helper.
No settings read, revision check, validation condition or model admission changed.

Six baseline native turns each spawned initialize and read helpers. Temporary
profiling measured roughly 82 to 106 ms per helper under shared host load; the
complete fake-provider turns took 2.13 to 2.31 seconds. Executable version probes
cost 73 to 89 ms, Node validation 20 to 31 ms, and runtime patch verification
approximately 1 to 2 ms. These stages have different purposes; preserving fresh
runtime and model checks takes precedence over caching them blindly.

Isolated helper runs (21 baseline, then 21 candidate) measured median 60.54 versus
51.63 ms. A separate counterbalanced set of 20 pairs measured median 69.26 versus
61.46 ms, with 18 of 20 pairs faster and median paired saving 7.77 ms (range
-4.21 to 36.22 ms). Import tracing directly attributed 6.245 ms to the removed launch
dependency graph in one baseline sample. This is a small preparation improvement,
not an inference-speed claim. Payloads and the two-helper sequence are unchanged.

Checks passed: 21 deterministic settings/history/launch checks, five native
settings/history checks plus their policy check (including independent chats, changed context, automatic
and manual compaction, oversized-input denial), and the actual Standard web
integration covering settings, model selection, tools and graceful shutdown.
The initial focused invocation also reported one expected native-history skip;
the subsequent opt-in invocation ran that check successfully.

Private synthetic evidence lives in `~/outputs/qode-response-efficiency/`:
`preparation-baseline.json`, `settings-helper-baseline.json`,
`settings-helper-candidate.json`, `settings-helper-paired.json`,
`settings-import-baseline.log`, `settings-import-candidate.log` and
`e13-web-check.log`. Baseline repository revision was `d266625`; the candidate
changes only the shared validator's dependency location. No GPU or live model
request, user configuration edit or existing-interface restart was performed.

## E12: native process retention rejected

The production candidate was removed before commit. It reduced controlled
follow-up preparation time but failed the saved-session/global-model-switch gate.
The existing one-shot terminal driver remains unchanged. No native runtime patch,
new fallback startup path or historical rewrite was introduced to force adoption.

The pinned DeepSeek 0.2.1-rc.5 headless driver exits after one task. Its SDK JSON-RPC
server supports repeated prompts but lacks prompt cancellation and per-session
close. Its ACP adapter supports both operations. The prototype used the existing
headless composition with its one-shot driver/startup disabled and native ACP
plugins inserted. It retained one native process, with the existing inherited
approval socket, session history and native agent loop.

Three counterbalanced pairs each ran 20 controlled turns in each mode, totaling
120 successful turns. Each pair used the same private workspace and fake provider.
All 60 pairs of provider request bodies compared equal after JSON parsing,
including messages, model, sampling settings and tool schemas. Baseline follow-up
medians were 2340.81, 2557.17 and 2573.50 ms; prototype medians were 139.68, 170.87
and 169.88 ms. Prototype first-turn startup remained 2000.16, 2517.81 and 2612.95 ms.
Complete 20-turn conversations including cleanup took 46.00, 49.84 and 50.11 seconds
with one-shot launches versus 4.74, 5.90 and 6.02 seconds with retention. Prototype
cleanup took 89.13, 133.31 and 132.62 ms. The retained process used 224.6 to 239.0 MiB
RSS. These are preparation measurements with scripted responses, not real-model
inference gains or evidence of general model quality.

The prototype passed 20 follow-ups on one PID, immediate model/settings changes
within that owner, rejected and one-time approvals, unchanged permission scope,
cancellation with host-observed tool descendant cleanup, subsequent follow-up,
writer release, and refusal to adopt web or other-workspace sessions. Actual
terminal handlers exercised /permissions, /settings, /new and /resume; /compact
remained unsupported. A real PTY verified live text and that a typed draft stayed
unsubmitted until Enter. Actual Standard web completed a separate conversation
while the terminal owner remained idle; a terminal follow-up retained its own
history. Both runtimes and the private browser closed.

Broader native capability tests then exposed two failures:

- After closing an owner, switching the global model and resuming its old chat,
  ACP returned `Internal error` before any new provider request. The ACP resume
  factory restores the logged model, then resolves configuration options against
  the current catalog. The old loaded-instance ID no longer exists. By contrast,
  the existing headless driver installs the current deployment selection.
- A native retrieval guard ended a turn correctly, but ACP represented the failure
  as a JSON-RPC error. The prototype raised a transport exception instead of
  returning the established task-failure exit code. No hidden generation retry ran.

An independent code review also found two unresolved pipe-draining risks: upload
backpressure did not poll output/control, and graceful shutdown waited without
actively draining output. Timeouts bounded both operations, but that does not
establish acceptable behavior. These findings reinforce rejection; they were not
worked around after the model-resume gate failed.

Inspected primary source is the installed `@deepseek-ai` distribution pinned to
0.2.1-rc.5, from the package's declared repository
[deepseek-ai/deepseek-harness](https://github.com/deepseek-ai/deepseek-harness).
Within `dsh-acp/lib/index.js`, `selectionFor` (line 657) restores the request-header
route; `AcpSession.resume` (line 712) passes that route to `AcpModelControl`;
`state` (line 418) rethrows its first model-resolution failure; and
`resumeSession` (line 1250) resolves `configOptions` before returning. Its public
resume accepts session ID, workspace and MCP servers; it offers no model override
before this resolution. In `dsh-headless/lib/index.js`, `run` (line 294) instead
uses `agentDefaultModel.currentSelection()` and installs it during creation/resume.
Recheck these files and exact version before reconsidering retention. A supported
resume-selection hook plus the same behavior gates is required.

The first browser coexistence attempts exposed fixture assumptions: the preview
dialog can arrive after a fixed delay, and existing terminal history can select
the workspace automatically. An initial descendant check confused sandbox PID 2
with host PID 2; the corrected check observed host process ancestry. The private
archive retains these failures alongside passing checks.

Evidence under `~/outputs/qode-response-efficiency/`: `e12-paired.json`,
`e12-paired-first.log`, `e12-native-first.log`, `e12-lifecycle-first.log`,
`e12-commands-first.log`, `e12-pty-first.log`, `e12-cancel-process-check.log`,
`e12-cancel-process-recheck.log`, `e12-coexistence-{first,second,third,fourth}.log`,
`e12-coexistence.json`, `e12-offline-final.log`, `e12-native-final.log`, and the
failing `e12-native-capabilities.log`. `e12-rejected-prototype/manifest.json`
identifies the base revision and archived files; `tracked.patch` and the archived
new modules preserve the rejected implementation and portable native regression
fixtures for an explicit future investigation. They are not installed or enabled.
Baseline was `25f8fe1`. No live LM Studio request, model/configuration mutation or
existing-interface restart was performed.
