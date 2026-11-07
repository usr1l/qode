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

## Experimental restoration of a provider-clamped output cap

The isolated exact-admission candidate now handles a separate estimate in
installed Pi 1.5.0. Its `simple-options.js` clamps requested output using a
character-based context estimate plus a 4096-token reserve. A real 32K retention
control forwarded `max_tokens=1` despite a configured cap of 2048 and actual
input of 20805 tokens. It ended on turn five without a final retention answer.
Evidence is under the private e15/retention32k-gpu04-estimate-r1 directory.

The candidate recognizes only a positive reduced cap whose original native
request still matches the frozen per-chat setting. It counts a proposed payload
with that setting, checks model identity and capacity, preserves native bounded
compaction, and changes the forwarded cap only after full exact admission.
Cancellation, overflow and unsupported counting cannot restore it. Unknown
option changes retain the previous explicit estimate fallback. No tools,
messages or sampling settings are rewritten. This remains an isolated copied
adapter experiment, without production wiring or installed-runtime edits.

A controlled terminal reproduction failed before the change and passed after
it. The simulated counter admits 20000 input tokens and verifies the exact
forwarded payload. Native Standard-web composition has the same boundary
fixture. The browser driver inserts its long text in one input operation;
simulating 99200 individual keystrokes exceeded the fixture timeout. That
driver failure does not establish an application failure or latency result.
Actual live retention and final combined acceptance remain separate gates.

The first revised live trial completed six exact ACK turns, including the
previously failing fifth turn. All six counts matched backend usage. It failed
on the native summary at turn seven: that separate dispatch still had a one-token
cap despite 21195 actual input tokens. No empty replacement was committed.
The total 364.849 seconds remains an incomplete task result.

The follow-up candidate also counts native compaction requests when the frozen
chat snapshot and bounded native summary allowance are available. It admits
summaries without starting compaction recursively. Missing snapshots, unsupported
counts or unexpected options retain explicit native fallback. A controlled
headless transaction and a four-turn Standard-web transaction each verified one
summary, its restored allowance, and the rebuilt native conversation. The normal
relay adds its default temperature to summaries after counting; that sampling
field changes no input tokens. The private evidence reviewer labels this
temperature-excluded correlation separately from an identical-wire hash match.

The initial summary fixture had too little recent history to exceed native
minimum-tail retention, so the entire large first message remained protected.
The corrected controlled fixture supplies enough later history for a real
summary region. This fixture preparation did not alter the live nine-turn task,
its original grading, or native retention policy. Live follow-up remains pending.

The first summary-aware live attempt was resource-cancelled during its first
turn, so it supplies no final grade. Investigation found an owned Chrome left
behind when the earlier individual-keystroke fixture timed out. It was stopped
and its absence verified. The fixture driver now owns a separate process group
and stops the group on timeout or interruption. A descendant-listener regression
verifies that cleanup actually releases the port; normal nonzero exit/output
behavior is preserved. This is test infrastructure, not a generation deadline.
