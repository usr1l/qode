# Model benchmark reference

| Reference | Value |
| --- | --- |
| Updated | 2026-11-10 (America/New_York) |
| Test machine | Intel i9-14900HX; 32 GB RAM; RTX 4070 Laptop, 8 GB VRAM |
| Inference paths | Windows LM Studio; October 29: Qode Runtime.chat and Codex CLI 0.163.0 in WSL. October 31: standalone LM Studio SDK 2.0.0 requests from WSL. November 6 and 10: direct Chat Completions and native DeepSeek headless tasks through Qode's relay. |
| Editable data | [Profiles](benchmarks/profiles.csv), [individual runs](benchmarks/runs.csv), [concurrency batches](benchmarks/concurrency_batches.csv), [context attempts](benchmarks/context_attempts.csv), [published benchmarks](benchmarks/published_benchmarks.csv) |
| Adding results | [File format and append instructions](benchmarks/README.md) |
| Detailed history | [Original test notes and evidence locations](benchmarks/2026-10-29-notes.md) |

## November 10 reasoning caps and batch checks

Qode screened Off and 64, 128 and 256 reasoning-token caps on the six installed
chat weight variants. The requests used LM Studio Chat Completions, temperature
0.1, seed 42 and a total output limit of 768 tokens. Each arm answered two fixed
fixtures, a modular arithmetic question and a five-job schedule. A JSON schema
constrained each final answer to four choices. The grade required the exact
answer and normal completion. Arm order was rotated by model and reversed
between fixtures. This is a single observation per arm and task, with potential
prompt-cache reuse. It measures performance on these fixtures.

The CUDA backend was LM Studio 2.41.0 with llama.cpp `b49650adb`. A direct
compatibility probe verified that `thinking_budget_tokens` applies the cap and
allows visible generation to continue. The endpoint accepted
`reasoning_effort: "medium"` for On and `"none"` for Off. An explicit
`reasoning_effort: "on"` was rejected, and `reasoning_budget`,
`thinking_budget` and `thinking_token_budget` did not impose the tested cap.
Q4's graded descriptor accepted Low and Extra High. Both short compatibility
probes ended at the total output limit.

The batch pairs came from the six-model profile review in commit `8017477`.
That report includes the isolated Q8 batch sweep and measured configurations
for all six models. In the isolated sweep, median cold prefill for about 3,500
input tokens fell from 46.701 seconds at 512/128 to 7.167 at 1024/1024 with the
same 8% GPU offload. The current copy checks used the reviewed batch pairs,
roughly 1,770 input tokens, and Off. Time to first text includes client,
transport and provider work. These checks validate serving at the pairs shown
below. For the other variants, the profile review changed multiple load
parameters, so its results describe the combined configurations.

The Q5 64K profile was declined before allocation with 18.45 GiB free RAM
against a 19.63 GiB prior measured-cost threshold including the reserve. The
8K comparison preserved the batch pair and the other reviewed load settings.
The RAM and VRAM floors during inference were 2 and 0.5 GiB.

Each result cell gives exact answers out of two and median request wall time
in seconds. First text is the separate copy sample for that load configuration.

| Model | Context | Eval/physical batch | Copy first text | Off | 64 | 128 | 256 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen3.5 9B Q8_K_XL | 128K | 1024/1024 | 2.85 s | 0/2, 2.7 s | 0/2, 12.7 s | 0/2, 24.1 s | 1/2, 44.6 s |
| Qwen3.5 9B Q6_K | 128K | 1024/1024 | 1.59 s | 0/2, 1.3 s | 0/2, 5.6 s | 0/2, 9.5 s | 1/2, 18.1 s |
| Qwen3.5 9B BF16 | 32K | 1024/1024 | 5.13 s | 0/2, 3.2 s | 0/2, 16.8 s | 0/2, 30.3 s | 1/2, 56.7 s |
| Qwen3.8 9B distill Q8_0 | 64K | 2048/1024 | 2.08 s | 0/2, 1.4 s | 0/2, 6.6 s | 0/2, 11.3 s | 2/2, 21.7 s |
| Qwen3.8 27B UD-Q4_K_M | 64K | 1024/1024 | 6.66 s | 0/2, 4.3 s | 0/2, 18.7 s | 1/2, 33.4 s | 1/2, 61.7 s |
| Qwen3.8 27B UD-Q5_K_M | 8K | 1024/1024 | 6.98 s | 0/2, 4.5 s | 1/2, 22.9 s | 1/2, 40.5 s | 1/2, 74.9 s |

