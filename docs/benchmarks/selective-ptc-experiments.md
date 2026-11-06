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
