# Sampling and completed-task time

Measured 2026-11-06 with Qwen3.5-9B Q6_K and DeepSeek Harness 0.2.1-rc.5.
Private evidence is under `~/outputs/qode-response-efficiency/`.

## Temperature 0.1 versus 0.6: native coding screen

Both arms use the identical immutable Coding revision `a19d9c8`, logical context
16384, maximum output 2048 and default reasoning. The loaded model retains
physical context 32768, one checkpoint, GPU ratio 0.3, eight slots, unified Q8 KV
and evaluation/physical batches 512/128. Only the per-chat temperature differs.
Every captured request confirmed the intended temperature and output allowance.
The initial schema contains the same fifteen tools in both arms.

This is a temperature-only experiment. The publisher's
[coding-thinking sampler recommendation](https://huggingface.co/Qwen/Qwen3.5-9B/blob/c202236235762e1c871ad0ccb60c8ee5ba337b9a/README.md)
also specifies other sampler values; this screen does not test that full combination.
The earlier zero-temperature screen and its rejection remain recorded in the
[experiment ledger](../EFFICIENCY_EXPERIMENTS.md).

Each task uses three counterbalanced pairs and a fresh private native session.
Repair assertions are independent of the model. Read/edit/test tasks must read
both supplied files, modify only `calc.py`, preserve the supplied tests and run
the real test command. A claimed success or an echoed marker cannot substitute
for execution. Narrowly recognized Python bytecode caches are allowed.

| Task | Pair | Temperature 0.1 seconds / requests | Temperature 0.6 seconds / requests | Time reduction at 0.6 |
| --- | ---: | ---: | ---: | ---: |
| Repair | 1 | 105.639 / 4 | 86.322 / 4 | 18.3% |
| Repair | 2 | 120.607 / 5 | 125.944 / 5 | -4.4% |
| Repair | 3 | 106.535 / 4 | 89.745 / 4 | 15.8% |
| Read/edit/test | 1 | 101.610 / 4 | 99.519 / 4 | 2.1% |
| Read/edit/test | 2 | 108.864 / 4 | 96.084 / 4 | 11.7% |
| Read/edit/test | 3 | 102.230 / 4 | 106.896 / 4 | -4.6% |

All twelve turns passed. Temperature 0.6 was faster in four pairs and slower in
two. Total time decreased from 645.485 to 604.510 seconds, a 6.3% reduction.
Both arms used 25 requests. Reported completion-token totals were 3583 and 3298;
output-length variation is part of this comparison. These results do not show
faster per-token hardware throughput or fewer model rounds.

Total reported input was 95970/95999 tokens for 0.1/0.6, respectively. These sums
include reused input, not only newly evaluated tokens. The backend log rotated
from `.2.log` to `.3.log` during the matrix; the frozen runner was not changed.
Relay-observed times, usage and completion outcomes remained available. Missing
old-path backend timing rows are not inferred from token totals.

Minimum sampled free RAM/VRAM were 4.040/2.449 GiB at 0.1 and 4.062/2.476 GiB
at 0.6. No resource guard stopped a turn. The user had freed host memory before
this block; other host activity remained uncontrolled. Final cleanup verified
the same instance idle, queue zero, no reservations and the original saved
configuration hash.

Decision at this checkpoint: the native coding screen passed, but no default
has changed. The observed gain is below the preferred 20% task-time target and
comes from two repeated tasks. Arithmetic, multi-step calculation, extraction
and tool-call accuracy must pass before considering a broader sampling change.
Combined held-out verification also remains open. No finite suite guarantees
unchanged accuracy across arbitrary tasks.

Evidence: `sampling_native/temperature06-coding32k-a/`, including its original
plan, runner hashes, every native trace, resource samples and cleanup record;
`sampling_native/temperature06-coding32k-review.json` contains all six paired
calculations. The broader direct quality and tool plans are
`e03/publisher-temperature-{quality,tools}-plan.json`. They retain three paired
repetitions per case and the original strict graders, with no retries.