All 36 capped requests used exactly the selected reasoning cap and produced a
complete answer. All 12 Off requests reported zero reasoning tokens. The distill
at 256 was the only arm to solve both fixtures. The three Qwen3.5 variants solved
the schedule at 256. Q4 solved the schedule at 128 and the arithmetic at 256.
All three Q5 caps solved the arithmetic and missed the schedule. The Q5
minimum sampled margins were 2.199 GiB RAM and 1.569 GiB VRAM.

In a separate Q8 pilot at a total output limit of 384, the capped arithmetic
requests spent the remaining output on visible derivation and hit the total
limit. The uncapped Q8 arithmetic control in the structured screen spent all
768 generated tokens on reasoning over 122.89 seconds and emitted no answer.
The structured results do not establish accuracy on free-form, tool-based, long
context or concurrent workloads. The UI offers the tested budgets as numeric
choices and accepts a custom cap. The model-specific results provide evidence for
choosing a value for a similar task.

Raw request records, load snapshots, guard samples, scripts and the full CSV
are under `~/outputs/qode-reasoning-presets-2026-11-10/`. The final Q8 reload
matched the initial SDK load configuration and returned to idle with zero queued
requests and no unresolved reservations. The saved configuration hash matched.

## November 6 efficiency audit

The [Qode/Codex efficiency audit](EFFICIENCY_AUDIT.md) records controlled native
terminal/web composition tests, live Qwen 3.5 9B Q6_K cache and tool probes, and
request-level thinking controls. It includes a prioritized implementation
experiment plan. The same loaded 128K, eight-slot, GPU 0.3 instance remained in
place; no model setting was saved or load/concurrency benchmark rerun.

Three identical 1,874-token requests each reevaluated all input, while several
native tool continuations reused most previous tokens. Five native smoke turns
passed, including a two-assertion repair in 139.355 seconds across six model
requests. Three direct simple tasks completed with thinking disabled; their
default-thinking counterparts exhausted a 256-token cap without visible answers.
These are bounded observations, not a general quality ranking or a completed-
answer speedup against Codex. Earlier measurements below remain historical.

## Qwen3.5 9B Q6_K: context and concurrency, 2026-10-31

Four concurrent requests completed with 65,536 tokens configured per slot;
three completed with 131,072 configured per slot. Those concurrent tests used
8,193-8,194 actual input tokens per request. A separate single request processed
all 130,050 input tokens and returned the correct beginning, middle and end
markers plus the arithmetic result. Multiple simultaneously full 64K or 128K
histories remain unverified. These are working tested configurations, not
absolute hardware limits or guarantees under other application loads.

| Test definition | Recorded value |
| --- | --- |
| Weights | `unsloth/Qwen3.5-9B-GGUF/Qwen3.5-9B-Q6_K.gguf`; standard Q6_K, not UD-Q6_K_XL |
| File / package size | 7,458,301,152 bytes of weights; 9,282,363,168-byte LM Studio package including the shared vision projector. Neither is a runtime RAM requirement |
| Fixture | `qode-concurrent-ledger-v1`: distinct synthetic archives; exact JSON with thread ID, three retrieval markers and an arithmetic sum |
| Execution scope | Direct SDK 2.0.0; no agent tools or native Codex instructions. This does not verify the built-in Qode chat or an external coding harness |
| Context | 64K = 65,536; 128K = 131,072 tokens per slot, including output. Unified KV cache disabled; engine logs confirm slot counts and per-slot windows |
| Load settings | Q8 K/V cache, Flash Attention and GPU KV offload enabled; evaluation/physical batches 512/128. mmap, MTP, separate drafting, context checkpoints and keep-in-memory disabled; no idle TTL |
| Prediction settings | Temperature 0; thinking disabled; `stopAtLimit`; 128 or 192 output-token cap, recorded per request. No total generation deadline |
| Resource stops | Cancel at sampled host RAM below 3 GiB, free VRAM below 192 MiB, or system commit above 94%. Also monitor sustained page input with low RAM. These are operator thresholds, not observed OOM limits |
| Estimate limitations | The SDK estimates did not predict observed VRAM closely. Some loads proceeded after a conservative RAM warning using preceding measured loads and the same live cancellation thresholds |
| Version / dates | SDK version captured; backend build not captured in these artifacts. October 31 local time corresponds to November 1 UTC in raw event timestamps |
| Evidence | [CSV conventions and local evidence roots](benchmarks/README.md); raw requests, results and telemetry remain outside Git |

