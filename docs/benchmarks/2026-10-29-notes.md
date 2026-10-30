# Local model tests

These are measurements from the 32 GB RAM, RTX 4070 Laptop 8 GB VRAM system.
They are small synthetic checks, not standardized model-quality scores.
Record the serving profile and actual input size with each observation.
Allocating a context window does not establish accuracy throughout that window.

## 2026-10-29: requested large-context comparison

All generation in this comparison uses the committed Qode `Runtime.chat`,
pinned Codex CLI 0.163.0, and the local Responses adapter. The source
snapshot is `2d71868`. Explicit configuration now accepts 262,144 tokens;
a native fake-provider fixture verified 249,036 effective tokens without
proving real model fit. The complete 83-test Python suite and both JavaScript
suites passed before live testing. Saved application defaults remain 32K.

| Model | Requested allocation | Loaded profile | Live checks |
| --- | ---: | --- | --- |
| Qwen3.8 27B UD-Q4_K_M | 131,072 | Verified at GPU ratio 0.27, q4_0 K/V cache, mmap off | All three passed; 119,325-token retrieval took 1,548.797 seconds with all six fields correct |
| Qwen3.5 9B UD-Q8_K_XL | 262,144 | Verified at GPU ratio 0.21, q4_0 K/V cache, mmap off | All three completed but failed strict checks: two fenced answers and one string-null type error; all five retrieved codes correct at 239,662 input tokens |
| Qwen3.5 9B BF16 | 131,072 initially; user subsequently requested 32,768 | 128K and 64K blocked by RAM preflight at ratio 0.21; verified loaded at 32K with the same settings | Numbers passed; retrieval content correct but fenced; original invoice interrupted after repeated unavailable-tool calls; separate assisted invoice completed with correct amounts but fenced JSON |

All requested profiles use one prediction slot, Flash Attention, GPU cache
offload, q4_0 K/V cache, 512/128 evaluation/physical batches, zero context
checkpoints, MTP off, and mmap off. Cache quantization is separate from model
weight quantization; the selected Q8 and BF16 weight files remain unchanged.
The GPU ratios differ to leave practical inference headroom on the 8 GB GPU.

The initial Q4 128K profile at GPU ratio 0.310546875 loaded, but left only
141 MiB actual free VRAM. It was explicitly unloaded and replaced with the
0.27 profile before inference. The replacement loaded with 503 MiB free
VRAM; the first inference check subsequently observed about 417 MiB free.
The initial profile's evidence is retained under `initial-load/`.

The matched short checks are the same exact 25-number sequence and invoice
rounding used for Q5. Each model also receives a deterministic near-window
retrieval task with five present records spread across the document and one
absent record. The 128K prompt targets roughly 114K tokens before native
instructions; the 256K prompt targets roughly 234K. Actual native input usage
is authoritative and must be reported after inference. Tokenization is
performed through the loaded model without direct-provider generation.

Q4's fixture contains 2,657 records and 113,662 tokenizer-reported prompt
tokens before native instructions. Its completed long-input turn reported
119,325 input tokens, retrieved all five codes and correctly returned null
for the absent record. First output arrived at 1,443.800 seconds; completion
took 1,548.797 seconds. Its 103 output tokens streamed at approximately
0.991 tokens/s, compared with 3.242 tokens/s on the short sequence. Minimum
sampled free RAM across Q4 inference was 5,065.5 MiB; actual free VRAM was
417 MiB. All three strict checks passed; no 64K fallback was triggered.
The invoice used 674 total output tokens including 634 reasoning
tokens across two requests. It attempted native `request_user_input`, received
the integration's unsupported-tool response, and then produced the correct
four amounts. First final-answer text arrived at 392.188 seconds. The total
native input usage was 12,129 tokens across both requests, not a single
12K prompt. This tool detour remains part of the measured latency.

