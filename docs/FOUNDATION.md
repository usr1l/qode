# Diagnostics, evaluation and context controls

These controls extend DeepSeek 0.2.1-rc.5. DeepSeek still owns execution,
permissions, history, compaction and cancellation. Reasoning controls remain the
existing per-chat `/effort` and Chat settings implementation.

## Everyday measurements

Terminal Details (F2) includes the latest turn's numerical diagnostics.
`/diagnostics` displays them directly; `/export-diagnostics FILE` creates an
explicit private JSON export and refuses to replace an existing file. The
authenticated web conversation opens **Performance details** from the task
progress row. The dialog polls for diagnostics while open and offers a JSON
export. Ordinary collection keeps a bounded set of readings in process memory.

The shared snapshot schema is `qode.diagnostics`, version 1. Python consumers use
`local_harness.diagnostics.validate_snapshot`, `format_diagnostics` and
`export_snapshot`. The native `qodeDiagnostics` service supplies the same
snapshot, and authenticated GET `/api/qode/diagnostics?session_id=ID` exposes it
for an open conversation. Earlier process lifetimes cannot be reconstructed
from these in-memory measurements.

Duration begins at native turn/start. First visible output means the native
observer's first assistant text delta; terminal/browser paint is not measured.
Model, tool, approval and compaction busy intervals retain overlap. Provider
token/cache values remain unknown when absent. Private per-request identities
join relay and native observations explicitly; arrival order is never used.
Metadata is stripped before upstream dispatch. These timings do not establish
backend prefill or decode time. Dropped counters and partial coverage stay visible.

## Explicit capability evaluation

```bash
qode harness evaluate --suite core --surface terminal
qode harness evaluate --suite extended --surface terminal --execute-live --max-case-requests 32 --output report.json
```

Without `--execute-live`, the command lists cases and prerequisites, without
probing models, writing state or generating requests. Existing `qode harness
verify` remains the short probe. Execution uses the already loaded model,
serializes evaluator suites and retains the real model coordinator and uncertain
reservations. It never loads a model or changes a profile. Diagnostic workspaces,
sidecars and native histories stay separate under the owned evaluation directory.

An explicit `--max-case-requests N` (1 through 256) caps admitted relay request
attempts across all turns and manual or automatic compaction within each case.
The cap blocks the next request before upstream forwarding or reservation
creation and records exhaustion as a completion failure. Failed protocols,
unconfirmed outcomes and missing diagnostics remain infrastructure failures.
Without the option, execution retains its existing request policy. Cancellation
stops the suite and checkpoints collected observations, including interruptions
during identity verification. Required compaction and its final query must finish
before the retention workflow can count as completed.

Core cases cover instructions, strict JSON/extraction, arithmetic, two-file
evidence/citations, scoped edits with real tests, recovery from a tool error, and
multi-turn corrections. Extended cases add interruption/resume and retention
across actual native compaction. Images are explicitly untested while the terminal
has no attachment path, including when a model declares vision support.

Reports use `qode.capability-report`, version 1, and record the model key/instance,
runtime/patch/lock identity, effective profile and actual SDK load settings.
Correctness, formatting, permissions, completion and infrastructure are separate.
Grader suite 4 accepts strict JSON or one entire JSON fence for semantic checking,
and bounded unambiguous integer forms for arithmetic. Duplicate/nonfinite JSON
values, wrong types, and ambiguous or conflicting integer claims fail semantic
checking. Exact formatting remains a separate requirement; every dimension must
pass for the overall case to pass. Extractor and coverage details remain explicit.
Fixture values remain canonical; equivalent natural-language labels require
separate review and retain their original automated result.
Earlier reports retain their original grader version and results. A derived
regrade identifies its source report and preserves the original trial timestamp.
The post-compaction question names the required fields without restating their
answers, including test status and pending authorization.
The scoped-edit grader recognizes the pinned native bash renderer's omitted
exit-zero marker only for an exact observed foreground test call, matching unique
call identity and completed result without failure/background markers. It records
the parsed-render basis; headless events do not expose a structured exit code.
Independent frozen tests remain required. Original reports retain their versions.
Independent edit grading checks scope and frozen tests inside Linux bwrap with
network isolation and resource limits. Missing grading infrastructure produces
an infrastructure failure. Manual compaction's requests and diagnostics count too.
Private case artifacts remain available for inspection; raw answer text is not
copied into the report. Finite cases cannot establish general model capability.

`local_harness.capability_reports` owns report validation, explicit reads,
identity comparison and evidence freshness. A report never grants permissions.
See [skill preflight](SKILL_PREFLIGHT.md) for its consumer and coverage limits.

