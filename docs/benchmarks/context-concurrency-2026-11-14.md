# Context, concurrency and agent controls

Status: in progress. This file records completed evidence, not a final capacity
recommendation. Starting release: `8c78df2`. The full accepted scope and resume
checklist are in [CONTEXT_CONCURRENCY_REVIEW.md](../CONTEXT_CONCURRENCY_REVIEW.md).

## Objective and measurement rules

Target 131072 through 262144 context tokens per active request, including output
reservation. Two genuinely active requests are the minimum target; four are
preferred. One-request runs under the same allocation are scaling references.
Open chats, submitted requests and server queue counts are separate quantities.
Exclude Qwen3.8 Q5 and embedding models. All six requested descriptors/presets
remain in scope; fresh metadata confirms five distinct base-weight variants.
The two 27B Q4 descriptors share their GGUF base. No benchmark configuration
becomes a saved default.

Default verification uses temporary state and controlled providers. Only the
explicit operator benchmark performs real inference or model operations. Every
live cell uses the real shared coordinator, isolated diagnostic artifacts and the
sole explicitly loaded model. Floors are 2 GiB available host RAM and 512 MiB
available GPU memory. Cancellation and uncertain cleanup remain visible.

Actual final provider token usage owns occupancy claims. SDK tokenizer/template
counts shape the fixture but remain estimated until prediction usage agrees.
The chosen near-full fraction is 0.97 of context minus the output reservation;
preparation targets 0.98. Short requests prove no full-window capacity.

Backend occupied-slot traces certify instance-scoped overlap only when exact
loaded identity, complete capture, idle boundaries and no outside activity are
established. Task IDs are never paired with client requests by arrival order.
No public per-request backend phase correlation is available in these trials.
Client throughput uses summed provider output divided by client monotonic cell
duration. Backend overlap duration has its own clock. The clocks showed measurable
disagreement in early trials; never subtract or combine them to infer phase times.

## Implemented controls and acceptance

- New chats use Auto tool policy: everyday read/search/edit/command tools are
  present immediately, with optional groups discovered on demand. Legacy chats
  retain prior policy. Manual overrides are under Advanced, with native
  permissions unchanged. Controlled native scoped edits passed under Auto,
  General and Coding; live comparison remains pending.
- Reasoning controls describe the actual model's options. Model default does
  not imply adaptive selection. Budget presets follow total output and preserve
  answer/tool allowance. Supported, unsupported, resumed and changed-model
  cases passed controlled terminal and authenticated browser verification.
- Context presentation separates logical chat budget, configured shared context
  and prediction ceiling, unmeasured activity and unverified per-chat capacity.
  Native compaction owns history replacement, leases and cancellation.
- Diagnostics remain bounded numerical observations with explicit private
  exports. Client request intervals include waiting and processing; separate
  phases remain unknown without direct evidence.
- Explicit capacity evaluation is separate from serial native capability
  evaluation and quick verification. Planning is offline. Live execution never
  loads a model, changes a profile or retries failed predictions.
- Native skill listing preserves winning registry definitions, precedence and
  invocation controls. Prerequisites remain unchecked until an explicit check.
  Terminal and authenticated web paths passed controlled acceptance, including
  zero generated requests and no helper execution.

Fresh required default checks at checkpoint `ce9834b` passed: 554 discovered,
462 passed, 92 expected opt-in skips, zero failures/errors, 56.951 seconds.
Python compilation, Node model-service behavior, Bash syntax and whitespace
passed. Three affected native/browser skill checks passed in 10.687 seconds.
The subsequent fixture-v2 correction passed 32 focused offline capacity tests.
Final integration verification is still required after remaining work.

Native acceptance uses a fresh isolated pinned DeepSeek 0.2.1-rc.5 installation,
reproduced from the checked-in lock and reviewed guarded patches. The user's
installed runtime, running managed web service, drafts and histories remain
preserved. Native acceptance uses controlled providers and establishes no real
model quality result.

## Allocation screening

Saved unloaded baseline: 14.529 GiB available host RAM and 6.996 GiB GPU memory.
Host physical RAM is 31.715 GiB and GPU total memory is about 8 GiB. Free memory
varies with other host activity, so this baseline is no reservation.

