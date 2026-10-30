# Local model tests

These are measurements from the 32 GB RAM, RTX 4070 Laptop 8 GB VRAM system.
They are small synthetic checks, not standardized model-quality scores.
Record the serving profile and actual input size with each observation.
Allocating a context window does not establish accuracy throughout that window.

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
