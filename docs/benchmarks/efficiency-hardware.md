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