The user subsequently freed RAM and VRAM. A new unloaded baseline measured
19.219 GiB RAM and 7.295 GiB VRAM. The earlier screen was explicitly superseded;
its records remain intact and are not pooled with the new resource epoch. A
fresh screen attempted all six requested labels under the new conditions. Q6 and
distill completed two active short requests. Initial Q8, BF16 and resolved Medium
27B placements crossed a memory floor during loading. The standard-27B label
resolved to Medium through a saved preset, as corrected below. Reactive
cancellation overshot the floors
in rejected trials, so the monitor does not establish a reservation or guarantee.
These placement failures do not establish each model's context frontier.

A further BF16 candidate used 75% configured GPU offload, 32 CPU FFNs, CPU
projector and q4 CPU KV, mmap and one recurrent checkpoint. Its 256K/two load was
refused by LM Studio's unchanged resource guardrail at an estimate of 36.76 GB,
before actual full-window inference. Record that result as guardrail rejection,
separate from observed allocation failure or long-context quality.

Completed 576 read-only SDK estimates across six requested labels, 128K/192K/256K,
two/four predictions, unified/separate KV, GPU/CPU KV and placement ratios.
These estimates are screening evidence. The Q6 estimate materially understated
actual GPU KV use; guardrail estimates establish neither fit nor failure.

Q6 128K/two with separate Q8 KV crossed the VRAM floor at GPU ratios 0.35 and
0.25. Normal cleanup confirmed both canceled instances absent. Ratio 0.16
loaded successfully and backend logs confirmed two 131072-token slots.
Original load minima were 3.42 GiB RAM and 1.52 GiB VRAM. The equivalent reload
after the log-date boundary also succeeded. This proves allocation only.

## Completed initial Q6 cells

All use Qwen3.5 9B Q6_K, physical context 131072, two configured predictions,
separate Q8 GPU KV, GPU ratio 0.16, Flash Attention, 512/512 batches and one
recurrent checkpoint. Temperature is 0.1. Logical request concurrency is two.

| Fixture | Reasoning | Input tokens | Output reservation | Client cell seconds | Result |
| --- | --- | --- | --- | --- | --- |
| v1 short initial | Provider default | 647 / 632 | 2048 | 377.461 | Both exhausted output entirely on reasoning; no final answer |
| v1 short | Off | 640 / 628 | 1024 | 32.574 | Complete JSON; citation representation was underspecified by the fixture |
| v2 short | Off | 645 / 640 | 1024 | 36.802 | Complete JSON; seven other fields correct, both citations added `Source ` prefix |
| v2 near-full | Off | 127440 / 127404 | 1024 | 771.123 | Complete JSON; all markers, corrections and constraints retained; citation prefix remained incorrect |

Each cell independently certified two occupied backend slots, empty final
reservations and unchanged saved configuration. The initial cell's minimum free
memory was 4.805 GiB RAM and 1.453 GiB VRAM. All four table cells passed
resource floors.
No foreign canaries appeared in completed answers. Empty answers in the first
cell leave isolation unverified rather than establish isolation.

Fixture v1 requested a numbered correction citation while requiring a
`filename:line` string in grading. Numeric line answers followed that incomplete
instruction. The original failed report remains unchanged. Fixture v2 explicitly
states the JSON string format without giving the answer line. Its extra `Source `
prefix failures remain strict failures; no fixture tuning follows those failures.
Reports retain bounded missing/incorrect field names separately from formatting,
completion, infrastructure and accounting.

The near-full pair passed final token accounting at about 0.98 of the available
input budget per request. Tokenizer preparation differed from reported usage by
two tokens in each request; this validates that tested length, not production
admission across every tool/reasoning/template composition. Backend slot overlap
was 605.013 seconds on its own clock. Raw slot progress also shows generation in
one slot interleaved with prefill in the other. Minimum free memory was
4368183296 bytes RAM (4.068 GiB) and 1516240896 bytes GPU (1.412 GiB). Neither
resource floor was crossed; idle, queue zero and no reservations were confirmed.
Both strict citation strings included the required filename and correct line
with an extra `Source ` prefix, matching the short-case defect rather than
establishing citation loss at long context. The overall strict case still failed.