All completed requests below passed the fixture's exact JSON, retrieval and
arithmetic checks. Rates are SDK-reported per-request generation rates. During
concurrent work, other requests' prompt processing can delay token streams;
these rates are not isolated GPU decoding throughput.

| Window / slots / GPU ratio | Actual input tokens per request | Passed | Batch seconds: client monotonic / controller wall | SDK tok/s per request | Minimum free RAM (GiB) / VRAM (MiB) |
| --- | --- | --- | --- | --- | --- |
| 64K / 1 / 0.50 | 514 | 1/1 | 5.281 / 7.862 | 13.486 | 9.748 / 468 |
| 64K / 2 / 0.40 | 514 | 2/2 | 8.694 / 8.693 | 8.860-8.861 | 8.608 / 476 |
| 64K / 4 / 0.20 | 514 | 4/4 | 21.284 / 23.932 | 3.781-4.884 | 4.987 / 908 |
| 64K / 5 / 0.20 | 514 | 5/5 | 25.209 / 27.891 | 2.727-4.132 | 4.281 / 228 |
| 64K / 4 / 0.20 | 8,193-8,194 | 4/4 | 183.337 / 194.301 | 0.386-5.198 | 7.317 / 910 |
| 128K / 1 / 0.35 | 514 | 1/1 | 6.276 / 6.276 | 10.949 | 10.547 / 1,094 |
| 128K / 1 / 0.35 | 130,050 | 1/1 | 594.259 / 631.381 | 2.661 | 10.169 / 950 |
| 128K / 2 / 0.20 | 514 | 2/2 | 11.758 / 11.757 | 7.033-7.152 | 8.142 / 752 |
| 128K / 2 / 0.20 | 8,193-8,194 | 2/2 | 91.579 / 98.124 | 1.157-6.008 | 8.191 / 752 |
| 128K / 3 / 0.15 | 514 | 3/3 | 16.703 / 16.701 | 5.561-5.745 | 5.523 / 574 |
| 128K / 3 / 0.15 | 8,193-8,194 | 3/3 | 146.878 / 158.282 | 0.564-5.161 | 5.403 / 572 |

| Stopped attempt | Observation | Interpretation |
| --- | --- | --- |
| 64K, 4 slots, GPU 0.30, short requests | 152 MiB free VRAM; all four requests acknowledged cancellation before output | Operator VRAM stop; the GPU 0.20 retry completed |
| 64K, 5 slots, GPU 0.15, near-full prompts | Five 64,512-token prompts prepared; three engine transport errors and two acknowledged cancellations after 305.311 s controller wall time | No completed answer and no memory-guard trigger. Last reported progress reached 54,784 tokens for one request; preparing or admitting a prompt does not establish full processing |
| 64K, 5 slots, GPU 0.15, 8K prompts | 2.833 GiB available RAM; all five requests acknowledged cancellation | The earlier five-slot short pass did not establish stability for larger work |
| 64K, 6 slots, GPU 0.15, load | 2.808 GiB available RAM; load cancelled | Operator RAM stop; no inference test |
| 128K, 4 slots, GPU 0.10, load | 180 MiB free VRAM; load cancelled | Operator VRAM stop; no inference test |

The engine error was `Engine protocol predict request failed: fetch failed`.
A transport timeout was suspected, but its cause was not established. The raw
near-64K batch's aggregate `cancelled` status includes three requests with unknown
SDK outcomes; subsequent engine logs showed all slots released. Those requests
remain incomplete in the records.

Client monotonic and controller wall clocks disagreed in several runs. Both are
retained rather than combined. For the near-128K case, controller monotonic time
was 594.257 s, close to the client's 594.259 s, while SDK total time was 629.921 s.
The monotonic clocks share the WSL clock source; the cause of the difference
remains unresolved. SDK rates here differ in source and definition from the
older native-stream estimates below.

