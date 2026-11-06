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
