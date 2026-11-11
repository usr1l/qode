# Qwen3.8 27B single-chat optimization, 2026-11-09

Larger physical input batches reduced the short cold-prefill median from
77.879 to 22.961 seconds at the original placement. The combined hybrid/MTP
candidate completed one controlled scores task in 180.396 seconds versus
480.882 seconds originally, with both answers passing. That candidate used one
recurrent checkpoint. The currently loaded, lower-memory zero-checkpoint profile
passed the same fixture in a later 265.701-second smoke. It does not inherit the
earlier candidate's matched speed result.

Actual Internet results remain qualified. A directed official-API task passed in
185.595 seconds. A later unrestricted search with a source hint completed in
361.151 seconds with all seven games factually correct, but failed the original
strict source-name check for expanding `LA Clippers` to `Los Angeles Clippers`.
The original failed grade remains unchanged. Other failed and interrupted runs
remain in the [205-record ledger](qwen38-27b-attempts.csv).

## Environment and controls

Intel i9-14900HX, 32 logical CPUs, 34,053,414,912 bytes Windows RAM, RTX 4070
Laptop with 8,188 MiB VRAM. Qode runs under WSL2 with Python 3.13.1 and Linux
Node 22.20.0. Windows LM Studio uses SDK 2.0.0, CUDA backend 2.41.0 and
llama.cpp b11026, revision `b49650adb31f2e49a0d76113aeb1792134fd8413`.
DeepSeek Harness is pinned at 0.2.1-rc.5.

The unchanged downloaded model is `harnessbench20261023/qwen38-27b-ud-q4-medium`,
alias `qwen3.8-27b@q4_k_m`; its reported architecture is `qwen35`. It contains
64 trunk blocks and a bundled multi-token prediction (MTP) head. The inventory
package is 17,392,053,663 bytes including supporting files, not isolated weights.

The original physical allocation was 65,536 context tokens, four slots,
GPU ratio 0.08, evaluation/physical batches 512/128, zero recurrent checkpoints,
unified Q8 KV on GPU, flash attention, mmap and memory locking. Unified KV does
not justify multiplying the context allocation by the slot count. Logical chats
used context 65,536, output cap 2,048 and temperature 0.1. Native General and its
normal reasoning setting remained in effect. Its default is medium; an earlier
suggestion that xhigh explained the delay was withdrawn. Normal wire requests
omit `reasoning_effort`.

Original serving and matched-task measurements used frozen revision `6d87a21`.
Retrieval verification used frozen `496953c`. The final source-hint integration
is `bb74338`, verified against its private live prototype with controlled native
terminal/web providers. The frozen worktrees were preserved. No concurrency
optimization was attempted after the user selected single-chat speed.

## Measurement and grading

Direct serving screens use three distinct early prefixes with 3,499 input tokens,
five output tokens, and exact replays. Append screens use approximately 3,525
logical input tokens. Reported prefill medians use backend timing, with actually
evaluated tokens separate from logical input. A screen with a resource stop is
incomplete even when its preceding measurements are fast.

The native scores fixture contains two frozen HTML sources, fetched in parallel,
with seven independently captured final games. The original and matched candidate
use identical user prompts, canonical source bytes, logical settings, request
controls and tool schemas. Complete wire inputs differ through runtime clock and
workspace context and generated intermediate output. Output lengths also differ.

Terminal client time includes preparation and cleanup. Web client time runs from
submission to observed completion and excludes server startup/lifetime. Backend
prefill/decode, native turn and client time use separate clocks and must not be
added or reconciled through subtraction. The web worker's 153.185-second lifetime
is distinct from its 146.202-second client task time.

An external sampler cancelled at 2 GiB available Windows RAM or 0.5 GiB VRAM.
These reactive thresholds can observe undershoot; they are not reservations or
OOM diagnoses. Whole-host memory varied during the investigation. Short prompts
and a 64K allocation do not establish full-window reliability. No full-window or
concurrent quality claim follows from these trials.

## Batching, placement and cache screens

All times below are backend prefill seconds. Complete arms contain six distinct/
replay cases, or nine with append. The ledger retains every individual observation,
failed load, resource stop, unstarted case and declared plan. Plans are not attempts.

