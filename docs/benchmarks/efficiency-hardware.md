# Physical serving settings, 2026-11-07

Physical batches 256 and 512 improved prefill, but neither passed the complete
native task gates. Physical 512 failed an instruction-scope check; physical 256
repeated file reads without completing the repair. Neither is accepted, and no
saved setting or production default changed. These results do not establish
faster completed agent tasks generally.

E21 closes without a load-default change. Higher offload supplied smaller mixed
task gains and a narrow VRAM reserve; cache precision/placement and physical
context screens supplied no clear uncached latency improvement. The matched
flash-off load crossed the reserve before inference. No interaction profile is
retained because its individual hardware candidates did not pass their gates.
Checkpoint policy, alternative models and speculation remain separate E01/E22/E23
decisions. The user's saved GPU ratio and other profile bytes stay unchanged.

## Batch screen

All rows used Qwen3.5 9B Q6_K, physical context 32768, GPU ratio 0.4, one
checkpoint, eight prediction slots, unified Q8 K/V and flash attention. Each
load started from the same verified anchor and passed exact SDK comparison.
Saved configuration bytes stayed unchanged. Only the listed batch field changed.

The diagnostic sends three different early-prefix inputs, each followed by an
identical replay. It explicitly disables thinking, requests only `PREFILL_OK`
and allows 32 output tokens. Every answer passed. Request hashes, excluding the
loaded-instance identifier, matched across all six blocks. Backend temporal
timing windows reported 3499 evaluated tokens for distinct inputs and four for
replays. Backend and client timing use separate clocks; the table reports client
elapsed time.

| Evaluation / physical batch | Uncached median, seconds | Change from control | Replay median, seconds | Minimum free RAM / VRAM, GiB |
| --- | ---: | ---: | ---: | ---: |
| 512 / 128, control | 21.230 | 0% | 0.829 | 4.666 / 1.918 |
| 256 / 128 | 22.304 | +5.1% | 0.868 | 6.031 / 1.918 |
| 1024 / 128 | 22.756 | +7.2% | 0.871 | 6.048 / 1.918 |
| 512 / 64 | 38.888 | +83.2% | 0.870 | 5.945 / 1.932 |
| 512 / 256 | 11.981 | -43.6% | 0.882 | 6.021 / 1.908 |
| 512 / 512 | 7.237 | -65.9% | 0.878 | 5.955 / 1.850 |

Do not adopt evaluation batches 256/1024 or physical batch 64 from this screen.
After the physical-256 result, an explicit extension added physical 512 with
evaluation still 512. Eight offline hardware-runner checks passed; an additional
comparison verified that only physicalBatchSize changed from the control.

These were ordered load blocks, not counterbalanced complete-task pairs. Host
activity and reloads confound differences in available RAM. The minimum headroom
is an observation, not an allocation estimate. Larger contexts, concurrent
requests, native tool tasks and default-reasoning quality still require checks.
The faster diagnostic alone cannot justify adoption.

Private evidence under ~/outputs/qode-response-efficiency/hardware_trials:
gpu04-fixed-baseline-prefill-b; gpu04-batch-{256-128,1024-128,512-64,512-256,512-512}-
{load,prefill}-a; batch-screen-review.json; physical512-extension-plan.json and
physical512-extension-checks.log. All probes used fixed measurement revision
7a84fda. The prior private loader source is preserved as
hardware-before-physical512-v3.py.

## Native task follow-up

The first matched physical-128/512 block used the same fixed software, physical
32768, GPU 0.4, one checkpoint, eight slots, unified Q8 GPU cache, flash attention
and evaluation batch 512. Each block started with an explicit verified reload.
Native terminal settings were General/on-demand tools, logical 16384, output
2048, temperature 0.1 and default reasoning. Original independent graders and
the identical private file scope remained unchanged.

| Task | Physical 128, seconds | Physical 512, seconds | Requests per arm | Quality |
| --- | ---: | ---: | ---: | --- |
| Multi-step math | 30.619 | 34.877 | 1 / 1 | Both pass |
| Inclusive-range repair | 156.833 | 120.644 | 5 / 5 | Both pass |

The repair improved by 23.1%, while math became 13.9% slower. Their combined
native time improved by 17.0% in this first pair. Math generated 186 versus 266
tokens, explaining why faster prompt processing did not imply a faster answer.
The repair generated 991 versus 882 tokens, so its total saving cannot be
attributed entirely to batch size. First-event delays at its first request and
expanded-tool request fell from 9.515/25.405 to 3.879/8.427 seconds. Those delays
include provider dispatch and are not exact backend prefill durations.

All four tasks passed completion, original grading, file scope and cleanup.
Saved bytes remained unchanged. The candidate's minimum free RAM/VRAM were
7.309/1.927 GiB; these observations do not predict larger-context allocation.
The predeclared reversed pair also reloads each block to avoid giving just one
arm warm repeated state. No setting is accepted from the first pair alone.
Evidence: e24/hardware-screen-extension-plan.json;
hardware_trials/batch-tasks-{128-a,512-a}-{math,repair}, their load records and
batch-task-pair-a-review.json.