The total client case duration includes approximately 254844 input tokens of
prefill and 383 output tokens. Its 0.497 output tokens/second end-to-end aggregate
is not decode throughput. In the operator wrapper the wall-clock duration was
810.075 seconds versus 781.647 monotonic seconds, including preparation/cleanup;
these observed clock differences limit precise cross-clock speed comparisons.

## Repeated-use failure of the initial profile

The next one-request follow-up hit the RAM floor at 723804160 bytes before any
answer. It is an infrastructure/cancellation failure, not a completed reference.
The uncertain reservation remained intact until SDK idle/queue zero established
safe normal reconciliation. Normal unload left no instances or reservations and
15934267392 bytes free RAM, with saved configuration unchanged.

The temporary Q6 options had omitted two explicit baseline settings. Actual SDK
settings used `keepModelInMemory=true` and disabled the custom `--cache-ram 0`
override. This makes the completed pair insufficient to accept repeated-use
stability. Cache growth is a hypothesis consistent with the memory jump; these
records do not isolate its cause. A corrected retention-off/cache0/checkpoint0
candidate is a distinct tuned configuration and requires fresh long-input checks.
The original failed reports remain unchanged.

## Corrected Q6 reference

The corrected profile retains separate Q8 GPU KV, ratio .16, 512/512 batches and
temperature .1, with retention off, zero checkpoints and an explicit cache-ram0
override. Read-only process arguments confirm cache0, checkpoint0, parallel2,
262144 total backend context, 512/512 batches, 12 threads and five GPU layers.
SDK metadata and backend allocation agree on two 131072-token contexts.

| Active requests | Reported inputs | Client cell seconds | Minimum free RAM / VRAM | Strict outcome |
| --- | --- | --- | --- | --- |
| 1 | 127406 | 354.245 | 4.316 / 1.471 GiB | Citation prefix incorrect; other seven fields correct |
| 2 | 127432 / 127441 | 736.419 | 4.604 / 1.412 GiB | Same citation-prefix failure in both; other seven fields correct |

Both reserve 1024 output tokens, report zero reasoning tokens and complete their
exchanges with idle, queue zero and no reservations. Two-request overlap was
582.455 backend seconds. First-text delays after each request's relay admission
were 254.331 seconds for the single and 641.445/257.992 for pair fixtures 0/1.
Provider cache counts remain
unreported. These are distinct-input samples, not a warm-history or repeated-run
speed claim. The pair's end-to-end duration includes both large prefills and
output; it must not be labeled decode throughput. A subsequent short pair also
completed within the memory floors under the corrected profile.

Runtime audit identified llmster 0.0.25 build 1, SDK 2.0.0 and the sole active
CUDA AVX2 llama.cpp backend executable 2.41.0. Native acceptance remains pinned
DeepSeek 0.2.1-rc.5. Client/backend clock limitations continue to apply.

## Completed requested-label short screens

Screening performs only short requests and explicitly leaves full-window
coverage false. Q6 and the 9B distill completed two-request screens with backend
overlap and resource/accounting checks. Strict correctness failed for Q6; the
distill also failed exact formatting. This establishes no distill full-window
result. Three initial Q8_K_XL candidates crossed the VRAM floor; their normal
cancellations left no loaded instance. One delayed cleanup required explicit
reconciliation after settled load/unload plus SDK and REST absence were verified.
That original screen was superseded after the user freed memory. The fresh
screen attempted all six labels, including BF16. Q6 and distill again completed
short pairs. Initial Q8/BF16/Medium-27B placements crossed RAM or VRAM floors
while loading. The two 27B labels selected the same Medium descriptor; standard
27B still needs exact-target coverage. Additional balanced placement tests
remain necessary before drawing model limits.

The first batch invocation stopped before model mutation on an operator-script
preflight bug: a reused matching instance has no estimate. The None handling was
corrected; its original journal/log remains unchanged and a new run was started.
These orchestration failures are distinct from hardware or model-quality results.

## BF16 placement and native headroom follow-up

At 128K/two, the 75% hybrid candidate with mmap crossed the RAM floor. Reducing
batches from 512 to 128, or disabling recurrent checkpoints, did not make those
mmap candidates fit. Disabling mmap with one checkpoint and 512/512 batches did
load: 18.968 seconds, minimum 3272126464 bytes RAM (3.047 GiB) and 917504000
bytes VRAM (0.854 GiB). This is allocation evidence only.

