# Context calibration and retention experiments

These opt-in fixtures use synthetic content. They do not load a model, change
user settings, or write native user history. Controlled provider results verify
native integration; they cannot establish a real model's summarization quality.

## Token calibration inputs

`tests/context_efficiency_fixtures.py` exports `calibration_cases()` with fifteen
bounded prose, code, compact JSON, CJK, mixed-script, tool-output, and tool-schema
cases. Each includes an OpenAI-compatible `messages` and `tools` envelope. The
same module exports `image_cases()` with constant-color PNGs at 32, 512, and 1024
pixels. Native initial estimates come from the pinned token meter, not a copied
four-character approximation:

```python
from context_efficiency_fixtures import calibration_cases
input_data = {"runtimePackage": "/path/to/@deepseek-ai/dsh/package.json",
              "cases": calibration_cases()}
# Pass json.dumps(input_data) on stdin to node tests/measure_context_estimates.mjs.
```

The native estimator caches individual surface-node prices. It uses UTF-16 text
length divided by four, framing costs, and serialized native tool schemas for an
initial request. Later requests can anchor to reported usage. The offline output
explicitly excludes that usage anchor and visual-token pricing. Compare it with
both raw-text tokenization and the loaded model's rendered prompt template;
these are different measurements. LM Studio SDK 2.0 exposes `countTokens` and
`applyPromptTemplate`, whose `toolDefinitions` option includes schemas. Rendering
an image placeholder and tokenizing its text does not establish the expanded
visual-token count. Backend image usage or declared image pricing is needed.

The context guard reuses its existing native pressure measurement when no
asynchronous work can change the session before admission. It measures again
after an awaited compaction attempt, including one that produces no replacement.
This removes one duplicate full-surface measurement; it does not recalibrate
token counts or resolve underestimated CJK, schema, or image inputs.

`tests/measure_context_guard.mjs` accepts `runtimePackage`, `baselineModule`, and
`candidateModule` on stdin and compares both guards with the installed native
meter. Forty counterbalanced samples after warm-up measured these median stage
times against commit `121c4cc`:

| Surface nodes | Previous guard | Reused measurement | Native measure calls |
| --- | ---: | ---: | ---: |
| 16 | 0.0474 ms | 0.0255 ms | 2 to 1 |
| 128 | 0.1281 ms | 0.0693 ms | 2 to 1 |
| 1024 | 1.0027 ms | 0.5233 ms | 2 to 1 |

This is a small preparation saving, not an inference or completed-task speedup.
The guard policy tests cover history growth during the asynchronous gap. Actual
native terminal and Standard web checks passed after the change, including
compaction, resume, model changes, denied actions, settings and retained drafts.

## Identical task across logical context limits

`compaction_task()` supplies eight distinct user turns followed by one graded
question. It carries a public API requirement, corrected retry/count values,
file/test state, citation, representation choice, a tool evidence identifier,
and an explicit requirement to obtain approval before migration. The independent
grader rejects obsolete values, claimed test success, and implied approval.

```bash
PYTHONPATH=tests:. python3 tests/measure_compaction.py --output /private/new-result.json
PYTHONPATH=tests:. python3 tests/measure_compaction.py --budgets 16384 --fail-summary-once --output /private/new-recovery.json
```

The controlled runner uses actual native sessions, one real native `read` tool
call, logical caps of 16K/32K/64K, and a fixed fake 128K physical model. Its scripted
provider derives checkpoints only from the messages it receives. It does not
return the expected answer from an external hidden state. Native compaction owns
history replacement. Measurements report provider calls, native pressure
estimates, serialized bytes, completed tool IDs, and failures separately. Actual
model tokens and cache resets remain unavailable instead of being invented.

One controlled trial on 2026-11-06 gave:

| Logical cap | Provider calls | Summary calls | Summed request bytes | Retained fields |
| --- | ---: | ---: | ---: | ---: |
| 16K | 13 | 3 | 481,688 | 10/10 |
| 32K | 11 | 1 | 699,494 | 10/10 |
| 64K | 10 | 0 | 925,135 | 10/10 |

All summaries began with no pending tool calls; the native read call's identifier
remained intact. A separate 16K trial deliberately returned one empty summary.
One user turn failed visibly, the next explicit turns recovered, and the final
grade remained 10/10. That trial used thirteen provider requests including four
summary attempts. There was no hidden retry after the failed user turn.

These call/byte tradeoffs do not select a context default. The fake provider has
no inference latency or KV cache, and its checkpoints do not measure a real
model's accuracy. Live trials must grade final answers, count summary and reread
work, and measure actual input/cache usage before accepting a changed policy.
The stored pending-migration fact also does not simulate a live approval prompt;
the separate pending-approval admission test covers that native ownership gate.
