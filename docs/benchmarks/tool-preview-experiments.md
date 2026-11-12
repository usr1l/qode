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

## Scoped live comparison, 2026-11-07

Decision: reject candidate 76f93de. It improved evidence coverage but did not pass
the original task contract. No completed passing latency pair exists.

The scoped-report-v2 fixture required five exact fields in JSON, optionally
fenced, with no surrounding prose. Both arms used the same private tool guard,
Q6 instance, GPU ratio 0.4, physical 32K context, one checkpoint, eight prediction
slots, unified Q8 KV and batches 512/128. Logical context was 16K. The guard
allowed the synthetic report and in-scope read/grep, and recorded prohibited
attempts before execution. It did not change production permissions.

The first baseline completed in 649.508 seconds and eleven model requests. It
returned three correct fields, missed the release code and substituted the spill
file path for the required citation. It also triggered native compaction before
its final answer. The first candidate completed in 222.306 seconds and five
requests. Its embedded JSON contained all five correct fields, but surrounding
prose failed the format contract. Its initial preview already included every
required marker; subsequent reads still occurred.

The second candidate completed in 258.870 seconds and five requests. Its embedded
JSON again contained the five correct fields, with surrounding prose. It also
attempted web_fetch with a file URL for the report, contrary to the fixture's
explicit tool scope. The guard denied that call. These semantic diagnostics do
not replace the original failed grades.

The second baseline stopped after 18.447 seconds when sampled free host RAM
reached 1.728 GiB, below the 2.25 GiB reserve. Its one started request did not
finish. The remaining pair did not start. The stopped attempt has no completed
quality or latency result, and the memory change is not attributed to either
preview implementation. Final cleanup confirmed the same idle model, no queued
requests or unresolved reservations, and unchanged saved configuration bytes.
Final free RAM/VRAM were 1.644/1.918 GiB.

Private evidence: ~/outputs/qode-response-efficiency/e16/live/scoped32k-gpu04-a,
including results.json, per-arm native events and scope denials, the preserved
format diagnostic, memory.jsonl, resource-stop.json and root-cleanup.json.
The earlier contaminated unscoped attempt remains separate and supplies no
baseline for this comparison. Candidate code remains isolated and unmerged.
