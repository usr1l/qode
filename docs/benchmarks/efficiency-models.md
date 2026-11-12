# Installed-model feasibility and task screen, 2026-11-07

Retain Q6 for the measured speed workload. The feasible Q8 profile passed both
native tasks but finished more slowly. The smallest installed 27B quantization
crossed the RAM reserve during loading. No broader model-accuracy ranking or
universal capacity claim follows from this screen.

## Q8 profile

Initial Q8 settings were physical 32768, GPU ratio 0.3, eight slots, one
checkpoint, unified Q8 GPU cache, flash attention and 512/128 batches. Root
reviewed the conservative combined-memory warning before one guarded attempt.
Loading crossed the VRAM reserve at 0.447 GiB, with 3.697 GiB RAM free. The
coordinator cancelled and verified the instance absent, queue/reservations empty
and saved configuration unchanged. No OOM was observed.

An explicitly reviewed adaptation changed only GPU ratio to 0.2. Eight offline
loader checks passed, and comparison verified that sole target-profile change.
The load succeeded with exact SDK verification and the target's native template.
It initially left 3.794 GiB RAM and 1.248 GiB VRAM free. No Q6 template, RoPE
metadata or speculation override was transferred to Q8.

The same original math and repair fixtures ran through native headless General
mode at fixed measurement revision 7a84fda. Logical context was 16384, output
2048, temperature 0.1 and reasoning remained at its normal default. Both tasks
passed independent grading, file scope, completion and cleanup.

| Task | Earlier Q6 GPU0.4 control, seconds | Q8 GPU0.2, seconds | Requests, Q6 / Q8 |
| --- | ---: | ---: | ---: |
| Multi-step math | 30.619 | 43.218 | 1 / 1 |
| Inclusive-range repair | 156.833 | 252.920 | 5 / 6 |

Both math runs generated 186 tokens, including 180 reasoning tokens. Repair
generated 991 versus 1167 tokens. The extra Q8 request and output contribute to
its longer task time. Offload differs, so this compares feasible profiles and
does not isolate quantization. It supplies no measured speed or task-quality
advantage for replacing Q6. Two tasks do not establish general accuracy parity.

Minimum sampled free RAM/VRAM across Q8 tasks were 2.799/1.186 GiB. This is a
single-chat observation, not four-chat capacity. Integration's separate native
session also recalled its original code after switching from Q6 to Q8, retaining
the same session identity and preferences.

## Larger installed weights

Fresh unloaded SDK estimates at physical 32768 were 23.289 GB for BF16,
20.514 GB for 27B Q4 and 24.415 GB for 27B Q5, with GPU ratios 0.2/0.25/0.25.
These are combined estimates in decimal GB, not measured host-RAM requirements.
The unloaded host had about 17 GiB RAM and 7.49 GiB VRAM free. BF16 preflight
raised the conservative RAM warning; its load was deferred.

Root explicitly reviewed and attempted the smaller 27B Q4 profile with normal
coordination and the existing 2 GiB RAM / 0.5 GiB VRAM load guards. At roughly
64% reported loading progress, a sample showed 1.258 GiB RAM and 2.898 GiB VRAM
free. The reactive guard cancelled; it cannot reserve memory or prevent an
overshoot between samples. Cleanup verified absence, zero queue/reservations and
unchanged saved bytes. No generation or OOM was observed.

BF16 and 27B Q5 were not subsequently loaded under this headroom. This is a
limited feasibility decision, not proof that they cannot run with different
profiles or fewer competing applications. No latency or quality result exists
for them or for 27B Q4 in this screen. Bundled 27B MTP also remains untested
because no viable 27B control profile was established. All installed 9B weights
lack bundled next-token prediction heads.

## Evidence

Private root: ~/outputs/qode-response-efficiency/hardware_trials. Preserve
q8-feasibility-load-a, q8-reviewed-load-a, q8-lower-offload-plan.json,
q8-gpu02-reviewed-load-a, q8-gpu02-tasks-a-{math,repair}, q8-gpu02-task-review-a.json,
the warning reviews, unloaded estimate records, bf16-feasibility-load-a and
27b-q4-reviewed-load-a including load-progress.json and root-cleanup.json.
Lifecycle evidence is e24/native-lifecycle-a. No saved model defaults changed.