Stream overlap and interleaved fragments establish overlapping responses, not
simultaneous GPU execution. GPU ratios and background memory availability changed
between profiles, so these are not controlled concurrency-scaling measurements.
Headroom is sampled whole-host RAM and GPU memory, with brief peaks potentially
missed. Windows paging counters are host-wide; transient activity cannot be
attributed solely to the model, and the tests do not establish an absence of paging.
One synthetic fixture per case does not establish general model accuracy.

At the end of this batch, the observed idle instance was
`qwen35-q6-128k-test`, with three 131,072-token slots, GPU ratio 0.15 and Q8 KV.
That is a historical snapshot; saved application defaults were unchanged.

## 2026-10-29 native Codex profiles and recorded inventory

| Model / weights | Package size | Allocated / effective context | GPU ratio | K/V cache | Minimum free RAM / VRAM during inference |
| --- | --- | --- | --- | --- | --- |
| Qwen3.8 27B UD-Q4_K_M | 17.39 GB | 131,072 / 124,518 | 0.270 | q4_0 | 4.95 GiB / 417 MiB |
| Qwen3.8 27B UD-Q5_K_M | 20.70 GB | 16,384 / 15,564 | 0.323 | q8_0 | 4.61 GiB / 101 MiB |
| Qwen3.5 9B UD-Q8_K_XL | 14.80 GB | 262,144 / 249,036 | 0.210 | q4_0 | 5.39 GiB / 115 MiB |
| Qwen3.5 9B BF16 | 19.74 GB | 32,768 / 31,129 | 0.210 | q4_0 | 3.43 GiB / 977 MiB |
| Nomic Embed Text v1.5 Q4_K_M | 84.1 MB | Not tested | Not tested | Not tested | Not measured |

| Profile detail | Recorded value |
| --- | --- |
| Historical inventory | Four chat weight files and one embedding model, verified with lms ls --json on 2026-10-30. The later Q6_K download and tests are recorded above |
| Preset alias | harnessbench20261023/qwen38-27b-ud-q4-medium references the same Q4 weights; it is not another model |
| Package sizes | LM Studio totals include supporting files; disk sizes are not RAM requirements. Shared vision projectors are not extra copies for each quant |
| Advertised context | 262,144 tokens for all four Qwen files; Nomic metadata reports 2,048. Nomic's original 8,192-token context requires extension and is locally untested ([source](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5-GGUF#description)) |
| Shared October 29 inference settings | Temperature 0; one slot; sequential requests; Flash Attention and GPU KV offload on; evaluation/physical batches 512/128 |
| Shared October 29 load settings | mmap, MTP and separate drafting off; context checkpoints 0; keepModelInMemory false; no idle TTL |
| Native permissions | Offline; read-only; action tools disabled. Native question handler enabled only for the assisted BF16 retry |
| Saved application settings | 32K default context remains unchanged; no automatic context expansion |
| Memory figures | Sampled whole-system headroom, not isolated model consumption or minimum hardware requirements |

## October 29: short number-sequence test

| Model / context | Input / output tokens | First answer (s) | Output (tok/s) | Total (s) | Strict result |
| --- | --- | --- | --- | --- | --- |
| Qwen3.8 Q4 / 128K | 5,691 / 124 | 67.843 | 3.242 | 106.560 | Pass |
| Qwen3.8 Q5 / 16K | 5,636 / 124 | 72.974 | 3.116 | 113.228 | Pass |
| Qwen3.5 Q8 / 256K | 5,691 / 128 | 40.635 | 6.446 | 60.587 | Fail: correct numbers, fenced output |
| Qwen3.5 BF16 / 32K | 5,692 / 124 | 62.026 | 4.533 | 89.779 | Pass |

## October 29: invoice reasoning test

| Model / context | Input / output (reasoning) | Requests | First answer (s) | Total (s) | Strict result |
| --- | --- | --- | --- | --- | --- |
| Qwen3.8 Q4 / 128K | 12,129 / 674 (634) | 2 | 392.188 | 404.821 | Pass |
| Qwen3.8 Q5 / 16K | 5,752 / 509 (469) | 1 | 230.860 | 244.353 | Pass |
| Qwen3.5 Q8 / 256K | 12,260 / 916 (878) | 2 | 206.100 | 212.578 | Fail: correct amounts, fenced JSON |
| Qwen3.5 BF16 / 32K, original | Final usage unavailable | 10 | No final answer | 900.251 | Interrupted |
| Qwen3.5 BF16 / 32K, assisted | 12,277 / 1,077 (1,021) | 2 | 363.016 | 375.792 | Fail: correct amounts, fenced JSON |