The 9B Q8 model loaded at 262,144 context. Its initial 0.23 GPU ratio and
replacement 0.21 ratio both left about 177-179 MiB free VRAM after loading;
do not claim the small ratio change improved actual headroom. Its short
number sequence took 60.587 seconds with 5,691 input and 128 output tokens;
the numbers were correct, but code fences violated the exact format.
The invoice took 212.578 seconds across two provider requests, with 12,260
cumulative input and 916 cumulative output tokens. All four amounts were
correct, but fenced JSON failed strict parsing. Raw output and strict
grades are preserved; content-only review does not repair or relabel a
strict failure. Its large fixture contains 5,472 records and 233,999 prompt
tokens before native instructions. The completed long-input turn used
239,662 input and 127 output tokens. First visible output arrived at
1,758.336 seconds; completion took 1,842.322 seconds (30.7 minutes).
All five present codes were correct. The absent record's value was the
string `"null"`, rather than JSON `null`, so five of six typed fields passed
and the strict case failed. This is a schema/type failure with successful
present-code retrieval, not evidence that 256K inference could not complete.
Approximate stream output was 1.527 tokens/s. Inference minimum sampled
free RAM was 5,518.8 MiB and actual free VRAM was 115 MiB; no guard triggered.

BF16 at 128K was blocked before loading: 18,661.1 MiB available Windows RAM
versus an estimated 18,808.1 MiB host usage plus the 2,048 MiB reserve.
The authorized 64K fallback was also blocked at the same 0.21 GPU ratio:
18,599.9 MiB available versus 17,181.9 MiB estimated usage plus reserve.
Neither observation is an out-of-memory crash or a demonstrated context
ceiling. Higher GPU-offload estimates were inspected without loading those
profiles; the user then requested 32K. At 32K the estimate was 16,368.8 MiB
host usage with 18,539.3 MiB available, so it passed preflight and loaded.
Its executed fixture contains 524 records and 22,557 tokenizer-reported
prompt tokens before native instructions. An earlier unused 559-record
fixture was reduced to preserve the output reserve within Codex's effective
31,129-token window and 28,825-token compaction threshold for this case.
All BF16 checks use the same weights, q4_0 K/V cache, 0.21 GPU ratio, and
other baseline settings above.

BF16's exact number sequence passed with 5,692 input and 124 output tokens
in 89.779 seconds; first visible text arrived at 62.026 seconds. Its
retrieval turn completed with 28,221 input and 117 output tokens in
327.065 seconds, with first visible text at 295.557 seconds. All five codes
and JSON null for the absent record were correct, but Markdown fences
violated the strict JSON requirement. Neither turn called a native tool.
Minimum sampled free RAM during the successful BF16 load was 4,839.4 MiB,
with 1,041 MiB free VRAM. Across its initial inference runs, minima were
3,513.0 MiB free RAM and 977 MiB free VRAM; no memory guard triggered.

The original BF16 invoice run never produced a final answer. It made ten
provider requests and nine `request_user_input` calls; native Codex returned
`request_user_input is unavailable in Default mode` for those calls. The
external runner interrupted it at 900.251 seconds. This is an incomplete
run under the original integration and test budget, not an observed wrong
arithmetic answer or proof that it would never finish. Last reported usage
before interruption was 66,772 cumulative input and 2,342 output tokens, all
reported as reasoning; that is partial usage across requests, not a single
66K prompt or a complete final token count.

### BF16 invoice rerun with native user-input handling