The first two native cold turns under that loaded allocation crossed the RAM
floor before a final answer. The guarded run recorded minimum 2087862272 bytes
RAM and retained both uncertain reservations. SDK idle/queue zero then permitted
normal same-server reconciliation; the immutable recovery record preserves the
before/after state. This demonstrates the extra headroom required by actual
native conversations. It is no completed warm-cache or full-window result.

The same no-mmap/one-checkpoint candidate with 128/128 batches loaded and completed
two isolated normal native cold turns and follow-ups. All tested correction,
exact citation, task/test facts, permission constraint, units and isolation fields
passed. Cold inputs were 12431/12437 reported tokens, taking 206.817/117.468 client
seconds. Follow-up inputs were 12623/12633, taking 24.059/23.804 seconds with 44
output tokens each. Minimum free memory was 2281889792 bytes RAM (2.125 GiB) and
1027604480 bytes VRAM (0.957 GiB). Native cleanup, backend idle, queue zero and
empty reservations were verified. This establishes modest-history native behavior
inside a 128K allocation, not full-window retention or capacity. A matched
checkpoint0 comparison has now completed, as detailed below. No benchmark settings
have been saved.

## Matched BF16 native continuation

The checkpoint0 arm completed both cold turns and follow-ups under the same
128K/two allocation, profile, fixtures, source and runtime. SDK load settings
differed only in checkpoint count. All eight turns passed their respective checks:
four cold turns checked the archive-status response; four follow-ups checked
facts, corrections, exact citations, constraints and isolation.
All eight final v1 diagnostics snapshots had explicit relay request identities
and usage matching retained observations. Actual histories were about 12.6K
input tokens; no compaction occurred.

| Recurrent checkpoints | Follow-up client seconds | Backend prompt tokens evaluated | Minimum free RAM / VRAM |
| --- | --- | --- | --- |
| 1 | 24.059 / 23.804 | 200 / 196 | 2.125 / 0.957 GiB |
| 0 | 159.068 / 224.571 | 12632 / 12634 | 2.286 / 0.957 GiB |

This matched sample supports retaining one checkpoint for normal continuations.
Provider cache-hit counts and explicit checkpoint-restoration events were absent;
backend prompt work supplies the direct evidence. Instance IDs, workspace labels
and native clocks account for small input differences. These observations do not
establish full-window native capacity or retention through compaction.

## Completed 256K/two physical measurements

Q6 and distill CPU25 each completed short, near-full, sustained and asymmetric
pairs, plus three one-request references under the same allocation. Across these
14 cells, all 22 exchanges completed with final provider usage, verified occupied
backend slots, safe memory minima, idle boundaries and empty reservations.
Every cell failed strict citation correctness. Q6 formatting passed all seven;
distill sustained failed formatting because both answers used a JSON fence.
No foreign fixture marker appeared in the completed answers. Direct requests
exercise neither native tools nor native permissions.

| Model and placement | Near-full reported input tokens | Pair client seconds | One-request input / client seconds | Seven-cell minimum free RAM / VRAM |
| --- | --- | --- | --- | --- |
| Qwen3.5 9B Q6_K, GPU .16 / GPU q4 KV | 254872 / 254860 | 1576.903 | 254885 / 796.552 | 6.627 / 2.193 GiB |
| Qwen3.8 9B distill, GPU .25 / CPU q4 KV | 254868 / 254872 | 1671.937 | 254872 / 826.314 | 6.617 / 1.691 GiB |

Both use separate caches, one checkpoint, 512/512 batches, mmap off,
retention off/cache0, output allowance 2048, temperature .1 and reasoning Off.
Q6 also pins the projector to CPU. Pair durations were 1.980 and 2.023 times
the respective one-request durations while processing roughly twice the input.
These are end-to-end client measurements, not decode throughput or a causal
ranking between placements. Backend and client clocks remain separate.

Q6 sustained outputs were 1365/1358 tokens in 229.348 seconds; distill produced
1359/1366 in 359.182 seconds. All requested sequence values survived; citations
remained incorrect. Q6 asymmetric work completed in 855.838 seconds; distill in
858.135. The short request began visible output at about five seconds for Q6,
whereas both distill streams began after about 11.5 minutes. Admission order was
uncontrolled, so this illustrates contention without isolating its cause.

