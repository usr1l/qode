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
per block. No real-model E18 result exists yet.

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