After a fresh identical reload, the second physical-512 math run passed in
24.768 seconds. Its repair completed in 195.596 seconds with seven requests and
passed independent code assertions. It also attempted a bash command despite
the identical explicit no-shell fixture instruction. The scope guard blocked
that call, so the full task failed. Cleanup verified idle and unchanged saved
configuration. The candidate sequence stopped before the planned second 128
control; there is no complete reversed passing pair. Do not attribute this one
instruction-following failure causally to batch size or weaken the scope grade.
Physical 512 is not accepted under the predeclared quality gate.

The independently identified physical-256 candidate used the same math and
repair fixtures, software and controls. Math passed in 34.563 seconds. The repair
repeated identical reads of unchanged ranges.py without discovering an editing
tool or modifying the file. After observing four such calls, the owner explicitly
interrupted the trial. Six provider requests had started by cleanup; the worker
exited 130 without forced cleanup or a resource stop. The code remained incorrect.
There is no completed repair latency or passing paired task result. Cleanup
confirmed idle, zero queue/reservations, unchanged saved bytes and 7.485 GiB free
RAM. This behavioral stop is not an automatic generation deadline or a memory
failure. Physical 256 is also not accepted. The planned later control did not run.

The earlier 128-a result remains an exploratory comparison, not a newly
completed adjacent pair. Neither failed sequence establishes that a hardware
batch setting caused the model's instruction-following behavior. Preserve the
prefill improvement as a serving diagnostic, with no saved-default change.
Evidence:
e24/physical256-task-plan.json, hardware_trials/batch-tasks-512-b-{math,repair}
and the candidate's source-pinned load/worker records. No failed trial is retried.
The physical-256 evidence is batch-tasks-256-a-{math,repair}, including
root-stop.json and root-cleanup.json.

## Cache precision and flash-attention screen

With the original 512/128 batches and all other control settings fixed, F16 K/V
passed all six diagnostic probes. Distinct/replay medians were 21.275/0.870
seconds, versus Q8's 21.230/0.829. Minimum free RAM/VRAM were 5.668/1.812 GiB.
This supplies no clear latency reason to adopt F16. It does not measure accuracy
differences between cache precisions.

The flash-off comparison used a newly captured F16 anchor so only flashAttention
changed. Comparing it directly with Q8 would also change cache precision.
Preflight reported no warning, but the load guard cancelled when free VRAM fell
to 0.474 GiB, below the 0.5 GiB reserve. Host RAM was 2.995 GiB at that sample.
No generation ran and no OOM was observed. Cleanup verified the model absent,
zero reservations and unchanged saved bytes. This configuration was not feasible
under the experiment's reserve. Do not retry it automatically or treat the SDK
estimate as a measured allocation.

Q4 K/V also passed six probes, with distinct/replay medians 22.136/0.872 seconds.
That is about 4.3% slower than the Q8 control in this ordered screen. Minimum free
RAM/VRAM were 6.131/2.120 GiB. No latency improvement warrants changing precision;
these short probes do not establish long-context recall or quantization quality.

CPU-resident Q8 cache passed six probes with distinct/replay medians
21.678/0.922 seconds. Minimum free RAM/VRAM were 5.683/2.335 GiB. This supplies
no latency reason to disable GPU cache. Available VRAM increased, but longer
contexts and complete-task behavior were not tested in this block.

Retain Q8 GPU cache for subsequent controls. All three cache screens matched the
control request hashes and preserved saved bytes. Precision and placement
changes have no accepted speed benefit from these short ordered measurements.

Evidence: gpu04-kv-{f16,q4_0,cpu}-{load,prefill}-a, gpu04-f16-anchor-a,
gpu04-f16-flash-off-load-a, flash-f16-pair-plan.json and cache-screen-review.json.
Cache screens reconstructed from the original Q8 anchor; the flash pair used
its separately captured F16 anchor.

## Physical-context screen

With the original Q8 GPU-cache control settings, physical contexts 16384 and
65536 each loaded without warnings, passed exact verification and passed all
six short probes. Their distinct/replay medians were 21.785/0.771 and
21.173/0.790 seconds, respectively. The 32768 control was 21.230/0.829 seconds.
All request hashes matched. These small ordered differences establish no
uncached speed advantage from reducing or increasing physical context.

Minimum free RAM/VRAM were 6.327/2.204 GiB at 16K and 5.882/1.593 GiB at 64K.
Saved bytes stayed unchanged. These 3499-token probes do not test full-window
retention, compaction or summed capacity across several concurrent chats. The
separate original nine-turn retention fixture completed at logical and physical
65536 with existing estimated admission. It failed the exact final answer
contract; see [the context report](context-experiments.md).

Physical 131072 also loaded without warnings, passed exact verification and
passed six short probes. Distinct/replay medians were 20.838/0.869 seconds, with
minimum free RAM/VRAM 6.058/0.667 GiB. The narrow VRAM margin needs continued
monitoring; these short results establish no full-window or concurrency guarantee.

Evidence: gpu04-context-{16384,65536,131072}-{load,prefill}-a and
context-screen-review.json. Retention evidence is under
e20/retention64k-gpu04-estimate-a. Separate 16K-input concurrency trials at the
128K physical allocation completed operationally at widths one, two and four;
strict formatting still failed. See [the concurrency report](efficiency-concurrency.md).
