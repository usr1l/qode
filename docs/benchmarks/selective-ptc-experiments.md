# Selective PTC mechanism experiment

The pinned native tool service supports a scoped `presentAs('ptc')` declaration
and `restrict({allow: [...]})` mask. It builds the generated SDK from the remaining
visible capabilities, then exposes the same `run_code` wire schema. The native
executor enforces the restriction as well as the SDK presentation. This avoids
copying the generated SDK or introducing another execution loop.

`tests/test_selective_ptc.py` applies those APIs in a trusted test-only overlay
with a controlled provider and private workspace. It compares the ordinary full
PTC catalog with a read-only selection, verifies a permitted native read, and
verifies that an omitted write binding cannot create a file. Both checks passed
on 2026-11-06. The first dispatch trial used an incorrect fixture argument (`path`
instead of native `file_path`) and failed argument validation; the corrected
affected check passed. No real inference or native web browser test ran.

The selected request has fewer message characters while both requests expose
one direct schema. That establishes the mechanism, not model task quality or
latency. General tool guidance still names omitted capabilities. The experiment
does not change production composition, user settings, or permissions.

A usable candidate needs either explicit user-selected task scope or native
discovery that can expand capabilities in a later request. It must also defer
instructions for omitted tools, preserve existing approval and cancellation
behavior, and pass complete tasks in terminal and Standard web compositions.
Replacing full PTC with an automatically restricted read-only catalog would
remove capabilities and does not satisfy the experiment's acceptance gate.

## Prepared complete-task comparison, 2026-11-07

The isolated 0fca812/e164a67 candidate can expose a lazy SDK that expands through
native discovery. It remains unmerged. The private E18 runner compares direct,
full PTC and selective PTC on aggregation and read/edit/test fixtures, rotating
the three variants over three repetitions. Original graders require all input
reads, exact aggregate fields, preserved files, hidden repair assertions and an
actual requested Python test execution. Logical context is 16384, output limit
2048, temperature 0.1 and default reasoning. Loaded physical settings are pinned
per block. No real-model result existed at this preparation checkpoint.

Before its first live run, scoped-v3 adds identical explicit fixture restrictions
to all three arms. A private native guard reuses the E24 path/symlink checks,
permits only calc.py edits and the exact requested test command, and records
denied attempts as scope failures without changing original quality grades.
For PTC it also rejects ordinary host-module/global use in program source. This
source check is not a general hostile-JavaScript security boundary. Native
permissions and process sandbox still apply; the runner is private verification,
not a production permission change.

Five controlled tests passed in 14.213 seconds: direct and nested PTC outside
reads were denied before the marker reached the provider, a PTC host import was
denied before execution, and native parallel reads and the requested Python test
still executed. Actual providers were simulated. A completed selective candidate
that fails its original quality or explicit scope contract stops later arms;
there is no generation deadline or automatic retry. Preserve all attempted arms.
Evidence and source hashes: e18/controlled-scope-v3.log and scoped-v3-contract.json
under the private efficiency evidence root. The earlier runner is archived as
live-before-scope-v3.py. Complete live latency/quality, Standard-web composition
and lifecycle gates remain required before acceptance.

## Live screening decision, 2026-11-07

Reject selective PTC adoption. On the same Q6 model with physical context 32768,
GPU ratio 0.4, one checkpoint, eight slots, unified Q8 KV and batches 512/128,
neither PTC arm completed the aggregation fixture before an observed failure loop
was stopped by the owner. These are incomplete attempts, not latency samples.
No generation deadline or automatic retry was used.

The ordinary direct control completed in 188.639 seconds and read all three
inputs without modifying files. It failed the original grade: extra prose
violated the format contract, and it omitted active record B, returning quantity
15 and total 970 instead of 17 and 1570. Its result does not provide a passing
latency baseline.

The full PTC attempt was interrupted at 258.766 seconds after repeated Python
imports were rejected by the explicit JavaScript fixture scope. A later native
read reported `read aborted`; this is distinct from a path-scope denial. The
separate selective attempt was interrupted at 259.163 seconds after two denied
imports and further invalid Python or mixed-language programs. Neither read all
inputs or returned a complete answer. Both workers exited 130. Do not attribute
missing final answers to arithmetic accuracy or report partial durations as
completed-task times.

The selective screen was explicitly declared after stopping the full controller.
Its CLI variant selection changed only which arm ran; the fixture, grader and
scope remained unchanged. Later repair/repetition/web acceptance gates were not
run because this candidate had no passing task result. This rejects the tested
candidate; it does not establish that every PTC design is unsuitable.

Both cleanups confirmed the exact loaded instance idle, zero queued predictions,
zero reservations and unchanged saved configuration bytes. Final available host
RAM was 5.272 GiB. Private evidence: e18/scoped32k-gpu04-a,
e18/selective32k-gpu04-a and selective-after-control-stop-plan.json. Isolated
candidate commits 0fca812/e164a67 remain preserved and unmerged.
