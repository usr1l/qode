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

## Discoverable PTC candidate

The separate E18 candidate enables `ptcLazyDiscovery: true` on the existing
`qode-tool-discovery` insertion. The default remains unchanged. It reuses the
native SDK renderer and the existing durable tool-selection projection. The
initial SDK contains ordinary read/search capabilities and `tools.search_tools`
plus `tools.load_tools`. Loading a group adds its SDK bindings and corresponding
instructions to the following request. Returning from the discovery program is
required before using those bindings.

The candidate uses a native monotonic tool guard for the current agent's admitted
catalog. It does not install an inherited capability restriction, which could
otherwise remove tools from a child agent. It keeps the native registry and
permission checks intact. Eager selection restores the full native SDK; custom
presets and subagent compositions remain unchanged.

Controlled native checks on 2026-11-06 passed for terminal and Standard web:
initially hidden write, denied same-program write after discovery, successful
write on the next request, matching deferred job instructions, native read-only
approval rejection, selection persistence after resume and a model identifier
change, new-chat isolation, and eager reset. The default PTC transport and normal
Standard discovery regression checks also passed. Pure checks verify that the
renderer does not mutate the native catalog and an agent without the candidate
catalog retains its existing admission behavior.

An earlier implementation used inherited `restrict` and failed the web discovery
fixture. The current candidate renders a scoped SDK view and uses a guard scoped
to the exact agent. Both interface fixtures passed after that change. All tests
used private state and scripted providers; no real-model quality or latency gain
is established. The candidate remains opt-in pending complete real-model tasks.

A review tightened mode detection to native `tools.modeFor(agent) === 'ptc'`.
A composition-provided wire tool called `run_code` now retains its complete
baseline payload with the opt-in flag enabled. Native tool registration reserves
that name, so the regression supplies the custom tool through assembly, as a
custom dispatcher would. Both that regression and native PTC discovery passed.
Full-SDK restoration only runs after this candidate owned a registration.