Distill's earlier GPU .16 placement had an unconfirmed streaming failure during
near-full work. CPU .25 completed the full set but establishes no timeout fix.
Q8 CPU .16 completed its short pair and then encountered a provider streaming
error during near-full work. Three further Q8 placements crossed RAM or VRAM
floors during load or short work. There is no accepted Q8 256K/two result.
Unknown outcomes were retained until exact-instance idle/queue-zero or settled
load/unload plus absence evidence permitted normal reconciliation and unloading.

## Model identity correction and safer continuation

Seven historical load jobs requested standard Qwen3.8 27B Q4_K_M but resolved to
UD-Q4-Medium through the user's saved native preset. All seven lacked a loaded
SDK snapshot and performed no associated benchmark inference. Their failures
count for the resolved Medium descriptor. Six additional jobs explicitly requested
Medium. Standard 27B has no exact-descriptor coverage from those attempts.
Fresh SDK metadata reports the standard descriptor's path as
`unsloth/Qwen3.8-27B-GGUF/Qwen3.8-27B-UD-Q4_K_M.gguf`, exactly equal to the current
Medium descriptor's base. Both names therefore reference one weight file; their
reasoning metadata differ. The campaign has six descriptors and five weight
variants, and these redirected attempts never represented independent Q4 weights.
The corrected private ledger separates requested, resolved and SDK-observed keys;
all original artifacts remain unchanged.

The final Medium-targeted 256K/two load crossed the RAM floor severely, reaching
375484416 bytes free. It was canceled, then safely reconciled only after settled
operation evidence, dead owner, SDK/REST absence and empty reservations. Fresh
state showed 18.506 GiB RAM and 7.318 GiB VRAM, with saved settings unchanged.
The interrupted finite batch is explicitly superseded. RAM-equivalent repeats
are omitted as an operator decision, not recorded as measured failures.

The private allocation helper now clears aliases/presets only in its temporary
benchmark configuration, rejects mismatched resolution/preflight/job identities,
and verifies the actual downloaded key. The matrix independently checks keys
before inference and refuses superseded runs. Product preset behavior and saved
configuration remain unchanged. Fifty-seven controlled private safety checks
passed, including exact-target, no-generation-on-mismatch, supersession,
known-failure recovery and source-drift guards.

Fresh required checks at ea61efb passed 573 default tests: 481 active passes and
92 expected skips, zero failures/errors, 60.994 seconds. The original full run
had one setup-cancellation timeout; isolated and fresh full reruns passed, with
the original failure preserved. Compilation, Node behavior, Bash syntax and
whitespace passed. Fresh acceptance passed 43 native checks in 209.269 seconds
and three actual-browser checks in 34.847 seconds, using simulated providers
and the isolated pinned runtime. No model-quality claim follows these checks.

## Conservative 128K/two follow-up

The next finite batch used 128/128 batches, one checkpoint, CPU q4 KV, CPU
projectors where applicable, mmap off and retention off/cache0. It established
additional failures, not a qualified heavy-model frontier.

| Descriptor and placement | Completed short pair | Near-full result | Relevant observed minima |
| --- | --- | --- | --- |
| BF16 hybrid .75 | No, RAM guard canceled | Not run | Short RAM 1951744000 bytes |
| BF16 hybrid .8125 | Yes, 663/648 input, 184/185 output, 88.278 client seconds | Preflight blocked; zero admitted requests | Short RAM/GPU 2255900672/742391808; near-full preflight RAM 1837264896 bytes |
| Q8 CPU .16 | Yes, 687/647 input, 192/184 output, 60.757 seconds | Provider streaming error, 283.357 seconds | Near-full RAM/GPU 4601651200/2606759936 bytes; floors passed |
| Q8 CPU .25 | Yes, 631/675 input, 176/188 output, 55.343 seconds | Provider streaming error, 285.362 seconds | Near-full RAM/GPU 5508386816/1855979520 bytes; floors passed |
| Exact standard Q4 CPU .25 | No, RAM guard canceled | Not run | Load RAM/GPU 2199965696/1471152128; short RAM 2042187776 bytes |