| Screen | Cold median s | Replay median s | Outcome |
| --- | ---: | ---: | --- |
| Original 512/128, GPU 0.08 | 77.879 | 81.309 | 6/6 passed |
| 512/256, original placement | 44.442 | 43.543 | 6/6 passed |
| 512/512, original placement | 22.961 | 24.015 | 6/6 passed; 70.5% less cold prefill |
| 1024/512, original placement | 22.698 | 22.792 | 6/6 passed; little further gain |
| 1024/1024, original placement | 14.934 | 15.288 | Partial; fifth case stopped at 1.830 GiB RAM |
| 512/512, GPU 0.16, checkpoint 0 | 19.867 | 20.345 | 6/6 passed |
| GPU 0.16, checkpoint 1, four slots | 22.311 | 1.181 | Partial; RAM stop at 1.979 GiB |
| GPU 0.20, checkpoint 1, four slots | 21.257 | 1.237 | Partial; RAM stop at 1.957 GiB |
| GPU 0.16, checkpoint 1, one slot | 22.776 | 1.130 | 9/9 passed; minimum RAM 2.050 GiB |
| GPU 0.16, memory unlocked, four slots | 19.824 | 20.045 | 6/6 passed; no material unlock-only gain |
| GPU 0.16, eight prompt threads | 18.650 | 18.625 | Partial; RAM stop at 1.987 GiB |
| GPU 0.16, checkpoint 1, cache RAM 0 | 22.523 | 1.171 | 9/9 passed; minimum RAM 2.019 GiB |
| GPU 0.22, checkpoint 1, cache RAM 0 | 20.797 | 0.991 | 9/9 passed; minimum RAM 2.237 GiB |
| Hybrid, no mmap, 512/512, checkpoint 0 | 12.436 | 12.412 | 6/6 passed; minimum RAM 5.372 GiB |
| Hybrid, no mmap, 1024/1024, checkpoint 0 | 9.611 | 9.637 | 6/6 passed; minimum RAM 5.277 GiB |
| Hybrid 1024/1024, one slot, checkpoint 1 | 11.529 | 1.492 | 9/9 passed; append 3.867 s |
| Same hybrid plus bundled MTP, draft max 2 | 12.988 | 1.565 | 9/9 passed; append 3.781 s |

