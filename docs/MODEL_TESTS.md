# Model benchmark reference

| Reference | Value |
| --- | --- |
| Updated | 2026-10-30; local test batch 2026-10-29 |
| Test machine | Intel i9-14900HX; 32 GB RAM; RTX 4070 Laptop, 8 GB VRAM |
| Inference path | Windows LM Studio; Qode Runtime.chat and Codex CLI 0.163.0 in WSL |
| Editable data | [Profiles](benchmarks/profiles.csv), [individual runs](benchmarks/runs.csv), [context attempts](benchmarks/context_attempts.csv), [published benchmarks](benchmarks/published_benchmarks.csv) |
| Adding results | [File format and append instructions](benchmarks/README.md) |
| Detailed history | [Original test notes and evidence locations](benchmarks/2026-10-29-notes.md) |

## Installed models and tested profiles

| Model / weights | Package size | Allocated / effective context | GPU ratio | K/V cache | Minimum free RAM / VRAM during inference |
| --- | --- | --- | --- | --- | --- |
| Qwen3.8 27B UD-Q4_K_M | 17.39 GB | 131,072 / 124,518 | 0.270 | q4_0 | 4.95 GiB / 417 MiB |
| Qwen3.8 27B UD-Q5_K_M | 20.70 GB | 16,384 / 15,564 | 0.323 | q8_0 | 4.61 GiB / 101 MiB |
| Qwen3.5 9B UD-Q8_K_XL | 14.80 GB | 262,144 / 249,036 | 0.210 | q4_0 | 5.39 GiB / 115 MiB |
| Qwen3.5 9B BF16 | 19.74 GB | 32,768 / 31,129 | 0.210 | q4_0 | 3.43 GiB / 977 MiB |
| Nomic Embed Text v1.5 Q4_K_M | 84.1 MB | Not tested | Not tested | Not tested | Not measured |

| Profile detail | Recorded value |
| --- | --- |
| Inventory | Four chat weight files and one embedding model, verified with lms ls --json on 2026-10-30 |
| Preset alias | harnessbench20261023/qwen38-27b-ud-q4-medium references the same Q4 weights; it is not another model |
| Package sizes | LM Studio totals include supporting files; disk sizes are not RAM requirements. Shared vision projectors are not extra copies for each quant |
| Advertised context | 262,144 tokens for all four Qwen files; Nomic metadata reports 2,048. Nomic's original 8,192-token context requires extension and is locally untested ([source](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5-GGUF#description)) |
| Shared inference settings | Temperature 0; one slot; sequential requests; Flash Attention and GPU KV offload on; evaluation/physical batches 512/128 |
| Shared load settings | mmap, MTP and separate drafting off; context checkpoints 0; keepModelInMemory false; no idle TTL |
| Native permissions | Offline; read-only; action tools disabled. Native question handler enabled only for the assisted BF16 retry |
| Saved application settings | 32K default context remains unchanged; no automatic context expansion |
| Memory figures | Sampled whole-system headroom, not isolated model consumption or minimum hardware requirements |

## Short number-sequence test

| Model / context | Input / output tokens | First answer (s) | Output (tok/s) | Total (s) | Strict result |
| --- | --- | --- | --- | --- | --- |
| Qwen3.8 Q4 / 128K | 5,691 / 124 | 67.843 | 3.242 | 106.560 | Pass |
| Qwen3.8 Q5 / 16K | 5,636 / 124 | 72.974 | 3.116 | 113.228 | Pass |
| Qwen3.5 Q8 / 256K | 5,691 / 128 | 40.635 | 6.446 | 60.587 | Fail: correct numbers, fenced output |
| Qwen3.5 BF16 / 32K | 5,692 / 124 | 62.026 | 4.533 | 89.779 | Pass |

## Invoice reasoning test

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

## Long-input retrieval test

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
| Coverage | Single synthetic run per case/profile; contexts and load settings differ. No standardized local quality score, full coding-agent evaluation, vision test, or concurrency comparison |

## Load and context observations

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

| Timing / test setting | Value |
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
| Checkpoint scores | Reference scores for model families behind the installed weights; not measured scores for these local Q4, Q5, Q8 or BF16 GGUF files |
| SWE-bench Pro 61.7 | Claude Code harness, temperature 1.0, top_p 0.95, 256K context, corrected tasks; not an unmodified cross-harness comparison |
| HLE 30.8 | GPT-4o judge; card does not identify this row as a no-tools result |
| Other rows | Per-row inference settings are not fully disclosed; missing values mean absent from the reviewed card |

| Additional published data | Value | Scope / source |
| --- | --- | --- |
| Qwen3.5 9B UD-Q8_K_XL, coding KL | 0.001 | [Independent quantization experiment](https://localbench.substack.com/p/qwen-3-5-9b-gguf-quality-benchmark); lower is closer to BF16 token distributions |
| Qwen3.5 9B UD-Q8_K_XL, long-document KL | 0.288 | Same experiment; about 250K tokens across six categories; fidelity measurements, not task accuracy |
| Nomic Embed Text v1.5, MTEB at 768 dimensions | 62.28 | [Original reference model](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5#adjusting-dimensionality); local Q4 version untested |
| Nomic Embed Text v1.5 Q4_K_M, embedding MSE | 0.000242 | [Official GGUF card](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5-GGUF#provided-files); relative to Sentence Transformers output |
