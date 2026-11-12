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

## Rendered SDK counts versus actual wire usage

A read-only SDK probe on 2026-11-06 compared captured synthetic wire requests
against the provider's actual `prompt_tokens`. It held normal shared model
access and selected the sole already-loaded handle with `listLoaded`; it never
called model loading, generation, or a fallback lookup. The resolved Qwen Jinja
template contained 7,816 characters and had SHA256
`7f0e529032c25183bcd66c7f238da2d377f43be754a94e2725a58c4e16d2ed67`.
The earlier fifteen-case calibration found native/SDK ratios around 1.38 for
prose, 0.96 for code, 0.74 for JSON, 0.44 for CJK, and 0.27 to 0.62 for tool
schemas. These ratios demonstrate content-dependent error; they are not safe
family-specific correction factors.

The template-aware experimental projection matched all 29 completed captured
requests through 6,600 prompt tokens, including expanded tools and multi-step
tool history. Default requests used the SDK's generation suffix unchanged.
The explicitly disabled-thinking requests required the template's empty closed
thinking suffix, worth two additional tokens in these cases. This projection
does not enable or recommend disabled thinking.

SDK 2.0 history has no separate `reasoning_content` field. For this exact
template, an assistant text containing its `<think>` representation reproduces
the provider's reasoning history. All nine strict projections that rejected
reasoning remain recorded alongside successful template-specific attempts.
Omitting reasoning undercounted the Default continuations by 65 to 502 tokens.
`tests/fixtures/wire_token_projection.mjs` contains only the experimental
projection; it is not an application admission policy. It rejects unknown
template hashes, images, unverified wire fields, explicit effort modes other
than the observed `none`, and colliding reasoning delimiters. It preserves
tool identities and never changes the captured wire or native history.

The original idle calibration took approximately 4 to 15 ms to render and count.
The later validated-projection sample, while another experiment generated on
the model, took 24.4 ms median (17.6 to 70.9 ms range). These are different host
conditions and not an optimization comparison.

The native `llm/stream` hook runs before final file, image, tool-update and
pi-ai serialization. pi-ai exposes an awaited `onPayload` hook after its wire
assembly, but the pinned DSH adapter does not forward that hook. The relay sees
the final wire but lacks the frozen per-chat logical context. An admission
candidate therefore needs an explicit shared adapter boundary, native error
and compaction handling, and fresh model identity checks. Duplicating native
serialization or keeping another conversation store would not solve that
ownership problem. Exact automatic admission remains unimplemented.

The same loaded-template probe also demonstrates a cache boundary. Appending
a synthetic final assistant and new user to the final repair request reduced
rendered input from 6,600 to 6,087 tokens and shared only 3,425 prefix tokens
(51.9%). The template removes previous-turn reasoning when the new user begins.
This is token-prefix evidence, not measured KV reuse or a reason to rewrite
history. Images, custom templates, boundary-size messages, actual compaction
summaries, and additional effort modes still need separate validation.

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

## Live context-budget decision, 2026-11-07

Close E20 without changing the context default or compaction policy. The 16K
estimated-admission control remained incomplete after a post-summary discovery
stall. The 32K control stopped when Pi's separate estimator reduced output
allowance to one token. Their partial times cannot supply passing latency pairs.
The isolated E15 exact-admission candidates remain rejected and unmerged.

The remaining 64K control completed the original nine-turn fixture in 387.839
seconds, with nine provider calls and no summaries. All eight ACK turns were
exact. Actual input grew from 5255 to 32428 tokens; every dispatch retained the
configured 2048-token output allowance. It used Q6, GPU ratio 0.4, physical and
logical 65536, one checkpoint, eight slots, unified Q8 GPU cache, flash attention,
batches 512/128, temperature 0.1 and default reasoning. Fixture and metrics
sources matched the earlier retention trials.

The final answer failed strict JSON because of Markdown fences. The independent
diagnostic found six of ten exact field matches. Citation was `read_evidence_17`
instead of `ledger.txt:2`; the other mismatches were representation or state
strings: `integer-cent`, `applied, unverified`, and `not verified` instead of
`integer cents`, `applied`, and `unverified`. These exact-contract failures do
not establish four forgotten facts. The original grader remains unchanged.
Because this run used no compaction, the observed failures cannot all be
attributed to summary loss. Different policies and incomplete controls prevent
a causal comparison with E15's completed, failing 32K exact-admission candidate.

There was no resource stop, forced cleanup or operational error. Sampled free
RAM/VRAM minima were 5.581/1.593 GiB. Cleanup confirmed the exact instance idle,
zero queued predictions, zero reservations and unchanged saved bytes. This test
does not establish full-64K recall or real permission approval; its migration
fact and evidence identifier are synthetic retained task data.

Preserve per-chat context selection and native compaction. No passing complete
task pair supports a new fixed budget, and detached background compaction lacks
a supported native transaction boundary. Private evidence: e20/64k-estimated-plan.json,
e20/retention64k-gpu04-estimate-a/{review,root-cleanup}.json and the earlier E15/E20
attempts listed in EFFICIENCY_EXPERIMENTS.md.