The user authorized the operator to make clarification decisions and asked
to enable the handler. The separate benchmark extension enables the pinned
binary's `default_mode_request_user_input` feature and answers
`item/tool/requestUserInput` through its native JSON-RPC response. It retains
the real Qode/Codex turn loop, original prompt, temperature zero, medium
effort, 768-output-token per-request cap, profile, and memory guards. It
removes the elapsed-time cutoff for this rerun. A real pinned-native test
with a fake provider first verified answer delivery and continued generation;
a second question verified native interruption while input was pending.
The schema was generated from installed Codex 0.163.0 and checked against
the [official app-server protocol](https://learn.chatgpt.com/docs/app-server).

The real BF16 rerun asked whether to calculate using Python Decimal or
manually. The operator selected manual calculation, reiterating the prompt's
ROUND_HALF_UP rule because execution tools remain disabled. No computed
invoice values were supplied in the answer. Native Codex accepted that
answer and the turn completed after two provider requests in 375.792
seconds, including 49.428 seconds waiting for the operator. First visible
final-answer text arrived at 363.016 seconds. Cumulative usage was 12,277
input and 1,077 output tokens, including 1,021 reasoning tokens.
All four amounts were correct: 74.65, 67.19, 5.54, and 72.73. Fenced JSON
still failed the strict format check. The assisted result stays separate
from the initial interrupted result and cannot replace its unassisted grade.
The rerun's minima were 3,668.1 MiB free RAM and 977 MiB free VRAM.

This handler is enabled in the external benchmark runner. The ordinary
browser application was not changed and still lacks question controls.
Future benchmark runs should inspect native input requests promptly rather
than letting an unavailable-tool loop consume the run. The user authorized
benchmark clarification decisions; command, filesystem, and network
permissions remain separate. Runtime state and each question/answer are
retained under the separate `native-user-input` artifact prefix; its
`assisted-summary.json` records the extension hash and timing.

| Model and tested allocation | Number sequence | Invoice | Long retrieval | Minimum inference headroom, RAM / actual VRAM |
| --- | --- | --- | --- | --- |
| Qwen3.8 27B Q4, 128K | Passed, 106.560 s | Passed, 404.821 s; one unavailable-input detour | Passed, 119,325 input tokens, 1,548.797 s | 5,065.5 / 417 MiB |
| Qwen3.5 9B Q8, 256K | Correct numbers but fenced, 60.587 s | Correct amounts but fenced, 212.578 s | All five codes correct; string-null type error, 239,662 input tokens, 1,842.322 s | 5,518.8 / 115 MiB |
| Qwen3.5 9B BF16, 32K | Passed, 89.779 s | Initial run interrupted at 900.251 s; assisted rerun correct but fenced, 375.792 s including operator wait | All six values correct but fenced, 28,221 input tokens, 327.065 s | 3,513.0 / 977 MiB |

These contexts and profiles differ. The short prompts are matched, but
allocated cache, model weights, generated reasoning, tool detours, and
operator assistance affect timing. The long prompts have different sizes.
Do not turn these observations into a controlled quantization ranking or
standardized quality score. Q4 was the only model to pass all three strict
checks unassisted in this small suite. Large windows completed, but their
near-window prompt latency reached 24-29 minutes before the first visible
answer for Q4 and Q8. No automatic context expansion was implemented.

The external benchmark uses a 1 GiB RAM floor, a 128 MiB load-time
VRAM floor, and two inference samples below 64 MiB VRAM for cancellation.
The initial short cases had a 900-second benchmark budget; near-window
retrieval had 3,600 seconds. These were operator-chosen external test
budgets, not user-requested or Codex/hardware limits. The assisted invoice
rerun removes that elapsed-time limit. Ordinary Qode generation has no total
response deadline.

Evidence directory:
`C:\Users\zheng\Documents\Codex\2026-10-29\codex-context-comparison\`.
Each model has its own subdirectory with the selected profile, estimates,
load telemetry, native sessions, protocol/provider traces, and answers.
The user subsequently requested a 64K fallback if a 128K profile fails to
load, complete, or retrieve correctly. Such retries must preserve the
original 128K observation and label the lower context separately. After the
BF16 128K and 64K preflights were blocked, the user explicitly chose 32K.

Final live check: BF16 remains loaded idle under `qwen3.5-9b@bf16`, at
32,768 context, one slot, queue zero, and no idle TTL. Saved Qode defaults
and model presets are unchanged; the saved `qode` alias is not the loaded
benchmark identifier. No WSL disk compaction or model download/deletion was
performed in this comparison.

## Qwen3.8 27B UD-Q5_K_M context observations

Model key: `qwen3.8-27b@q5_k_m`. Windows LM Studio owns inference. Qode and
Codex CLI 0.163.0 run inside WSL. The model remains stored on Windows.

| Allocated context | Load observation | Completed inference evidence | Limits |
| --- | --- | --- | --- |
| 8,192 | User-loaded instance verified | Direct LM Studio suite: 9/11 main checks passed; two targeted mitigations passed | Four configured slots, sequential requests, MTP on; long inputs did not fill the window |
| 16,384, mmap on | Cancelled at 811.2 MiB free RAM | None from this load attempt | Passed advisory preflight; cancelled before inference under the 1 GiB benchmark RAM floor |
| 16,384, mmap off | Loaded and verified; about 24.4 seconds including setup and checks | Three native Codex checks passed; longest input 11,982 tokens | Single-slot profile below; inference minimum 4,717.1 MiB free RAM and 101 MiB free VRAM; full-window input not tested |
| 32,768, mmap on | Two attempts cancelled by the RAM reserve | No completed 32K prompt | First q8_0 cache/GPU ratio 0.2769230769; second q4_0 cache/ratio 0.3230769231; 1,536 MiB load reserve |
| 65,536 / 131,072 | Not tested for Q5 | None | Do not infer Q5 support from the older Q4 context tests |

The 32K attempts do not establish a hard context ceiling. They used mmap,
and mmap-off loading at 32K has not been tested. The original 8K Codex invoice
pilot was interrupted for the requested context change before a final answer;
it is excluded from answer accuracy counts.

## 2026-10-29: 16K load profile

The first attempt had mmap enabled and started with 17,942.5 MiB available
Windows RAM. It crossed the 1,024 MiB benchmark RAM floor at 7.851 seconds
(811.2 MiB available). SDK cancellation completed, and an empty loaded-model
inventory was verified before a second attempt.

The second attempt changed only mmap in its requested load configuration.
It started with 18,118.3 MiB available RAM and completed. The sampled minimum
during that successful load was 4,528.6 MiB RAM and 183 MiB actual free VRAM.
Other applications were not closed, so this is an observed comparison rather
than an isolated causal experiment.

Verified second-attempt settings:

```json
{
  "contextLength": 16384,
  "maxParallelPredictions": 1,
  "gpu": {"ratio": 0.3230769230769231},
  "evalBatchSize": 512,
  "physicalBatchSize": 128,
  "flashAttention": true,
  "offloadKVCacheToGpu": true,
  "llamaKCacheQuantizationType": "q8_0",
  "llamaVCacheQuantizationType": "q8_0",
  "contextCheckpoints": 0,
  "speculativeDraftMtp": false,
  "speculativeDraftSimple": false,
  "keepModelInMemory": false,
  "tryMmap": false
}
```

The loaded instance reports no idle TTL. This explicit benchmark load does
not edit the saved Qode configuration or LM Studio model presets. The three
subsequent inference checks completed, but VRAM headroom remains small.
Images, simultaneous requests, and larger inference batches were not tested.

## Native Codex test method

The runner uses the project's real `Runtime.chat`, native app-server turns,
and local Responses adapter, not a direct-provider request labeled as Codex.
It uses an isolated source snapshot at `b710ee6`; `runtime.py`, `relay.py`, and
`permissions.py` were verified unchanged against checkout `dcf7d85` before
testing. Native protocol events, provider requests, session IDs, and Windows
resource samples are retained outside Git.

The private runtime has a 16,384-token context, temperature zero, Offline
network mode, read-only permissions, and the existing disabled action-tool
policy. A benchmark instruction asks it to complete fully specified tasks
without clarification or approval. This is recorded because the earlier
8K pilot attempted unsupported `request_user_input` despite a specified task.
Per-case output caps and reasoning efforts are recorded with results.

The exact 25-number sequence passed using 5,636 input tokens and 124 output
tokens, reasoning off, with a 128-token output cap. First visible output
arrived at 72.974 seconds and the native turn completed in 113.228 seconds.
The invoice passed with subtotal 74.65, discounted amount 67.19, tax 5.54,
and total 72.73. It used 5,752 input tokens and 509 output tokens including
469 reasoning tokens, medium effort, with a 768-token output cap. First
visible final-answer output arrived at 230.860 seconds; completion took
244.353 seconds.

The deterministic 160-record lookup passed all five exact code lookups and
returned null for the absent record. It used 11,982 input tokens and 81
output tokens, reasoning off, with a 256-token output cap. First visible
output arrived at 157.397 seconds; completion took 185.914 seconds. The input
includes native instructions and the document, not 11,982 document-only
tokens. Codex reported an effective context window of 15,564 tokens within
the configured 16,384 window. This is not a test of a full 16K input.

| Check | Result | Input tokens | Output tokens (reasoning included) | First final-answer text, seconds | Completion, seconds |
| --- | --- | ---: | ---: | ---: | ---: |
| Exact 25-number sequence | Passed | 5,636 | 124 (0 reasoning) | 72.974 | 113.228 |
| Invoice rounding, medium reasoning | Passed | 5,752 | 509 (469 reasoning) | 230.860 | 244.353 |
| 160-record lookup and abstention | Passed | 11,982 | 81 (0 reasoning) | 157.397 | 185.914 |

Each check used one provider request, completed its native turn, and did not
call an action tool. Approximate output rates measured between first and
last native output events were 3.116, 3.006, and 2.887 tokens/second,
respectively. These are client stream estimates, not server-reported decoder
rates. End-to-end rates including prompt processing were 1.095, 2.083, and
0.436 total output tokens/second; the invoice count includes reasoning.

Across inference, minimum sampled available Windows RAM was 4,717.1 MiB;
minimum sampled actual GPU free memory was 101 MiB.
No resource guard, timeout, context compaction, or tool call interrupted
these turns. Final `lms ps --json` verified the Q5 instance idle, queue zero,
one slot, 16,384 context, and no idle TTL. It was left loaded for the user.

The first two turns each included approximately 5.6K-5.8K native instruction and
prompt tokens. These timings include prompt processing, reasoning where
enabled, and native lifecycle overhead. They are not directly comparable
with short direct-provider requests or with the older MTP-enabled 8K load.

The benchmark uses native interruption at a 1 GiB available-RAM floor,
two sampled GPU-free readings below 64 MiB, or a 900-second case budget.
These limits apply only to the external benchmark. Ordinary Qode generation
retains its unlimited total response duration. GPU samples use actual
`memory.free`; estimates and whole-system observations are not isolated
per-model memory measurements.

## Evidence

Detailed scripts and raw artifacts are outside Git:

- `C:\Users\zheng\Documents\Codex\2026-10-29\qwen38-q5-smoke\`: direct 8K checks.
- `C:\Users\zheng\Documents\Codex\2026-10-29\qwen38-q5-codex\`: interrupted native 8K pilot and cancelled 32K loads.
- `C:\Users\zheng\Documents\Codex\2026-10-29\qwen38-q5-16k\`: 16K estimates, both load attempts, verified configuration, and native test traces.

The first 16K load evidence is under `attempt-1-mmap/`. The successful load
uses `load-resources.json` and `loaded-16k-sdk.json`. Native inference evidence
uses the `native-16k` prefix; `summary.json` contains the reviewed metrics
and answers. Files may contain the synthetic prompts and
model replies; ordinary user chats are not included.
