# Sampling and completed-task time

Measured 2026-11-06 and 2026-11-07 with Qwen3.5-9B Q6_K and DeepSeek Harness 0.2.1-rc.5.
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

The native coding screen passed. The broader direct screen below also passed,
but the small, mixed native gain does not justify replacing the default. No
finite suite guarantees unchanged accuracy across arbitrary tasks.

Evidence: `sampling_native/temperature06-coding32k-a/`, including its original
plan, runner hashes, every native trace, resource samples and cleanup record;
`sampling_native/temperature06-coding32k-review.json` contains all six paired
calculations. The broader direct quality and tool plans are
`e03/publisher-temperature-{quality,tools}-plan.json`. They retain three paired
repetitions per case and the original strict graders, with no retries.

## Completed direct quality and tool-call screen

The eighteen direct quality requests retained default reasoning, 2048 output
tokens and the same physical configuration. Three counterbalanced pairs per
fixture compared only temperature. Every original strict grade passed, with
no retry, truncation or resource stop.

| Fixture | Passed at 0.1 / 0.6 | Total seconds at 0.1 | Total seconds at 0.6 | Time reduction at 0.6 |
| --- | ---: | ---: | ---: | ---: |
| Arithmetic | 3/3 / 3/3 | 230.766 | 216.794 | 6.1% |
| Multi-step math | 3/3 / 3/3 | 207.171 | 230.935 | -11.5% |
| Extraction | 3/3 / 3/3 | 269.311 | 174.696 | 35.1% |
| Total | 9/9 / 9/9 | 707.248 | 622.425 | 12.0% |

All six subsequent tool-call requests passed the original exact name, typed
arguments, call-count and finish-reason checks. They also met the prompt's
predeclared requirement to produce no ordinary answer text. Reasoning-channel
content does not violate that requirement. These direct requests test declaration
shape only; actual execution was verified in the native coding screen. Both
matrices ended with the same model idle, no queued predictions or reservations,
and unchanged saved configuration bytes. The quality run crossed backend log
rotation at midnight; relay timing and usage remained intact.

Decision: retain temperature 0.1 and the 2048 output allowance. Reject an
automatic temperature-0.6 replacement for this optimization pass. Its direct
gain depends heavily on extraction; multi-step math regressed, and native coding
improved only 6.3% with two slower pairs. This decision does not identify an
accuracy failure or establish 0.1 as universally optimal. The existing per-chat
temperature control already permits an explicit 0.6 choice without adding code.
The separately tested zero-temperature candidate was rejected after a native
stall. Earlier output-cap analysis found no binding 2048 cap and a correct
direct answer requiring more than 1024 tokens, so a blanket reduction lacks
support. Other publisher sampler settings were not tested as a combined profile.

Evidence: `e03/publisher-temperature-quality-a/`,
`e03/publisher-temperature-quality-review.json`,
`e03/publisher-temperature-tools-a/`,
`e03/publisher-temperature-tools-review.json` and the predeclared additional
tool-output contract in `e03/publisher-temperature-tool-contract.json`.
