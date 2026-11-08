# Native clock verification, 2026-11-08

Qode now mounts DeepSeek Harness 0.2.1-rc.5's native time-context plugin in both
launch compositions. A local-provider-scoped patch refreshes the first step of
every turn, includes the computed weekday and explicitly uses the system zone
when no browser zone exists. Native browser-zone selection, history, permissions,
cancellation and later-step refresh behavior remain in place. Duplicate native
clock instances produce one reading. Runtime revisions: `59d21e7`, then `539cd3f`.

## Original failure

The reported date question followed a large NBA lookup in a terminal chat.
Its native request contained no time snapshot. The headless base omitted the
plugin; the available discovery tool was never called. The six exposed tools
were `read`, `skill`, `web_fetch`, `web_search`, `load_tools` and `search_tools`.
Native Bash was deferred. The request made zero tool calls and received zero
permission denials. The session used workspace-write with ask approval policy.

Native elapsed time was 160.146 seconds. Matching LM Studio logs attribute
93.573 seconds to evaluating all 13,447 input tokens and 66.047 seconds to
generating 431 output tokens. Native output spans were 45.793 seconds of
reasoning and 19.646 seconds of visible text; the first visible text arrived
140.353 seconds after submission. These spans overlap the backend generation
interval and must not be added to it. The model incorrectly claimed it could
not access current time. The trace establishes that no clock/tool was used;
it does not establish why the model chose that response.

## Live quality checks

Each case submitted `what's todays date?`, then resumed the same private chat
with `What's the current local time and time zone?`. No operator assistance or
automatic generation retry was used. Tests used the already-loaded Qwen3.5-9B
Q6_K model: physical context 131,072, GPU ratio 0.3, eight slots, unified Q8 GPU
KV cache, zero checkpoints, flash attention, evaluation/physical batch 512/128.
Resource stops were set at 3.5 GiB free RAM and 0.5 GiB free VRAM; none triggered.
The single model instance and all loaded/saved settings remained unchanged.

All attempts are in [time-context.csv](time-context.csv). `terminal-a` at
`59d21e7` supplied the date but not a computed weekday. Its first answer added
Monday for Sunday, November 8. The initial grader checked date/time/zone and
missed this. Independent review rejected the candidate and expanded checks to
include any weekday and AM/PM claims, plus refusals. Original evidence and grade
remain preserved; the CSV reports the reviewed failure. The time follow-up passed.

At `539cd3f`, `terminal-b` and Standard `web-a` passed all four date/time turns
under the expanded checks, with zero tool calls. Terminal submit-to-cleanup
times were 26.909 and 31.088 seconds. Web Enter-to-completion times were 28.102
and 34.917 seconds; completion polling can add approximately 200 ms. Browser
server lifetime is not prompt latency. Clock samples use America/New_York.
Answers were checked against the reading supplied at preparation time, rather
than requiring the displayed time to advance during generation.

These are fresh small chats with roughly 1.4K to 2.2K input tokens, so they are
not a matched speed comparison with the original 13.4K-history failure.
This fix verifies clock availability and sampled answer correctness. It does
not establish reliable cache reuse or guarantee that the model never invents
another temporal claim. No cache settings were changed.

## Controlled coverage and state

The default suite discovered 397 tests: 341 passed and 56 expected opt-in skips.
Compilation, model-service behavior, shell syntax and whitespace checks passed.
The focused installed-runtime batch passed 29 of 30 tests initially. Its browser
fixture assumed the last user-role message was the test prompt; native clock
snapshots also use that role. After fixing fixture prompt selection, the affected
browser test passed. Final clock and runtime-patch checks passed all 11 tests.
These counts overlap and must not be added into one distinct-test count.

Real native plugin tests cover quick follow-ups, midnight, DST, computed weekday,
browser and system zones, mixed/malformed zones, rejected/cancelled pre-steps,
duplicate instances, spoofed user text, later-step cooldown, preserved history,
provider/launch-flag scope and private patch guards. Actual terminal fresh/resume
and an isolated web browser with Asia/Tokyo timezone passed using fake providers.
Real inference covered terminal and Standard web; other presets were not separately
live-tested. Earlier shared permission, tool, cancellation and resume checks used
controlled providers and must not be described as real inference.

Final checks found an idle model, zero queued requests/reservations, identical
loaded instance/settings and unchanged saved configuration bytes. User interfaces
and drafts were preserved. Existing terminal and managed web processes require
a restart after saving drafts to adopt the new launch composition and flag.

Private evidence root: `~/outputs/qode-time-context-2026-11-08/`. It contains
`terminal-a/review.json`, the expanded audit, per-case request/backend summaries,
native histories, grader results, controlled-test logs and `final-live-state.json`.
The original content-free failure summary is under
`~/outputs/qode-latency-2026-11-08/date-request/summary.json`. Raw prompts beyond
the two public fixture questions, private identifiers and model reasoning are
not published here.