| Invoice detail | Value |
| --- | --- |
| Correct amounts in every completed answer | Subtotal 74.65; after discount 67.19; tax 5.54; total 72.73 |
| Q4 and Q8 tool detours | Each attempted one unavailable native request_user_input call before completing |
| Original BF16 interruption | 10 provider requests; 9 unavailable-input calls; external benchmark stopped at 900.251 s |
| Original BF16 partial usage | 66,772 cumulative input; 2,342 output, all reasoning; 54,060 cached input. Final counts unavailable |
| Assisted BF16 retry | One manual-versus-Python question; manual selected with original rounding rule; no computed answers supplied. Total includes 49.428 s operator wait; no elapsed cutoff |
| Assisted retry memory | 3,668.1 MiB minimum free RAM; 977 MiB free VRAM |
| Approximate invoice stream rates | Q4 2.009; Q5 3.006; Q8 5.273; assisted BF16 3.414 tok/s. Includes reasoning and gaps between requests; assisted rate also spans operator wait |

## October 29: long-input retrieval test

| Model / context | Records | Input / output tokens | First answer (s) | Output (tok/s) | Total (s) | Strict result |
| --- | --- | --- | --- | --- | --- | --- |
| Qwen3.8 Q4 / 128K | 2,657 | 119,325 / 103 | 1,443.800 | 0.991 | 1,548.797 | Pass |
| Qwen3.8 Q5 / 16K | 160 | 11,982 / 81 | 157.397 | 2.887 | 185.914 | Pass |
| Qwen3.5 Q8 / 256K | 5,472 | 239,662 / 127 | 1,758.336 | 1.527 | 1,842.322 | Fail: missing record is string "null"; 5/6 fields |
| Qwen3.5 BF16 / 32K | 524 | 28,221 / 117 | 295.557 | 3.763 | 327.065 | Fail: all six values correct, fenced JSON |

| Check | Result |
| --- | --- |
| Present-record retrieval | All four models found all five requested codes |
| Absent-record handling | Q4, Q5 and BF16 returned JSON null; Q8 returned the string "null" |
| Strict checks across the three tasks | Q4 3/3; Q5 3/3; Q8 0/3; BF16 1/2 completed unassisted, plus one interrupted invoice. Assisted invoice also failed strict formatting |
| Large-window latency | First answer took 24m 04s for Q4 at 119,325 input tokens and 29m 18s for Q8 at 239,662 input tokens |
| Coverage of this native batch | Single synthetic run per case/profile; contexts and load settings differ. No standardized local quality score, full coding-agent evaluation, vision test, or concurrency comparison in this batch. The later direct-SDK concurrency tests use a separate fixture |

## October 29: load and context observations

| Model / allocation | Observation | Measured evidence / remaining coverage |
| --- | --- | --- |
| Q4 / 128K | Loaded; all three strict checks passed | Selected ratio 0.27: load minimum 6,107.8 MiB RAM / 503 MiB VRAM; operation 27.541 s. Earlier ratio 0.310546875 left 141 MiB VRAM and was replaced before inference |
| Q5 / 8K, historical direct-server test | 9/11 main checks passed; two targeted mitigations passed | MTP on; four configured slots but sequential requests. Excluded from the Codex run comparison |
| Q5 / 16K, mmap on | Load cancelled | 811.2 MiB free RAM crossed the external 1,024 MiB floor |
| Q5 / 16K, mmap off | Loaded; all three strict checks passed | Load minimum 4,528.6 MiB RAM / 183 MiB VRAM; operation 24.406 s |
| Q5 / 32K, mmap on | Two loads cancelled by RAM reserve | q8_0 cache at ratio 0.2769230769; q4_0 cache at ratio 0.3230769231; 1,536 MiB load reserve |
| Q5 / 32K mmap off; 64K; 128K | Not tested | Cancelled mmap-on loads do not establish a fixed context ceiling |
| Q8 / 256K | Loaded; all three turns completed | Load minimum 7,729.8 MiB RAM / 177 MiB VRAM; operation 26.249 s. Ratios 0.23 and 0.21 both left about 177-179 MiB VRAM |
| BF16 / 128K | Blocked before load by external RAM reserve | 18,661.1 MiB available versus 18,808.1 MiB estimated host use + 2,048 MiB reserve |
| BF16 / 64K | Blocked before load by external RAM reserve | 18,599.9 MiB available versus 17,181.9 MiB estimated host use + 2,048 MiB reserve |
| BF16 / 32K | Loaded; two original turns and assisted retry completed | 18,539.3 MiB available versus 16,368.8 MiB estimate + 2,048 MiB reserve. Load minimum 4,839.4 MiB RAM / 1,041 MiB VRAM; operation 24.121 s |