Checkpoint reuse was observed, not assumed: replay evaluated four tokens and
append approximately 20 to 22 rather than the full prefix. The explicit global
RAM snapshot cache and recurrent checkpoints are separate mechanisms. The final
profile sets both `--cache-ram 0` and checkpoint count zero; native live sequence
state still belongs to the backend. The pinned [argument implementation](https://github.com/ggml-org/llama.cpp/blob/b49650adb/common/arg.cpp)
and [server context implementation](https://github.com/ggml-org/llama.cpp/blob/b49650adb/tools/server/server-context.cpp)
were consulted before changing these settings.

Hybrid placement sends all 64 trunk FFNs to CPU while keeping attention/recurrent
weights and the bundled MTP head on GPU. KV and the projector are on CPU.
Mapped loading crossed the RAM guard, including an unlocked attempt. Disabling
mmap then loaded successfully with roughly 5.97 GiB available RAM. This is an
observed configuration-specific result, not proof of a universal memory benefit.
The relevant pinned implementations are [Windows mappings](https://github.com/ggml-org/llama.cpp/blob/b49650adb/src/llama-mmap.cpp)
and [model loading](https://github.com/ggml-org/llama.cpp/blob/b49650adb/src/llama-model-loader.cpp).
An initial `--mmproj-device cpu` was rejected; `none` is the verified CPU sentinel.
Cancelled loads and the explicitly reconciled uncertain load remain unsuccessful.

Exact-copy controls generated 124 tokens with a diagnostic reasoning setting of
none. Conventional GPU 0.22/default 12 threads measured 3.602 tokens/s; hybrid
12 threads measured 2.917; hybrid eight threads measured 2.795; hybrid with MTP2
and 12 threads measured 5.401. Eight threads were rejected. These are copy rates,
not reasoning-task speed or accuracy. The conventional control's aggregate has
derived provenance, described below. Normal agent reasoning was not lowered.

Backend construction and process flags verify that MTP uses the model's bundled
head with draft maximum two, without an external draft model. This follows the
pinned [speculative implementation](https://github.com/ggml-org/llama.cpp/blob/b49650adb/common/speculative.cpp).
The clean matched scores task accepted 444 of 498 proposed tokens, about 89.2%.
Acceptance varied by workload, so the copy rate is not a forecast for every turn.

## Complete native tasks

| Task / arm | Client s | Result and scope |
| --- | ---: | --- |
| Original controlled scores | 480.882 | Strict pass, seven games, 629 output tokens |
| Hybrid/MTP2, checkpoint 1, first trial | 169.622 | Answer passed; overall failed because another chat was active at cleanup; excluded |
| Hybrid/MTP2, checkpoint 1, clean replacement | 180.396 | Strict pass, seven games, 693 output tokens; eligible controlled pair |
| Current checkpoint 0, controlled scores | 265.701 | Strict pass; later standalone smoke, no inherited paired credit |
| Earlier GPU 0.16/batch 512 scores | 249.807 | Citation review accepted the answer; original failed grade retained |
| Checkpoint 1 arithmetic | 21.116 | Correct exact product, 47 × 83 = 3901 |
| Checkpoint 1 two-file repair | 184.601 | Correct repair, test file unchanged; native and independent checks passed |
| Checkpoint 1 two-turn recall | 85.223 | Correct retained marker |
| Checkpoint 1 Standard web scores | 146.202 | Strict pass; one web smoke, no original web pair |
| Current checkpoint 0 two-turn recall | 78.491 | Correct retained marker; same native session |

The one clean controlled pair reduced client elapsed time by 62.49%. Backend
prefill was 237.903 versus 31.954 seconds, and generation 262.873 versus 156.078
seconds, in their own clock domain. This evaluates the combined configuration;
it does not isolate every setting or establish a repeated/general speedup.
The current zero-checkpoint arm is a different physical configuration tested
later under different host conditions. Its gap from checkpoint 1 cannot be
attributed solely to checkpoint count. Arithmetic, repair and web inference
checks were on checkpoint 1, not repeated under the final zero-checkpoint load.

Two image probes returned the correct red/blue answers with the same color-neutral
prompt and one forwarded image each. Both original overall grades remain false
because explicit encoder/embedding events were absent from captured logs. They
establish those observed image-conditioned answers, not the missing encoder
observability gate or general vision quality.

## Actual Internet retrieval and failures

The independent league-date snapshot is for 2026-11-08, with seven final games.
Raw event timestamps cross UTC dates; no UTC-calendar filter was substituted for
the requested league date. Source: [dated ESPN NBA scoreboard](https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=20261108).
The full captured body is 167,765 bytes / 167,749 characters, SHA-256
`874cea6043b4ac9457633499bb61367816cadd8b3a16d6cd624c52f4cd5d8e87`.

| Attempt | Client s | Outcome |
| --- | ---: | --- |
| Old retrieval, checkpoint 1 | 1397.327 before interruption | Incomplete; last two games absent after 100K HTTP truncation; no completion credit |
| Larger body/index, unrestricted search | 468.409 | Failed; all seven home/away assignments reversed; official API was not chosen |
| Directed official API, checkpoint 0 | 185.595 | Strict pass; one actual fetch, complete canonical JSON, spill and model-visible index |
| Source-hint prototype A | 152.164 before interruption | Hint did not activate; stopped for that failure; no completion credit |
| Source-hint prototype B | 147.401 before interruption | Hint did not activate; stopped for that failure; no completion credit |
| Source-hint prototype C | 361.151 | All seven factual rows correct; original strict FAIL for one team-name expansion |
| Diagnostic low reasoning | 114.501 before cancellation | RAM guard at 1.939 GiB; incomplete; no speed/quality credit or adoption |

The 23-minute incomplete attempt demonstrated missing source evidence. Native
HTTP retained only 100,000 characters and native file reads truncated individual
minified lines to 2,000. Two line-limited spill reads could not recover the missing games.
Captured tools occupied about five seconds; model processing dominated. It was
stopped through the owned native controller after diagnosing data loss, without
a generation deadline or forced cleanup.

The shared launch now retains 200,000 decoded HTTP characters within native
5 MB/30-second/redirect/SSRF/cancellation controls. A strict parser appends a
complete official dated NBA game index after native spill retention, at most
4,096 characters. The observed index is 2,359. Canonical values, full spills and
all original preview blocks remain intact. Invalid or truncated input gets no index.

The final shared search hook appends a bounded, explicitly unfetched official API
candidate only for clear NBA-score queries with one unambiguous explicit date.
It preserves original search results and RSS. Native permissions and the agent
still control source selection and fetching. Prototype C saw the complete index
and returned correct scores, team associations, home/away, date, status and
citations. Its only strict mismatch expands one franchise label. The official
[Clippers careers page](https://www.nba.com/clippers/company/careers) uses both
names. The user-facing factual task accepts that alias; the original strict grade
and independent strict review stay false, and no paired speed credit is awarded.
This is qualified adoption of the source hint, not an unrestricted strict pass.

The historical user-reported slow request measured 683.998 seconds, approximately
302.430 backend prefill and 377.929 generation seconds across three calls. It is
an unmatched observation. No “11 minutes to 3 minutes” paired claim is supported.

## Loaded profile and persistence

At 2026-11-09 19:53 UTC, the SDK matched the tested zero-checkpoint profile
exactly, with one loaded model, idle, queue zero and no inference reservations.
The final load succeeded. Effective backend process flags independently verified:

```text
context=65536; parallel=1; batch=1024; ubatch=1024; threads=12
gpu_ratio=1.0; n-cpu-ffn=64; no-kv-offload; mmproj-device=none
spec-type=draft-mtp; spec-draft-n-max=2; no external draft model
ctx-checkpoints=0; cache-ram=0; load-mode=none
unified KV; K/V=q8_0; flash attention
mmap=false; keepModelInMemory=false; directIO=false
```

The GPU setting is 100%, but explicit CPU FFN placement takes precedence. It is
a hybrid allocation, not all model weights on GPU. Stored-weight accounting
estimated 9.185 GiB of CPU FFN and an upper bound around 6.139 GiB GPU weights
including MTP; these exclude cache, projector, workspaces and runtime overhead.

Checkpoint zero was selected to reduce RAM demand after host headroom declined.
The restored load's sampled minimum was 2.244 GiB RAM / 0.858 GiB VRAM; the final
read-only snapshot showed 2.743 GiB RAM. Tested zero-checkpoint tasks sampled
minimum RAM from 2.166 to 2.518 GiB. These margins do not establish sustained
capacity, four simultaneous chats or full 64K inference. No generation ran after
the final reload; configuration restoration was verified against prior inference.

This is the currently loaded temporary allocation. Saved configuration bytes
remain unchanged, SHA-256
`82059c30f1d803ad8458a2c3e32a88ea2d168e0875f1f8dcbd37d5f783166915`.
It was not saved as a permanent model default. Existing interfaces/drafts were
preserved. Fresh Qode processes load the code changes; a running managed web
process needs its normal idle restart after drafts are saved.

## Verification and evidence integrity

Default discovery: 415 checks, 346 passed and 69 expected opt-in skips. The native
lifecycle/permission/image/scoreboard batch passed all 38 checks. Seven focused
source-hint checks passed, including actual terminal/web projection equivalence,
original permission behavior, repeated searches and native listener disposal.
Four focused HTTP/configuration checks passed, including complete large-body
retention and bounds. These native runtime checks use controlled providers.

Model-service behavior, Python compilation, Bash syntax and whitespace checks
passed. Private experiment-runner checks passed 95/95; quality checks passed
56 with one opt-in skip. An initial stale runner test fixture failed after new
draft-selector metadata; correcting that test fixture passed without changing
the runner implementation. Initial logs remain retained. Live inference is
reported separately above. `qode doctor` exited successfully, reporting no
unresolved inference; readiness does not establish a new generation result.

Private raw evidence is under `${HOME}/outputs/qode-27b-speed-2026-11-09/`.
The safe export is `reports/20261109T195711.010935Z/`: 123 serving rows, four
decode rows, two vision rows, 22 native-quality records (including five controlled
provider observations), 31 loads, three setup failures, six unstarted cases and
13 declarations, plus one unmatched historical observation. Controlled-provider
observations receive no live-inference completion or quality-pass credit. The
committed CSV is its reviewed `attempts.csv`, with relative references and hashes;
raw prompts, reasoning, sessions and endpoint data stay private.
The separate candidate-C semantic review was finalized after export; it adds
factual qualification without altering exported grades or source records.

One conventional decode aggregate was accidentally overwritten by a private
report-writing task. The original corrupted file and quarantine copy remain
preserved. Thirteen intact per-trial source files support a separate hashed
reconstruction and the descriptive 3.602 tokens/s rate. The original aggregate
is unavailable; its controller-only fields remain unknown and it receives no
original-aggregate comparison credit. The main controlled task pair is unaffected.
The final exporter uses fresh exclusive output paths and verifies source hashes
before/after export. All interrupted, failed and superseded attempts remain visible.

Local runtime commits are `496953c` and `bb74338` on
`perf/qwen38-27b-optimization`. No merge, push, deployment, user-interface restart
or saved-default change belongs to this work.