The successful short pairs still failed strict citations. The Q8 long-input
errors supplied no final usage or confirmed completion, so they establish no
occupancy or context limit. The capacity runner detected explicit error events
and used normal owned cancellation; it did not retry. Isolation stayed unverified
for incomplete answers. The standard descriptor's requested/resolved/SDK keys
matched before its short trial, independently validating exact-target guards.

After each uncertain pair, exact-instance SDK idle/queue-zero permitted normal
reconciliation and normal unload. The final batch boundary had no loaded models
or reservations, 19.115 GiB RAM and 7.318 GiB VRAM, with saved settings unchanged.
The batch is explicitly superseded before CPU-heavier and duplicate-base
placements. These unrun candidates are operator omissions, not observed failures.
Next candidates redistribute some 27B weight toward GPU and review Q8 KV/batch
placement; no automatic timeout, route or policy change is implied.

A new private native-pressure protocol passed 13 pure checks and two controlled
installed-native tests in 63.536 seconds. Baseline and candidate each completed
and replayed two automatic replacements, retained both correction queries, and
preserved main Off/output 2048; altered native instructions failed before summary
dispatch. The initial instrumentation/fixture failures remain preserved. Providers
were simulated. No actual-model target-window pressure result is claimed.

## Completed Q8 128K/two tuning

The GPU16/GPU q4 KV candidate completed all seven physical stages and 11 confirmed
exchanges at 131072 per slot, with two separate slots, CPU projector, 512/512
batches, checkpoint1, retention off/cache0, SDK mmap off, temperature .1 and
reasoning Off/output2048. All cases passed formatting, isolation, completion,
accounting, backend overlap, resource and cleanup gates. All failed the strict
citation field; no full native-agent quality pass is inferred.

| Workload | Reported inputs | Reported outputs | Client seconds |
| --- | --- | --- | --- |
| Short pair | 655 / 656 | 184 / 185 | 49.112 |
| Near-full pair | 126432 / 126420 | 190 / 188 | 819.369 |
| Sustained pair | 669 / 674 | 1364 / 1361 | 324.195 |
| Asymmetric pair | 126404 / 673 | 186 / 186 | 414.688 |
| Single short | 666 | 187 | 35.013 |
| Single near-full | 126403 | 191 | 401.877 |
| Single sustained | 658 | 1353 | 236.385 |

Minimum free RAM across these cells was 4650016768 bytes (4.331 GiB), and GPU
memory 2034237440 bytes (1.895 GiB). Near-full backend occupied-slot overlap was
640.814 seconds on its own clock. First-text delays after relay admission were
723.323/302.276 seconds for near-full fixtures 0/1 and 306.296 for the single
long reference. These
observations do not identify per-client backend phases.

The asymmetric short request first showed text 311.731 seconds after relay
admission and finished in 414.480 worker seconds. The single short reference
showed text 3.157 seconds after relay
admission and completed in 34.846 worker seconds, including setup and cleanup.
Seeds and admission order differed, so this is descriptive contention evidence.
The pair processed roughly twice the input in 2.039 times the long-reference
case duration. Both KV placement and batch sizes differ from the earlier failing
CPU-KV candidates; these trials do not isolate a cause of the provider errors.
No benchmark profile became a saved default.

## 27B rebalance and preset capture follow-up

Standard GPU28/CPU q4 KV loaded with minimum 2370379776 RAM/1247805440 GPU bytes,
then its short pair crossed RAM at 2101608448 bytes. GPU30 completed the short
pair with 623/656 inputs and 173/184 outputs in 100.329 seconds, at minima
2558627840 RAM/731906048 GPU bytes. One short answer failed its strict citation
check. Its near-full pair ended on a provider error
at 305.513 client seconds; minima 2308898816 RAM/731906048 GPU remained above
the floors. Neither long exchange supplied confirmed final usage.

Medium GPU28 loaded with the same complete SDK settings as standard GPU28.
The private capture helper then rejected its SDK descriptor path because the
backend names the registered base GGUF. No model request was sent. This is an
instrumentation refusal, not a model failure. The batch was explicitly superseded
after normal unload, SDK/REST absence and empty reservations. Existing originals
remain unchanged.

The capture helper now accepts only the single root-reviewed Medium registration,
requiring its exact key/path, two hash-pinned metadata receipts and unchanged
native descriptor bytes before and after capture. SDK identity stays unchanged;
the expected backend base path is separate provenance. Unknown or altered
descriptors fail closed. Eighteen targeted checks and 57 private safety checks
passed; actual preset capture with this fix remains pending. Installed runtimes,
weights and user preset files were preserved.