## Explicit capacity evaluation

```bash
qode harness capacity --context-tokens 131072 --concurrency 2
qode harness capacity --context-tokens 131072 --concurrency 2 --workload near-full --reasoning-effort off --execute-live --backend-evidence backend.json --output capacity.json
```

Planning accesses no model or state. Live execution requires an already loaded
matching allocation, exact SDK instance/settings checks and available memory
above 2 GiB RAM and 512 MiB GPU floors. Requests within a cell run concurrently
through separate coordinated relays; evaluator suites remain mutually exclusive.
There is no model loading, profile saving, generation deadline or prediction retry.
Unknown outcomes retain normal reservations and stop further workloads.

Workloads are `short`, `sustained`, `asymmetric`, `near-full` and `all`. Distinct
seeded archives test corrected facts, independent beginning/middle/end markers,
source citations, test state, authorization constraints and cross-request leakage.
Sustained output additionally requires a complete ordered integer sequence.
Fixture version 2 explicitly specifies the citation string format. Strict
correctness, JSON formatting, completion, accounting, isolation, resources and
backend overlap remain separate checks. Permissions and native-agent task
quality are untested by this raw backend evaluator.

Reports use `qode.capacity-report`, version 1, with the reader/validator in
`local_harness.capacity_records`. Private request artifacts and case checkpoints
retain hashes and bounded numerical observations. Output paths must be new.
The default 0.90 fill fraction can be explicitly increased through 0.98; actual
final provider prompt usage must meet the chosen fraction of context minus output
reservation. Tokenizer/template preparation remains estimated until that usage
validates the tested length. Missing usage cannot establish full occupancy.

`--reasoning-effort` accepts existing reasoning choices only when advertised by
the actual loaded descriptor. The runner reuses the shared wire translation and
revalidates before forwarding. Omission sends no override and labels the
effective provider default unknown. Reasoning and final answers share the output
reservation; exhausting it fails completion even when transport finishes cleanly.

Backend evidence uses `qode.capacity-backend-evidence`, version 1. Verification
requires either explicit per-request processing identity or a complete
instance-scoped occupied-slot trace, exact instance reference, idle boundaries,
no external activity/reservations and positive requested overlap. Client timing,
queue counts and configured slots cannot substitute for it. Instance-scoped
evidence establishes aggregate occupancy; it leaves per-request backend phases
uncorrelated. Keep backend clocks separate from client monotonic timing.

## Context and tool groups

`/context` shows the native estimate, logical and loaded limits, reserved output,
trigger, retained-history allowance and summary maximum. Native web commands use
the same service. `/compact` exposes the existing native manual command to the
terminal at an idle boundary. It may generate a summary. Cancellation and failure
preserve native durable progress and writer ownership; no automatic retry or
generation timeout was added.
Configured prediction limits do not establish active or queued request counts.
Context and Chat settings display those limits separately and leave full context
per simultaneous chat unverified until a suitable capacity trial establishes it.
Ordinary diagnostic model intervals may include server waiting and processing;
their separate durations are unavailable without explicit backend observations.

The current policy is unchanged: an approximately 80% trigger, reserved response
and headroom, roughly 16% recent-history allowance, and summary output capped at
2048 tokens. Context lifecycle observations include before/after estimates,
failure/cancellation and durable progress. Backend tokenizer/template accounting
has not been validated for production admission; counts remain explicitly
estimated. Experimental wire-counting fixtures were not promoted to defaults.

Native summary generation has its own request options. The current compaction
path does not apply the main chat request's reasoning override or budget to
that auxiliary request. A chat set to Off therefore does not establish summary
Off. Observe the actual summary payload and reported usage when testing retention;
the summary's output allowance remains shared with any provider reasoning.

`/tools-reset` explicitly deactivates discovered groups at an idle boundary,
preserving discovery and explicit task catalogs. Active/unfinished turns, queued
work and pending tool calls block changes. Automatic expiry remains disabled.

## Adoption and evidence

The version-guarded private adapter composes reasoning and diagnostics payload
hooks and recognizes the exact previous reviewed reasoning hook. Unknown hooks
fail closed. Explicit `qode harness configure` prepares the updated private
runtime. Save drafts before restarting interfaces when idle to adopt new code.
The release verification uses an isolated runtime; it does not patch or restart
the user's installation or running interfaces.

Controlled native tests exercise both compositions, real Chrome, approvals,
interruption/resume, explicit exports, scoped skill inspection without generation,
and repeated pressure compaction at 8K, 128K and 256K. Controlled summaries test
lifecycle and retention plumbing. They do not establish live model recall quality,
full-window inference reliability, concurrency speed or backend timing.
