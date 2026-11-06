# Tool preview experiments

`tests/measure_spill_previews.mjs` exercises the installed native spill policy
without an agent, provider, browser, user history, or model. Supply the pinned
runtime package path on stdin:

```json
{"runtimePackage":"/path/to/@deepseek-ai/dsh/package.json","budgets":[1024,2048,4096]}
```

The fixture uses ten synthetic large tool results. It places decisive errors,
citations, corrections and ordinary facts near the beginning, middle and end;
one combined case has evidence in all three positions. The real native
`tools/post-execute` hook saves the original formatted result into a private
in-memory test store and retains the head and tail with its normal locator.
Assertions check exact full-output preservation, source/call ownership, immutable
canonical values, preview budgets, and the native `read` exclusion.

On 2026-11-06, all three budgets retained eight of twelve evidence items inline.
All four middle items were omitted, including the correction in the combined
case. All twelve remained available in the exact full stored result. Increasing
the preview budget from 1K to 4K did not reach the middle of these roughly
39 KB outputs. The measured budgets use native token estimates and do not
establish actual model input tokens or answer quality.

This is the baseline for a structural-preview experiment, not an enabled
replacement. A candidate must retain the original saved result and its locator,
preserve native read pagination and permissions, price its own notice/line
framing, and demonstrate evidence recovery on complete tasks. Error/citation
line selection alone cannot guarantee retention of an unlabelled middle fact.
Live comparison must count extra read calls as well as prompt size and latency.

## Optional additive candidate

The reversible candidate accepts `structuralPreviewTokens` in the trusted
`qode-retrieval-policy` launch configuration. It defaults to zero. A value of
512 adds at most 512 native-estimated tokens after the unchanged 2,048-token
native preview. Preserve the entry's existing `runtimePackage` when editing a
test overlay; native configuration patches replace that config object.

The candidate keeps every byte of the native preview, its original full-result
locator, the private saved result, and canonical tool values. It adds complete
source-numbered lines selected from errors, citations, corrections, and fixed
middle windows. It does not summarize or remove previously visible evidence.
The source scan is bounded to 4 MiB and 10,000 lines; unsupported content keeps
native behavior. Failed spilling, denied operations, reads owned by native
pagination, and presentation failures keep the native result. Model text cannot
activate the candidate or spoof a successful spill through a printed notice.

The same ten controlled outputs retained all twelve evidence items with the
512-token supplement at each baseline budget, including all four middle items.
At the production-sized 2K baseline, summed estimated preview tokens increased
from 20,359 to 23,257 across the ten results. This added cost must be justified
by fewer read calls or lower complete-task cost in live tests. No speedup or
default change is claimed.

Actual terminal and Standard web fixtures passed with a controlled provider.
They verified all three evidence positions, the real private spill file and its
0600 mode, the 600 original source lines, and unchanged tool-call identity. A
separate native PTC program received the complete canonical string and extracted
the middle correction itself. Pure guards cover disabled/oversized/image inputs,
denials, no successful spill, and pricing failure. Initial native fixtures failed
because their overlay replaced required configuration and their output schema
used JSON Schema syntax instead of the native DSL; both fixture errors were
corrected before the successful checks. No real model test has run.
