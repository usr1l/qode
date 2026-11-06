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