| October 29 timing / test setting | Value |
| --- | --- |
| Per-request effort and output cap | Numbers: none / 128; invoice: medium / 768; retrieval: none / 256 tokens |
| Reported token counts | Include native instructions; multi-request invoice totals are cumulative. Output includes reasoning; partial interrupted usage remains separate |
| Output tok/s | Client-stream estimate between first and last native output deltas; excludes initial waiting. Not server-reported decoding throughput |
| Load operation times | Include setup/checks and, where applicable, unloading the previous model |
| Original external time budgets | 900 s short cases and Q5 retrieval; 3,600 s later large-context retrieval. Assisted BF16 retry has no elapsed cutoff; normal Qode generation has no total deadline |
| External resource guards | Inference: 1 GiB free RAM floor, two VRAM samples below 64 MiB. Comparison preflight: 2,048 MiB host / 512 MiB GPU reserve; load VRAM floor 128 MiB |

## Published benchmark references

| Benchmark | Qwen3.8 27B checkpoint | Qwen3.5 9B checkpoint |
| --- | --- | --- |
| GPQA Diamond | 89.2 | 81.7 |
| IFBench | 79.5 | 64.5 |
| LiveCodeBench v6 | 90.3 | 65.6 |
| SWE-bench Pro | 61.7 | Not reported |
| Terminal Bench 2.1 (Terminus) | 73.0 | Not reported |
| HLE | 30.8 | Not reported |
| MMLU-Pro | Not reported | 82.5 |
| LongBench v2 | Not reported | 55.2 |
| BFCL-V4 | Not reported | 66.1 |
| IFEval | Not reported | 91.5 |
| AA-LCR | Not reported | 63.0 |
| HMMT Feb 25 | Not reported | 83.2 |
| Primary source | [Qwen model card](https://huggingface.co/Qwen/Qwen3.8-27B#benchmark-results) | [Qwen model card](https://huggingface.co/Qwen/Qwen3.5-9B#benchmark-results) |

| Published reference scope | Qualification |
| --- | --- |
| Checkpoint scores | Reference scores for model families behind the recorded weights; not measured scores for these local Q4, Q5, Q6, Q8 or BF16 GGUF files |
| SWE-bench Pro 61.7 | Claude Code harness, temperature 1.0, top_p 0.95, 256K context, corrected tasks; not an unmodified cross-harness comparison |
| HLE 30.8 | GPT-4o judge; card does not identify this row as a no-tools result |
| Other rows | Per-row inference settings are not fully disclosed; missing values mean absent from the reviewed card |

| Additional published data | Value | Scope / source |
| --- | --- | --- |
| Qwen3.5 9B UD-Q8_K_XL, coding KL | 0.001 | [Independent quantization experiment](https://localbench.substack.com/p/qwen-3-5-9b-gguf-quality-benchmark); lower is closer to BF16 token distributions |
| Qwen3.5 9B UD-Q8_K_XL, long-document KL | 0.288 | Same experiment; about 250K tokens across six categories; fidelity measurements, not task accuracy |
| Nomic Embed Text v1.5, MTEB at 768 dimensions | 62.28 | [Original reference model](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5#adjusting-dimensionality); local Q4 version untested |
| Nomic Embed Text v1.5 Q4_K_M, embedding MSE | 0.000242 | [Official GGUF card](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5-GGUF#provided-files); relative to Sentence Transformers output |
