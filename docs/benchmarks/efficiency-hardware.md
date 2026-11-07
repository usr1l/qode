# Physical serving settings, 2026-11-07

Physical batch 256 and 512 are candidates for complete-task testing. Their
short uncached prompt diagnostics improved substantially; no saved setting or
production default has changed. This report does not establish faster completed
agent tasks or retained model accuracy.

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