## Four-request 128K follow-up

Q6 GPU16/GPU q4 KV, 512/512 batches and checkpoint1 completed four short
exchanges in 54.144 client seconds, with 654/667/649/663 input tokens and
183/188/178/184 output tokens. Strict citations failed. One backend release
record had a separated clock fragment with unproven ownership, so the original
overlap certificate remains unverified. No clock was reconstructed.

Its near-full case ended after 303.718 seconds with two explicit provider
streaming errors and four unconfirmed exchanges. Resource floors passed at
3497037824 RAM/2366636032 GPU bytes. Exact-instance idle/queue-zero proof and
dead reservation owners allowed normal reconciliation of the four unknowns,
then normal unload. The batch was superseded; distill was subsequently tested
in its own finite run. This transport failure establishes no hardware maximum.

Installed llmster 0.0.25+1 code embeds Node 25.5.0 with a 300-second response
header timeout default. Its internal fetch wrapper discards the underlying
cause and code before reporting the observed generic failure. A header timeout
is a source-supported candidate; the historical cause remains unproven. Other
completed requests exceeded 300 seconds. Qode's measured Python generation path
already disables its socket deadline; no supported per-request override for the
server's internal fetch was identified. The private installed-source audit is
fingerprinted as `f234b46592dc4b06fdf5b068887d26a1923c1a23a9590c17c9412338d32cc8a5`.
[Undici's client documentation](https://undici.nodejs.org/api/Client) describes
the header-timeout setting. Original evidence remains private.

Distill CPU25/CPU q4 KV completed all seven scheduled workloads and 19 exchanges
at 131072 tokens per slot, four separate slots, 512/512 batches and checkpoint1,
with cache0, retention off, SDK mmap off, temperature .1 and Off/output2048.
The sole backend process flags showed 524288 total context and four slots.
That process association is conditional on the unchanged instance guard and
sole-backend observation, without a direct SDK-instance-to-PID mapping.

| Workload | Reported inputs | Reported outputs | Client seconds |
| --- | --- | --- | --- |
| Short four | 656 / 639 / 671 / 655 | 190 / 184 / 189 / 184 | 90.356 |
| Near-full four | 126441 / 126401 / 126445 / 126419 | 181 / 189 / 188 / 180 | 1564.275 |
| Sustained four | 652 / 635 / 682 / 673 | 1360 / 1359 / 1366 / 1365 | 558.944 |
| Asymmetric four | 126444 / 678 / 666 / 657 | 187 / 188 / 192 / 191 | 483.119 |
| Single short | 651 | 185 | 31.351 |
| Single near-full | 126412 | 185 | 365.396 |
| Single sustained | 705 | 1373 | 220.034 |

Token lists follow fixture-index order. Backend tasks are not assigned to
clients by arrival order. The near-full case verified four occupied slots and
587.333 backend seconds of overlap. Its worker durations were
1564.216/1398.680/995.346/583.229 seconds. Minimum free memory across all seven
cells was 3090374656 RAM bytes (2.878 GiB) and 1792016384 GPU bytes (1.669 GiB).

All 19 exchanges completed with final accounting and no observed foreign
markers. Strict citations failed throughout; formatting also failed in five
workloads. Six cells met physical measurement gates. The sustained cell retained
a latched outside-reservation flag despite four recorded HTTP/model requests
and eight parsed lifecycle events, so its overlap certificate remains
unverified and overall seven-stage qualification remains incomplete. The record
that triggered the outside-reservation flag was not retained; its cause remains
unproven.

A deterministic filesystem race was separately reproduced: completion can remove
a reservation between enumeration and reading, causing a phantom unknown row.
Fix 621b85c, merged locally as 2caef78, skips a vanished entry only after lstat
confirms absence. Existing unreadable, malformed, oversized or dangling entries
remain unknown. Eight new regressions and six existing coordination checks
passed. This establishes the bug and fix, without attributing the historical
outside-reservation flag to that race. Fresh required integration checks at
2caef78 passed 581 tests (489 active passes, 92 expected opt-in skips) in
60.938 seconds, plus Python compilation, Node model-service behavior, Bash
syntax and whitespace. Applicable post-fix native/browser checks and remaining
live evaluations are pending.

## Native four-session continuation

The retained distill 128K/four allocation completed eight real native turns at
source f651173: four cold archives and four follow-ups, with two admissions per
session and no additional model admissions. Four distinct native sessions persisted
across separate launches and replayed their actual cold assistant messages.
All eight final Task1 v1 snapshots matched their explicit native request scopes
and reported usage. Both phases verified four occupied slots, with 47.260/32.659
backend seconds of overlap on the backend clock.

In worker-index order 0/1/2/3, cold inputs were 12414/12420/12416/12420 tokens,
outputs 552/16/19/16, and worker durations 222.336/49.833/120.860/77.591 seconds.
Follow-up inputs were 13151/12625/12624/12625, outputs 75/44/45/44, and worker
durations 41.670/35.618/36.504/35.144 seconds. Native turn first-visible delays
were 88.065/30.631/113.736/58.363 seconds cold and
13.230/10.287/13.197/7.372 seconds on follow-up. These already use the native
turn clock; worker durations include separate setup/cleanup. Different replies
and single samples prevent a causal speed ranking.

All four follow-ups retained the six required fields, including corrected facts,
exact citations, test state, approval constraint and units. Three used strict
JSON; one used a whole JSON fence. All cold replies failed the explicit archived
response contract: two returned ready with the correct marker, one returned
ready with a message, and one returned prose. Independent inspection confirmed
the archived instruction in each actual wire prompt and that the responses
were model text. Original failures remain unchanged, so overall qualification
is false despite the successful follow-up retention.

The outer half-second sampler recorded minima of 2946543616 RAM bytes
(2.744 GiB) and 1792016384 GPU bytes (1.669 GiB), with no probe error. Inner
phase resource snapshots are cumulative. All eight calls reported zero reasoning
tokens; cache counts stayed unreported. Cleanup confirmed the unchanged instance
idle with queue zero, no reservations, and unchanged saved configuration/runtime
sources. The independent audit is fingerprinted as
`ebf5f9aafc198f7ebd75fa4cd891cb934797d92292ec7afafd5323c3f742b00c`.
Actual inputs were about 12.4K to 13.2K; this measures modest native histories
and does not establish full-window native occupancy or compaction retention.

## Evidence inventory checkpoint

The offline v5 snapshot contains 115 rows: 57 started load jobs, one verified reuse
and 57 validated direct-backend capacity cells. Seven requested/resolved model
mismatches remain explicit. No input was rejected or pending during export.
Historical unknown and cleanup flags retain their original capture-time meaning;
14 selected recovery receipts do not overwrite those outcomes. The Medium
pre-request instrumentation refusal has no capacity report and is not counted
as a measured cell.

The private snapshot is `attempt-ledger-current-draft-v5.csv`, SHA-256
`647c91899ec380b3b0f52f9b7217da599247c29ebb1e0b7df21dfad5533140b5`.
Its metadata retains source fingerprints and the six-descriptor/five-weight
distinction. Export and validation made no SDK, host-resource or model calls.
The snapshot is unfinished evidence inventory, not a current-state inspection or
a final capacity recommendation. The export metadata is version 4, adding
fixture indices, hashed request identities, worker durations and owned relay
timings. Admission-to-first-visible delay subtracts started_ms from first_text_ms
within the same final relay observer. Both raw offsets remain available;
missing or ambiguous values stay unknown. Native first_visible_output_ms already
uses its own native-turn clock and receives no Python relay subtraction.
Existing worker/case durations and all earlier snapshots remain unchanged.

## Outstanding evidence

Q8 192K/256K expansion, remaining 27B/BF16 target-window work and one-slot
fallbacks precede further heavy-model conclusions. Four-request frontiers,
larger one-slot references, matched 128K/256K comparisons, remaining native
policy/compaction quality,
final checks, exact initial-Q8 restoration and normal dev/main release remain
pending. No all-model capacity recommendation is established. Saved profiles,
compaction policy and automatic tool expiry remain unchanged.

Private originals are under `.git/qode-maintenance/20261114T035005Z-context-concurrency`;
request artifacts remain in private diagnostic state. Raw prompts, native
histories, user settings and backend logs are excluded from Git.
